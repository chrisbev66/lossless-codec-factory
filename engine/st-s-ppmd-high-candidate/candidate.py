"""Optional high-memory text recipe portfolio for ST-S; frozen Discovery unchanged.
Uses stock public-domain 7-Zip PPMd-H/I; no changes to upstream models.
Original PPMd-I recipe IDs 36..45 are preserved. New IDs are immutable.
Only high-memory candidates are gated on text-like blocks >=1 MiB.
"""
from pathlib import Path
import sys,time
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
import discovery as base
OLD={36+i:(8,o,m,0) for i,(o,m) in enumerate((o,m) for o in (4,6,8,12,16) for m in (22,24))}
HIGH={46:(8,12,26,0),47:(7,16,29,0),48:(7,25,30,0),49:(7,32,30,0),50:(7,16,30,0)}
PP={**OLD,**HIGH}
assert not set(PP).intersection(base.R)
EXE=Path(__file__).resolve().parent/'ppmd-high'
Original=base.Work;original_discover=base.discover;original_rank=base.rank;oldR=dict(base.R)
labels={r:f"PPMd-{'H' if k==7 else 'I'} O{o} M{1<<(m-20)}MiB restart" for r,(k,o,m,_) in PP.items()}
class Work(Original):
 def encode(self,b,r):
  if r not in PP:return super().encode(b,r)
  a,p=self.w/'pp-in',self.w/'pp-out';a.write_bytes(b)
  base.cmd(EXE,'enc',*PP[r],a,p)
  return p.read_bytes()
 def decode(self,b,r,n):
  if r not in PP:return super().decode(b,r,n)
  a=self.w/'pp-in';a.write_bytes(b)
  return base.cmd(EXE,'dec',*PP[r],a,n).stdout
def eligible(b):
 if len(b)<1<<20:return False
 sample=base.sample(b,65536)
 # UTF-8 bytes >=128 not assumed printable; ASCII text gate conservative.
 return sum(x in (9,10,13) or 32<=x<127 for x in sample)*100>=70*len(sample)
def discover(b,a):
 base.R.clear();base.R.update(oldR)
 t=time.perf_counter();best,trace=original_discover(b,a);frozen_time=time.perf_counter()-t
 base.R.update(labels)
 prior=original_rank(b,list(OLD),min(a.jobs,2));payload,row=prior[0]
 sel=trace['selected'];frozen_size=len(best)
 if len(payload)<len(best):best=payload;sel=row['id']
 old_size=len(best);old_id=sel
 extra=original_rank(b,list(HIGH),1) if eligible(b) else []
 if extra and len(extra[0][0])<len(best):best,sel=extra[0][0],extra[0][1]['id']
 return best,dict(selected=sel,mode='frozen+ppmd_text_optional',frozen=trace,frozen_search_s=frozen_time,frozen_payload_bytes=frozen_size,prior_payload_bytes=old_size,prior_recipe=old_id,ppmd_trials=[v for _,v in prior],high_trials=[v for _,v in extra])
base.Work=Work;base.discover=discover;base.R.update(labels)
if __name__=='__main__':base.main()
