"""Optional ST Discovery calendar ingredient. Original recipes and reader IDs remain frozen.
IDs 80/81 are reserved here for canonical calendar dates / zoned second-resolution records.
Exact framing retains any partial leading/trailing records. Non-eligible blocks fall back.
"""
import importlib.util, sys, struct, re
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(Path(__file__).resolve().parent))
import calendar_adapter as cal
import st_calendar as clocklib
spec=importlib.util.spec_from_file_location('calendar_previous', ROOT/'general-extras'/'candidate.py')
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old);base=old.base
Previous=base.Work;previous_discover=base.discover
EXTRA={80:'Calendar date partition / epoch adaptive',81:'Calendar zoned time / offset dictionary adaptive'}
assert not set(EXTRA)&set(base.R)
FRAME=struct.Struct('<4sIII')
RX=re.compile(rb'\d{8}T\d{6}[+-]\d{4}\[[^\]\n]+\]\n')
def date_region(b):
 if len(b)<24:return None
 # Whole-record alignment is usually zero; allow incomplete edge bytes at archive blocks.
 for x in range(8):
  y=x+((len(b)-x)//8)*8
  if y-x<24 or not b[x:y].isdigit():continue
  try:
   sample=b[x:x+min(y-x,64)];clocklib.date_parse(sample)
   return x,y
  except ValueError:pass
 return None
def ts_region(b):
 if len(b)<64:return None
 x=0
 if not RX.match(b):
  q=b.find(b'\n',0,256)
  if q<0:return None
  x=q+1
 y=b.rfind(b'\n')+1
 if y<=x:return None
 # Fast lexical gate; complete validation occurs in adapter and equality check.
 m=RX.match(b,x)
 if not m:return None
 if not RX.match(b,m.end()) and m.end()!=y:return None
 return x,y
def region(b,r):return date_region(b) if r==80 else ts_region(b)
def eligible_ids(b):return [r for r in EXTRA if region(b,r) is not None]
class Work(Previous):
 def encode(self,b,r):
  if r not in EXTRA:return super().encode(b,r)
  rg=region(b,r)
  if rg is None:return b'STCR'+b
  x,y=rg;kind='date' if r==80 else 'zoned-timestamp'
  try:
   a,name,_=cal.encode(b[x:y],kind)
   # Native direct Zstd is supported as a fallback; do not use it as a date-specific
   # win on falsely detected blocks or unrecognized lexical forms.
   if name=='direct-Zstd19':return b'STCR'+b
   result=FRAME.pack(b'STCF',x,len(a),len(b)-y)+b[:x]+a+b[y:]
   if len(result)>=len(b) or self.decode(result,r,len(b))!=b:return b'STCR'+b
   return result
  except (AssertionError,ValueError,IndexError,OverflowError):return b'STCR'+b
 def decode(self,b,r,n):
  if r not in EXTRA:return super().decode(b,r,n)
  if b[:4]==b'STCR':
   out=b[4:];base.check(len(out)==n);return out
  base.check(len(b)>=FRAME.size,'short calendar framing')
  magic,x,k,z=FRAME.unpack_from(b);base.check(magic==b'STCF' and FRAME.size+x+k+z==len(b),'calendar framing')
  p=FRAME.size+x;out=b[FRAME.size:p]+cal.decode(b[p:p+k])+b[p+k:]
  base.check(len(out)==n,'calendar length');return out
def discover(b,a):
 # Preserve prior selection and search behavior. Trial new typed candidates only after
 # the old search; old optional layers reset the registry, so restore IDs afterwards.
 prior,trace=previous_discover(b,a);base.R.update(EXTRA)
 ids=eligible_ids(b);rows=base.rank(b,ids,1) if ids else []
 best,sel=prior,trace['selected']
 if rows and len(rows[0][0])<len(best):best,sel=rows[0][0],rows[0][1]['id']
 return best,dict(selected=sel,mode='optional-calendar-ingredient',prior=trace,prior_recipe=trace['selected'],prior_payload_bytes=len(prior),calendar_trials=[v for _,v in rows])
base.Work=Work;base.discover=discover;base.R.update(EXTRA)
if __name__=='__main__':base.main()

