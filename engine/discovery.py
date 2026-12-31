#!/usr/bin/env python3
from pathlib import Path
import argparse, hashlib, json, lzma, struct, subprocess, tempfile, time
from concurrent.futures import ThreadPoolExecutor
import ctypes, platform
import catalogue
import grid_scan
ROOT=Path(__file__).resolve().parent
MIB=1<<20
MAX=48*MIB
R={0:'Literal',1:'Core Mix P8',2:'Exact repeat+arithmetic/P8',3:'Exact repeat+arithmetic+quadratic/P8',4:'One correction split/P8',5:'Delta/P8',6:'Shuffle2/P8',7:'Shuffle4/P8',8:'Shuffle8/P8',9:'Standard LZMA2/XZ-9',10:'Shuffle4+delta/P8',11:'Exact number catalogue/P8'}
R.update({r:grid_scan.name(r) for r in grid_scan.GRID})
def check(x,msg='invalid data'):
 if not x:raise ValueError(msg)
def cmd(*args):
 return subprocess.run([str(a) for a in args],check=True,capture_output=True,timeout=900)
def wrap(parts):
 return b''.join(struct.pack('<I',len(x)) for x in parts[:-1])+b''.join(parts)
def unwrap(b,n):
 check(len(b)>=4*(n-1));lengths=struct.unpack('<'+'I'*(n-1),b[:4*(n-1)])
 i=4*(n-1);out=[]
 for l in lengths:check(i+l<=len(b));out.append(b[i:i+l]);i+=l
 return out+[b[i:]]
class Reader:
 def __init__(self,b):self.b=b;self.i=0
 def take(self,n):
  b=self.b[self.i:self.i+n];check(len(b)==n);self.i+=n;return b
 def vi(self):
  i=self.i;x=s=0
  while True:
   c=self.take(1)[0];x|=(c&127)<<s;s+=7;check(s<=70)
   if c<128:return x,self.b[i:self.i]
 def end(self):return self.i==len(self.b)
def extract(e):
 r=Reader(e);main=bytearray(r.take(3)+r.vi()[1]);pos=bytearray();val=bytearray()
 while not r.end():
  g=r.vi()[1];l=r.vi()[1];tw=r.take(2);t,w=tw
  check(t in (0,1,4));main.extend(g+l+tw+r.take(w*(1+bool(t))))
  if t==4:check(r.vi()[0]==1);pos.extend(r.vi()[1]);val.extend(r.vi()[1])
 return bytes(main),bytes(pos),bytes(val)
def merge(main,pos,val):
 r,p,v=map(Reader,(main,pos,val));out=bytearray(r.take(3)+r.vi()[1])
 while not r.end():
  g=r.vi()[1];l=r.vi()[1];tw=r.take(2);t,w=tw
  check(t in (0,1,4));out.extend(g+l+tw+r.take(w*(1+bool(t))))
  if t==4:out.extend(b'\1'+p.vi()[1]+v.vi()[1])
 check(p.end() and v.end());return bytes(out)
# Optional byte-identical native delta transform. Portable fallback keeps old archives readable.
try:
 _native=ctypes.CDLL(str(ROOT/'bin'/('st_delta.dylib' if platform.system()=='Darwin' else 'st_delta.so')))
 _native.st_delta.argtypes=[ctypes.c_char_p,ctypes.c_void_p,ctypes.c_size_t,ctypes.c_int,ctypes.c_int]
 _native.st_delta.restype=None
except OSError:
 _native=None
def delta(b,rev=False):
 if _native is not None:
  out=ctypes.create_string_buffer(len(b));_native.st_delta(b,out,len(b),rev,int(not rev));return out.raw

 if not rev:return bytes((x-y)&255 for x,y in zip(b,b'\0'+b[:-1]))
 a=bytearray();v=0
 for x in b:v=(v+x)&255;a.append(v)
 return bytes(a)
def shuffle(b,k,rev=False):
 n=len(b)//k*k;a=b[:n]
 if not rev:return b''.join(a[i::k] for i in range(k))+b[n:]
 out=bytearray(n)
 for i in range(k):out[i::k]=a[i*(n//k):(i+1)*(n//k)]
 return bytes(out)+b[n:]
class Work:
 def __init__(self,w):self.w=w
 def p8(self,b,dec=False):
  if not b:return b''
  f,g=self.w/'a',self.w/'b';f.write_bytes(b)
  cmd(ROOT/'bin'/('coredecode_parallel' if dec else 'coreencode'),f,g,*([1] if dec else []))
  return g.read_bytes()
 def encode(self,b,r):
  if r==0:return b
  if r in grid_scan.GRID:return self.encode(grid_scan.transform(b,r),4)
  if r==9:return lzma.compress(b,preset=9)
  if r==11:
   e,c,stats=catalogue.scan(b);return wrap([self.p8(e),self.p8(c)])
  if r in (2,3,4):
   f,e,c=(self.w/x for x in ('src','expr','corr'));f.write_bytes(b)
   cmd(ROOT/'bin'/'seq','enc',f,e,c,16,7 if r==3 else 3,int(r==4))
   a,z=e.read_bytes(),c.read_bytes()
   if r==4:return wrap([self.p8(x) for x in extract(a)+(z,)])
   return wrap([self.p8(struct.pack('<I',len(a))+a),self.p8(z)])
  if r in (6,7,8):b=shuffle(b,1<<(r-5))
  if r==10:b=delta(shuffle(b,4))
  if r==5:b=delta(b)
  check(r in (1,5,6,7,8,10));return self.p8(b)
 def decode(self,b,r,n):
  if r==0:return b
  if r in grid_scan.GRID:return grid_scan.transform(self.decode(b,4,n),r,True)
  if r==11:
   e,c=[self.p8(x,True) for x in unwrap(b,2)];return catalogue.restore(e,c)
  if r==9:
   d=lzma.LZMADecompressor();a=d.decompress(b,max_length=n+1);check(d.eof and not d.unused_data);return a
  if r in (2,3,4):
   if r==4:
    *parts,c=[self.p8(x,True) for x in unwrap(b,4)];e=merge(*parts)
   else:
    e,c=[self.p8(x,True) for x in unwrap(b,2)];check(struct.unpack('<I',e[:4])[0]==len(e)-4);e=e[4:]
   f,g,h=(self.w/x for x in ('expr','corr','restored'));f.write_bytes(e);g.write_bytes(c)
   cmd(ROOT/'bin'/'seq','dec',f,g,h,0);return h.read_bytes()
  a=self.p8(b,True)
  if r in (6,7,8):return shuffle(a,1<<(r-5),True)
  if r==10:return shuffle(delta(a,True),4,True)
  if r==5:return delta(a,True)
  check(r==1);return a
def trial(b,r):
 t=time.perf_counter()
 with tempfile.TemporaryDirectory(prefix='tsd-') as td:
  w=Work(Path(td));a=w.encode(b,r);enc=time.perf_counter()-t;t=time.perf_counter()
  o=w.decode(a,r,len(b));dec=time.perf_counter()-t
  check(o==b,'failed round trip '+str(r))
 return a,dict(id=r,name=R[r],bytes=len(a),encode_s=enc,decode_s=dec)
def rank(b,ids,jobs):
 with ThreadPoolExecutor(jobs) as pool:rs=list(pool.map(lambda r:trial(b,r),ids))
 return sorted(rs,key=lambda a:(len(a[0]),a[1]['id']))
def sample(b,sz):
 if len(b)<=8*sz:return b
 return b''.join(b[i*(len(b)-sz)//7:i*(len(b)-sz)//7+sz] for i in range(8))
def discover(b,a):
 ids=[r for r in R if not (a.no_grid and r in grid_scan.GRID) and not (a.no_catalogue and r==11)]
 if a.exhaustive or len(b)<=4*MIB:
  rs=rank(b,ids,a.jobs);return rs[0][0],dict(selected=rs[0][1]['id'],final=[v for _,v in rs],mode='exhaustive')
 s=rank(sample(b,a.sample_kib*1024//8),ids,a.jobs)
 selected=list(dict.fromkeys([v['id'] for _,v in s[:a.shortlist]]+[1,4]))
 offset=(len(b)-4*MIB)//2;g=rank(b[offset:offset+4*MIB],selected,a.jobs)
 fids=list(dict.fromkeys([v['id'] for _,v in g[:a.finalists]]+[0]))
 print(json.dumps({'sample_best':s[0][1],'gate_best':g[0][1],'full_candidates':fids}),flush=True)
 rs=rank(b,fids,a.jobs)
 return rs[0][0],dict(selected=rs[0][1]['id'],sample_bytes=a.sample_kib*1024,sample=[v for _,v in s],gate_offset=offset,gate=[v for _,v in g],final=[v for _,v in rs],mode='sampled')
H=struct.Struct('<4sQI32s');B=struct.Struct('<BII')
def encode(a,dst):
 size=a.src.stat().st_size;bs=a.block_mib*MIB;sha=hashlib.sha256();rows=[];t=time.perf_counter()
 with a.src.open('rb') as f,dst.open('wb+') as o:
  o.write(H.pack(b'TSD1',size,bs,bytes(32)))
  while b:=f.read(bs):
   sha.update(b);payload,trace=discover(b,a);r=trace['selected'];o.write(B.pack(r,len(b),len(payload)));o.write(payload)
   trace.update(input_bytes=len(b),payload_bytes=len(payload));rows.append(trace);print(json.dumps({'selected':R[r],'raw':len(b),'payload':len(payload)}),flush=True)
  o.seek(0);o.write(H.pack(b'TSD1',size,bs,sha.digest()))
 check(sum(x['input_bytes'] for x in rows)==size)
 a.report.write_text(json.dumps(dict(input_bytes=size,archive_bytes=dst.stat().st_size,encode_s=time.perf_counter()-t,sha256=sha.hexdigest(),blocks=rows),indent=2)+'\n')
def decode(src,dst):
 with src.open('rb') as f,dst.open('wb') as out,tempfile.TemporaryDirectory(prefix='tsd-') as td:
  magic,size,bs,expected=H.unpack(f.read(H.size));check(magic==b'TSD1' and 0<bs<=MAX)
  w=Work(Path(td));sha=hashlib.sha256();done=0
  while done<size:
   r,n,z=B.unpack(f.read(B.size));check(r in R and n==min(size-done,bs) and z<=n)
   b=f.read(z);check(len(b)==z);v=w.decode(b,r,n);check(len(v)==n);sha.update(v);out.write(v);done+=n
  check(not f.read(1) and sha.digest()==expected,'checksum/trailing mismatch')
def main():
 p=argparse.ArgumentParser();sub=p.add_subparsers(dest='cmd',required=True)
 for k in ('encode','decode'):
  q=sub.add_parser(k);q.add_argument('src',type=Path);q.add_argument('dst',type=Path)
  if k=='encode':
   q.add_argument('--report',type=Path,required=True);q.add_argument('--block-mib',type=int,default=48);q.add_argument('--exhaustive',action='store_true');q.add_argument('--jobs',type=int,default=2);q.add_argument('--shortlist',type=int,default=3);q.add_argument('--finalists',type=int,default=2);q.add_argument('--sample-kib',type=int,default=512);q.add_argument('--no-grid',action='store_true');q.add_argument('--no-catalogue',action='store_true')
 a=p.parse_args();check(a.src.resolve()!=a.dst.resolve() and not a.dst.exists(),'destination exists or matches source')
 tmp=a.dst.with_name(a.dst.name+'.partial');check(not tmp.exists())
 try:
  if a.cmd=='encode':
   check(1<=a.block_mib<=48 and 1<=a.jobs<=4 and 1<=a.shortlist<=len(R) and 1<=a.finalists<=len(R) and 64<=a.sample_kib<=4096)
   check(not a.report.exists() and a.report.resolve() not in (a.src.resolve(),a.dst.resolve(),tmp.resolve()))
   encode(a,tmp)
  else:decode(a.src,tmp)
  tmp.rename(a.dst)
 except BaseException:tmp.unlink(missing_ok=True);raise
if __name__=='__main__':main()
