import os,sys,struct,time,mmap,hashlib,json,random,statistics,concurrent.futures as cf
import numpy as np
import zstandard as z
from pathlib import Path
B=262144
LEVEL=16
DICT=32768
MAGIC=b'SGR6F001'
H=struct.Struct('<8sQQQQ') # magic, raw bytes, block bytes, dict bytes, index offset
def openmap(path):
 f=open(path,'rb'); m=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ); return f,m
def readindex(read):
 hdr=read(0,16); magic,version,n,res=struct.unpack('<IIII',hdr)
 if magic==0x1a412743: end='<'
 elif magic==0x4327411a:end='>'
 else: raise ValueError('2bit magic')
 magic,version,n,res=struct.unpack(end+'IIII',hdr); assert version in (0,1)
 pos=16; records=[]
 for _ in range(n):
  k=read(pos,1)[0]; name=read(pos+1,k).decode('ascii'); p=struct.unpack(end+('Q' if version else 'I'),read(pos+1+k,8 if version else 4))[0]
  records.append((name,p));pos+=1+k+(8 if version else 4)
 out={}
 for name,p in records:
  size,nn=struct.unpack(end+'II',read(p,8)); p+=8
  ns=np.frombuffer(read(p,nn*4),dtype=end+'u4'); nl=np.frombuffer(read(p+nn*4,nn*4),dtype=end+'u4');p+=nn*8
  nm=struct.unpack(end+'I',read(p,4))[0];p+=4
  ms=np.frombuffer(read(p,nm*4),dtype=end+'u4');ml=np.frombuffer(read(p+nm*4,nm*4),dtype=end+'u4');p+=nm*8
  p+=4
  out[name]=(size,p,ns,nl,ms,ml)
 return out
def encode(path,out,workers):
 f,m=openmap(path); n=len(m); nblocks=(n+B-1)//B
 # Whole archive's own dictionary, explicitly charged, using evenly sampled raw bytes. 
 samples=[m[i:i+4096] for i in np.linspace(0,n-4096,384,dtype=np.int64)]
 d=z.train_dictionary(DICT,samples); rawdict=d.as_bytes()
 # zstd compressors per thread; Python extension releases the GIL.
 import threading
 tls=threading.local()
 def pack(i):
  x=m[i*B:min((i+1)*B,n)]
  if not hasattr(tls,'c'):tls.c=z.ZstdCompressor(level=LEVEL,dict_data=d)
  if x.count(x[:1])==len(x):return 2,x[:1]
  y=tls.c.compress(x)
  return (1,y) if len(y)<len(x) else (0,x)
 offsets=[]; modes=[0,0,0]; sourcehash=hashlib.sha256();t=time.perf_counter()
 with open(out,'wb') as w,cf.ThreadPoolExecutor(max_workers=workers) as ex:
  w.write(H.pack(MAGIC,n,B,len(rawdict),0));w.write(rawdict)
  for i in range(0,nblocks,workers*16):
   for j,(mode,data) in enumerate(ex.map(pack,range(i,min(nblocks,i+workers*16)))):
    offsets.append(w.tell() | (mode<<62));w.write(data);modes[mode]+=1
   if i%(workers*256)==0:print('encode blocks',i,nblocks,flush=True)
  end=w.tell();offsets.append(end);w.write(np.array(offsets,dtype='<u8').tobytes());w.seek(0);w.write(H.pack(MAGIC,n,B,len(rawdict),end))
 return dict(bytes=os.path.getsize(out),encode_s=time.perf_counter()-t,modes=modes,workers=workers)
class Archive:
 def __init__(self,path):
  self.f,self.m=openmap(path);magic,self.n,self.b,k,p=H.unpack(self.m[:H.size]);assert magic==MAGIC
  self.d=z.ZstdCompressionDict(self.m[H.size:H.size+k]);self.z=z.ZstdDecompressor(dict_data=self.d)
  self.o=np.frombuffer(self.m,dtype='<u8',offset=p)
 def block(self,i):
  v=int(self.o[i]);a=v&((1<<62)-1);b=int(self.o[i+1])&((1<<62)-1);mode=v>>62;x=self.m[a:b];n=min(self.b,self.n-i*self.b)
  return x if mode==0 else (self.z.decompress(x,max_output_size=n) if mode==1 else x*n)
 def read(self,a,k):
  if not k:return b''
  lo=a//self.b;hi=(a+k-1)//self.b
  return b''.join(self.block(i) for i in range(lo,hi+1))[a%self.b:a%self.b+k]
def hashall_native(path):
 t=time.perf_counter();h=hashlib.sha256()
 with open(path,'rb') as f:
  for x in iter(lambda:f.read(8<<20),b''):h.update(x)
 return h.hexdigest(),time.perf_counter()-t
def hashall_st(a):
 t=time.perf_counter();h=hashlib.sha256();n=0
 for i in range(len(a.o)-1):
  x=a.block(i);n+=len(x);h.update(x)
  if i%8192==0:print('decode blocks',i,len(a.o)-1,flush=True)
 assert n==a.n
 return h.hexdigest(),time.perf_counter()-t
LUT=np.frombuffer(bytes(b'TCAG'[(i>>j)&3] for i in range(256) for j in (6,4,2,0)),dtype='u1').reshape(256,4)
def query(read,record,a,n):
 size,p,ns,nl,ms,ml=record;b=a+n;start=a//4;end=(b+3)//4
 packed=np.frombuffer(read(p+start,end-start),dtype='u1');x=LUT[packed].reshape(-1)[a%4:a%4+n].copy()
 for s,l in [(ns,nl),(ms,ml)]:
  # overlaps; UCSC N mask then lowercase mask
  ix=np.flatnonzero((s<b)&(s.astype('u8')+l>a))
  for i in ix:
   j=max(a,int(s[i]))-a;k=min(b,int(s[i])+int(l[i]))-a
   if s is ns:x[j:k]=78
   else:x[j:k]|=32
 return x.tobytes()
def bench(raw,arc,records):
 rng=random.Random(20261223);out={}
 for n in [1000,100000,1000000]:
  names=[k for k,r in records.items() if r[0]>=n];weights=[records[k][0]-n+1 for k in names];pairs=[]
  for _ in range(300):
   k=rng.choices(names,weights,k=1)[0];a=rng.randrange(records[k][0]-n+1);pairs.append((k,a))
  times=[[],[]]
  for k,a in pairs:
   r=records[k]
   # Native/archive alternate to control ordering; warm via same-position untimed touch of compressed/raw page.
   query(raw,r,a,n);query(arc,r,a,n)
   t=time.perf_counter_ns();x=query(raw,r,a,n);times[0].append(time.perf_counter_ns()-t)
   t=time.perf_counter_ns();y=query(arc,r,a,n);times[1].append(time.perf_counter_ns()-t)
   assert x==y
  out[str(n)]=[{ 'p50_us':statistics.median(tt)/1000,'p99_us':sorted(tt)[int(len(tt)*.99)-1]/1000} for tt in times]
 return out
def main():
 src,dst,res=sys.argv[1:4]; workers=int(sys.argv[4]); f,m=openmap(src); raw=lambda a,k:m[a:a+k]; records=readindex(raw); bases=sum(v[0] for v in records.values());print('records',len(records),'bases',bases,flush=True)
 t=time.perf_counter();r=encode(src,dst,workers);r['encode_total_s']=time.perf_counter()-t
 a=Archive(dst);sha,nt=hashall_native(src);sha2,st=hashall_st(a);assert sha==sha2
 print('sha verified',sha,flush=True)
 queries=bench(raw,a.read,records)
 r.update(original_bytes=len(m),bases=bases,records=len(records),source_sha256=sha,restored_sha256=sha2,native_hash_read_s=nt,st_full_decode_hash_s=st,queries=queries,archive_sha256=hashall_native(dst)[0],level=LEVEL,block_bytes=B,dictionary_bytes=DICT)
 Path(res).write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2),flush=True)
if __name__=='__main__':main()
