"""Streaming whole-mistletoe Fast: sequence-aligned 8192-base microblocks, exact 2bit binary.
SGR7F archive stores original 2bit metadata/gaps verbatim compressed separately and native packed DNA
(TCAG bit order) with V5 Fast block size/Zstd3/8KiB own-file dictionary, 64-bit offsets.
No 95GB intermediate FASTA, no whole-genome in RAM. Prototype, requires validation before use."""
import sys,struct,os,mmap,hashlib,json,time,math,bisect,threading,concurrent.futures as cf
from pathlib import Path
import numpy as np,zstandard as z
MAGIC=b'SGR7F001'; H=struct.Struct('<8sQQQQQ'); B=2048; M=262144; D=8192
MAX=(1<<62)-1
# Original UCSC 2bit v0/v1 metadata parser, name/length/N and lowercase masks preserved. 
def readindex(read):
 hdr=read(0,16);magic=struct.unpack_from('<I',hdr)[0]
 order='<' if magic==0x1a412743 else '>' if magic==0x4327411a else None
 assert order;_,ver,n,res=struct.unpack(order+'4I',hdr);assert ver in (0,1)
 pos=16;seq=[]
 for _ in range(n):
  k=read(pos,1)[0];name=read(pos+1,k).decode('ascii');q=8 if ver else 4;p=struct.unpack(order+('Q' if ver else 'I'),read(pos+1+k,q))[0];seq.append((name,p));pos+=1+k+q
 out={}
 for name,p in seq:
  size,nn=struct.unpack(order+'II',read(p,8));p+=8
  ns=np.frombuffer(read(p,nn*4),dtype=order+'u4').astype('uint32',copy=False);nl=np.frombuffer(read(p+nn*4,nn*4),dtype=order+'u4').astype('uint32',copy=False);p+=nn*8
  nm=struct.unpack(order+'I',read(p,4))[0];p+=4
  ms=np.frombuffer(read(p,nm*4),dtype=order+'u4').astype('uint32',copy=False);ml=np.frombuffer(read(p+nm*4,nm*4),dtype=order+'u4').astype('uint32',copy=False);p+=nm*8+4
  out[name]=(size,p,ns,nl,ms,ml)
 return out
def mapfile(path):
 f=open(path,'rb');return f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)
def make_extents(records,n):
 ext=[];pos=0;index=0
 for name,r in sorted(records.items(),key=lambda it:it[1][1]):
  size,p,*_=r;assert p>=pos
  if p>pos:
   k=(p-pos+M-1)//M;ext.append(dict(start=pos,size=p-pos,block=M,first=index,count=k,kind='metadata'));index+=k
  k=(size+3)//4
  if k:
   count=(k+B-1)//B;ext.append(dict(start=p,size=k,block=B,first=index,count=count,kind='DNA',name=name,bases=size));index+=count
  pos=p+k
 if pos<n:
  count=(n-pos+M-1)//M;ext.append(dict(start=pos,size=n-pos,block=M,first=index,count=count,kind='metadata'))
 assert sum(x['size'] for x in ext)==n
 return ext
def dicttrain(m,ext):
 # Equal-size, evenly spread packed DNA samples within the actual source (charged); no external model.
 seq=[x for x in ext if x['kind']=='DNA' and x['size']>=4096];samples=[]
 # sample across physical genome proportional to size, deterministic and independent of values
 total=sum(x['size'] for x in seq);cs=np.cumsum([x['size'] for x in seq]);before=np.r_[0,cs[:-1]]
 for g in np.linspace(0,total-4096,384,dtype=np.int64):
  i=min(len(seq)-1,int(np.searchsorted(cs,g,side='right')));x=seq[i];p=x['start']+min(max(0,int(g-before[i])),x['size']-4096);samples.append(m[p:p+4096])
 return z.train_dictionary(D,samples)
def encode(src,out,workers):
 t=time.perf_counter();f,m=mapfile(src);rec=readindex(lambda a,k:m[a:a+k]);ext=make_extents(rec,len(m));di=dicttrain(m,ext);rawdict=di.as_bytes();nblocks=sum(e['count'] for e in ext);offsets=np.empty(nblocks+1,dtype='<u8');mode_counts=[0,0,0];tls=threading.local()
 def batch(task):
  e,i,j=task;bs=e['block'];parts=[];modes=[];s=e['start'];n=e['size']
  if not hasattr(tls,'fast'):
   tls.fast=z.ZstdCompressor(level=3,dict_data=di);tls.meta=z.ZstdCompressor(level=9)
  codec=tls.fast if e['kind']=='DNA' else tls.meta
  for k in range(i,j):
   x=m[s+k*bs:s+min(n,(k+1)*bs)];mode=0;a=x
   if x.count(x[:1])==len(x):mode=2;a=x[:1]
   else:
    y=codec.compress(x)
    if len(y)<len(x):mode=1;a=y
   parts.append(a);modes.append(mode)
  return e['first']+i,parts,modes
 def tasks():
  for e in ext:
   k=max(1,(1<<20)//e['block'])
   for i in range(0,e['count'],k):yield e,i,min(i+k,e['count'])
 with open(out,'xb') as w,cf.ThreadPoolExecutor(max_workers=workers) as ex:
  w.write(H.pack(MAGIC,len(m),nblocks,len(rawdict),0,0));w.write(rawdict)
  from itertools import islice
  it=iter(tasks());done=0
  while True:
   work=list(islice(it,workers*4))
   if not work:break
   for i,parts,modes in ex.map(batch,work):
    for j,(a,mode) in enumerate(zip(parts,modes)):
     offsets[i+j]=w.tell()|(mode<<62);w.write(a);mode_counts[mode]+=1
    done+=len(parts)
   if done%100000<workers*4*512:print('encoded',done,nblocks,w.tell(),flush=True)
  p=w.tell();offsets[-1]=p;w.write(offsets.tobytes())
  tail=json.dumps({'extents':ext,'profile':'Fast','dictionary_bytes':D,'DNA_block_bases':8192},separators=(',',':')).encode()
  q=w.tell();w.write(tail);w.seek(0);w.write(H.pack(MAGIC,len(m),nblocks,len(rawdict),p,q))
 print(json.dumps({'archive_bytes':os.path.getsize(out),'source_bytes':len(m),'base_count':sum(x[0] for x in rec.values()),'sequences':len(rec),'blocks':nblocks,'modes':mode_counts,'encode_s':time.perf_counter()-t,'index_bytes':8*(nblocks+1),'index_metadata_bytes':len(tail),'dictionary_bytes':len(rawdict),'workers':workers},indent=2))
class Archive:
 def __init__(self,path):
  self.f,self.m=mapfile(path);magic,self.n,nb,k,p,q=H.unpack(self.m[:H.size]);assert magic==MAGIC
  self.d=z.ZstdCompressionDict(self.m[H.size:H.size+k]);self.fast=z.ZstdDecompressor(dict_data=self.d);self.meta=z.ZstdDecompressor()
  self.o=np.frombuffer(self.m,dtype='<u8',count=nb+1,offset=p);self.ext=json.loads(self.m[q:])['extents'];self.starts=[x['start'] for x in self.ext]
 def block(self,e,i):
  idx=e['first']+i;v=int(self.o[idx]);a=v&MAX;b=int(self.o[idx+1])&MAX;mode=v>>62;x=self.m[a:b];n=min(e['block'],e['size']-i*e['block'])
  y=x if mode==0 else ((self.fast if e['kind']=='DNA' else self.meta).decompress(x,max_output_size=n) if mode==1 else x*n)
  assert len(y)==n;return y
 def read(self,a,n):
  q=[];b=a+n
  while a<b:
   j=bisect.bisect_right(self.starts,a)-1;e=self.ext[j];lo=a-e['start'];end=min(e['size'],b-e['start']);bs=e['block']
   x=b''.join(self.block(e,i) for i in range(lo//bs,(end+bs-1)//bs));q.append(x[lo%bs:lo%bs+end-lo]);a=e['start']+end
  return b''.join(q)
 def restore_digest(self):
  h=hashlib.sha256();n=0;t=time.perf_counter()
  for e in self.ext:
   for i in range(e['count']):
    x=self.block(e,i);h.update(x);n+=len(x)
  assert n==self.n
  return {'sha256':h.hexdigest(),'restored_bytes':n,'decode_hash_s':time.perf_counter()-t}
def main():
 op=sys.argv[1]
 if op=='encode':encode(sys.argv[2],sys.argv[3],int(sys.argv[4]))
 elif op=='verify':print(json.dumps(Archive(sys.argv[2]).restore_digest(),indent=2))
if __name__=='__main__':main()
