import numpy as np,uproot,zstandard as z,sys,struct,time,hashlib,json,statistics,pathlib as P,collections,random,zlib,os
from uproot.compression import compress,decompress
from uproot.source.chunk import Chunk
from uproot.source.cursor import Cursor
Z={i:z.ZstdCompressor(level=i) for i in [1,3,9,19]};D=z.ZstdDecompressor()
# Exact raw TBasket bytes, with offset arrays included; preserve index and metadata as identically counted container for all controls.
REC=struct.Struct('<QIIIIIBBBB')
HEAD=struct.Struct('<5sII')
def shuffle(b,w):
 return np.frombuffer(b,'u1').reshape(-1,w).T.copy().tobytes()
def tr(b,w,k):
 if k==0:return b
 if w<=1 or len(b)%w or not len(b):return None
 a=np.frombuffer(b,'>u'+str(w))
 if k==1:return shuffle(b,w)
 if k==2:
  v=a.copy();v[1:]=a[1:]-a[:-1]
 elif k==3:
  v=a.copy();v[1:]=a[1:]^a[:-1]
 else:raise ValueError(k)
 return shuffle(v.tobytes(),w)
def inv(b,w,k):
 if k==0:return b
 p=np.frombuffer(b,'u1').reshape(w,-1).T.copy().tobytes()
 if k==1:return p
 a=np.frombuffer(p,'>u'+str(w));native=a.dtype.newbyteorder('=')
 if k==2:r=np.cumsum(a,dtype=native)
 elif k==3:r=np.bitwise_xor.accumulate(a)
 else:raise ValueError(k)
 return r.astype(a.dtype,copy=False).tobytes()
def choose(b,w,level,sz=False):
 if not b:return b,255
 base=b;best=255
 # frozen recipe: sample ranks raw, shuffle, delta, xor; Size tests top two transforms at stronger level.
 ks=[k for k in range(4) if tr(b[:min(len(b),4096)//w*w],w,k) is not None and (k==0 or len(b)%w==0)]
 sample=b[:min(len(b),4096)//w*w]
 ks=sorted(ks,key=lambda k:len(Z[1].compress(tr(sample,w,k))))
 for k in ks[:2 if sz else 1]:
  t=tr(b,w,k);p=Z[level].compress(t)
  if len(p)<len(base):base=p;best=k
 return base,best
def decode_piece(p,w,k):return p if k==255 else inv(D.decompress(p),w,k)
def root_decode(p,n):
 if len(p)==n:return p
 q=Chunk.wrap(None,np.frombuffer(p,'u1')); arr=decompress(q,Cursor(0),{},len(p),n)
 return bytes(arr.raw_data)
def read_file(path):
 f=uproot.open(path);meta=[];baskets=[]
 # all TTrees and data-bearing branches (include split subbranches)
 for key,cl in f.classnames().items():
  if cl!='TTree':continue
  tree=f[key]
  for name,br in tree.items(recursive=True,full_paths=True):
   if not isinstance(br,uproot.behaviors.TBranch.TBranch):continue
   it=br.interpretation
   if it is None:continue
   try:
    dt=it.numpy_dtype
    if dt.kind=='O' and hasattr(it,'content'):dt=it.content.numpy_dtype
    w=dt.itemsize if dt.itemsize in (1,2,4,8) and dt.kind in 'fiu b'.replace(' ','') else 1
   except Exception:w=1
   ch=len(meta);meta.append(dict(tree=key,branch=name,typename=br.typename,title=br.title,width=w,entries=br.num_entries,baskets=br.num_baskets))
   for i in range(br.num_baskets):
    b=br.basket(i);raw=bytes(b.raw_data);a,bend=map(int,br.basket_entry_start_stop(i))
    if raw:baskets.append((ch,i,a,bend,w,len(b.data),raw))
 return meta,baskets
def make_archive(meta,baskets,codec):
 md=z.ZstdCompressor(level=3).compress(json.dumps(meta,separators=(',',':')).encode()); recs=[];parts=[];o=0;stats=collections.Counter()
 for ch,i,st,en,w,n,raw in baskets:
  if codec.startswith('ST'):
   sz=codec=='ST Size'; lev=19 if sz else 3
   a,k=choose(raw[:n],w,lev,sz);b,l=choose(raw[n:],4,lev,sz);p=a+b;al=len(a);mode=1
  else:
   alg={'ROOT Zstd3':uproot.ZSTD(3),'ROOT Zstd19':uproot.ZSTD(19),'ROOT LZ4':uproot.LZ4(4),'ROOT Zlib6':uproot.ZLIB(6),'ROOT LZMA9':uproot.LZMA(9)}[codec]
   p=bytes(compress(raw,alg));al=len(p);k=l=255;mode=0
  recs.append(REC.pack(o,len(p),len(raw),n,al,zlib.crc32(raw),w,k,l,mode));parts.append(p);o+=len(p);stats[(k,l)]+=1
 # metadata includes each basket's tree/branch and entry window. Same manifest bytes all configurations.
 idx=z.ZstdCompressor(level=3).compress(json.dumps([[ch,i,st,en] for ch,i,st,en,w,n,raw in baskets],separators=(',',':')).encode())
 return HEAD.pack(b'STPH1',len(md),len(idx))+md+idx+struct.pack('<I',len(recs))+b''.join(recs)+b''.join(parts)
class Reader:
 def __init__(self,a):
  self.a=a;magic,m,i=HEAD.unpack_from(a);assert magic==b'STPH1'
  off=HEAD.size;self.meta=json.loads(D.decompress(a[off:off+m]));off+=m;self.index=json.loads(D.decompress(a[off:off+i]));off+=i
  n=struct.unpack_from('<I',a,off)[0];off+=4;self.recs=[REC.unpack_from(a,off+j*REC.size) for j in range(n)];self.start=off+n*REC.size
 def block(self,j):
  o,sz,rawlen,n,al,crc,w,k,l,mode=self.recs[j];p=self.a[self.start+o:self.start+o+sz]
  raw=decode_piece(p[:al],w,k)+decode_piece(p[al:],4,l) if mode else root_decode(p,rawlen)
  assert len(raw)==rawlen and zlib.crc32(raw)==crc
  return raw
 def digest(self):
  h=hashlib.sha256()
  for i in range(len(self.recs)):h.update(self.block(i))
  return h.hexdigest()
def main():
 results=[];src=json.load(open('sources.json'))
 for index in map(int,sys.argv[1:]):
  p=P.Path(f'{index}.root');f=src[index]
  assert p.stat().st_size==f['size']
  meta,baskets=read_file(p);raw=sum(len(b[-1]) for b in baskets);h=hashlib.sha256()
  for b in baskets:h.update(b[-1])
  gold=h.hexdigest();print('DATA',index,p.stat().st_size,len(meta),len(baskets),raw,flush=True)
  qs=random.Random(20261225).choices(range(len(baskets)),k=200)
  for codec in ['ST Fast','ST Size','ROOT LZ4','ROOT Zstd3','ROOT Zstd19','ROOT Zlib6','ROOT LZMA9']:
   t=time.perf_counter();a=make_archive(meta,baskets,codec);enc=time.perf_counter()-t
   r=Reader(a);assert r.meta==meta and r.index==[list(b[:4]) for b in baskets]
   times=[]
   for _ in range(3):
    t=time.perf_counter();assert r.digest()==gold;times.append(time.perf_counter()-t)
   q=[];rng=random.Random(42); 
   for j in qs:
    t=time.perf_counter_ns();b=r.block(j);q.append((time.perf_counter_ns()-t)/1e3);assert b==baskets[j][-1]
   row=dict(file=index,role='training' if index==0 else 'holdout',name=codec,source_bytes=p.stat().st_size,raw=raw,baskets=len(baskets),branches=len(meta),size=len(a),encode=enc,decode=statistics.median(times),p50_us=statistics.median(q),p95_us=sorted(q)[189],sha256=gold,exact=True)
   results.append(row);print(row,flush=True);P.Path(f'results-{sys.argv[1]}.json').write_text(json.dumps(results,indent=2))
if __name__=='__main__':main()
