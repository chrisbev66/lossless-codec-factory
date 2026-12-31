"""Optional GP recipes. Existing IDs and ordinary Discovery entry point unchanged."""
from pathlib import Path
import sys,lzma,hashlib,struct,importlib.util
ROOT=Path(__file__).resolve().parent.parent
spec=importlib.util.spec_from_file_location("ppmd_high_candidate",ROOT/"st-s-ppmd-high-candidate"/"candidate.py")
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
base=old.base
Previous=base.Work;previous_discover=base.discover
EXTRA={51:'Core Mix P8-64',52:'Exact repeats+one correction/P8-64',53:'Exact repeats+one correction/XZ-9 whole',54:'Exact repeats+one correction/XZ-9 residual16MiB parallel'}
assert not set(EXTRA)&set(base.R)
U=ROOT/'ultra-p8-64'/'bin'
def available():
 return all((U/f).is_file() for f in ('coreencode','coredecode_parallel','fast_whole','fast_parallel'))
def check(x,msg='invalid extra recipe'):base.check(x,msg)
class Work(Previous):
 def p64(self,b,dec=False):
  if not b:return b''
  f,g=self.w/'p64in',self.w/'p64out';f.write_bytes(b)
  base.cmd(U/('coredecode_parallel' if dec else 'coreencode'),f,g,*([1] if dec else []))
  return g.read_bytes()
 def split(self,b):
  f,e,c=(self.w/x for x in ('src','expr','corr'));f.write_bytes(b)
  base.cmd(ROOT/'bin'/'seq','enc',f,e,c,16,3,1)
  return base.extract(e.read_bytes())+(c.read_bytes(),)
 def encode(self,b,r):
  if r not in EXTRA:return super().encode(b,r)
  check(available(),'build optional general extras first')
  if r==51:return self.p64(b)
  fields=self.split(b)
  if r==52:return base.wrap([self.p64(x) for x in fields])
  out=bytearray(base.H.pack(b'THY1',len(b),48<<20,hashlib.sha256(b).digest()))
  for k,field in enumerate(fields):
   step=(16<<20) if r==54 and k==3 else max(1,len(field))
   chunks=[field[i:i+step] for i in range(0,len(field),step)]
   out.extend(struct.pack('<I',len(chunks)))
   for chunk in chunks:
    z=lzma.compress(chunk,preset=9)
    out.extend(struct.pack('<IBI',len(chunk),1,len(z)));out.extend(z)
  return bytes(out)
 def decode(self,b,r,n):
  if r not in EXTRA:return super().decode(b,r,n)
  check(available(),'build optional general extras first')
  if r==51:return self.p64(b,True)
  if r==52:
   *parts,c=[self.p64(x,True) for x in base.unwrap(b,4)]
   f,g,h=(self.w/x for x in ('expr','corr','restored'))
   f.write_bytes(base.merge(*parts));g.write_bytes(c)
   base.cmd(ROOT/'bin'/'seq','dec',f,g,h,0);return h.read_bytes()
  magic,size,bs,sha=base.H.unpack_from(b);check(magic==b'THY1' and size==n and bs==48<<20)
  f,g=self.w/'thyin',self.w/'thyout';f.write_bytes(b)
  base.cmd(U/('fast_parallel' if r==54 else 'fast_whole'),f,g)
  v=g.read_bytes();check(len(v)==n and hashlib.sha256(v).digest()==sha)
  return v
def discover(b,a):
 payload,trace=previous_discover(b,a)
 prior=trace['selected'];prior_size=len(payload);base.R.update(EXTRA)
 rows=base.rank(b,list(EXTRA),1) if available() else []
 selected=prior
 if rows and len(rows[0][0])<len(payload):
  payload,selected=rows[0][0],rows[0][1]['id']
 return payload,dict(selected=selected,mode='optional-general-extras',prior=trace,prior_recipe=prior,prior_payload_bytes=prior_size,extra_trials=[v for _,v in rows])
base.Work=Work;base.discover=discover;base.R.update(EXTRA)
if __name__=='__main__':base.main()
