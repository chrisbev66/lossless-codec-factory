"""Immutable predefined integers. No fitted dictionary. All matches exact.
Canonical sorted byte patterns are the shared library, not archive payload."""
from collections import defaultdict
import struct
def make():
 nums=set()
 # A bounded family of compact expressions (including known Mersenne primes).
 for base in (2,3,5,7,10,11,13,16,17,19,31,32,64,100,256):
  n=base
  while n.bit_length()<=512:
   nums.update((n,n-1,n+1));n*=base
 for e in (31,61,89,107,127):
  nums.add((1<<e)-1)
 a,b=0,1
 while b.bit_length()<=512:nums.add(b);a,b=b,a+b
 n=1
 for i in range(1,1000):
  n*=i
  if n.bit_length()>512:break
  nums.add(n)
 # Known powers, some perfect/special numbers, selected prime powers;
 # small primes themselves cannot cover the minimum profitable width.
 for n in (6,28,496,8128,33550336,8589869056,137438691328,2305843008139952128,2658455991569831744654692615953842176):
  nums.add(n)
 # 2^^5 has 65537 bits, exceeds this catalogue's 512-bit bound.
 for b in (2,3,4,5,6):
  n=b
  for h in range(2,5):
   if n>512 or n*b.bit_length()>1024:break
   n=b**n
   if n.bit_length()>512:break
   nums.add(n)
 # Canonical minimal representation both big and little endian.
 pats=set()
 for n in nums:
  w=(n.bit_length()+7)//8
  if 5<=w<=64:
   pats.add(n.to_bytes(w,'big'));pats.add(n.to_bytes(w,'little'))
 return tuple(sorted(pats))
CAT=make(); assert len(CAT)<65536
PREFIX=defaultdict(list)
for i,p in enumerate(CAT):PREFIX[p[:4]].append((p,i))
for v in PREFIX.values():v.sort(key=lambda a:(-len(a[0]),a[1]))
TRIES={}
for pfx,vs in PREFIX.items():
 root=TRIES[pfx]={}
 for p,j in vs:
  d=root
  for z in p[4:]:d=d.setdefault(z,{})
  d[-1]=j
def var(n):
 out=bytearray()
 while n>=128:out.append((n&127)|128);n>>=7
 out.append(n);return bytes(out)
def scan(b):
 records=bytearray();left=bytearray();i=last=hits=covered=0;m=len(b)
 while i+5<=m:
  node=TRIES.get(b[i:i+4]);best=None
  if node:
   k=var(i-last);threshold=len(k)+2;end=i+4
   while end<m:
    node=node.get(b[end])
    if not node:break
    end+=1
    idx=node.get(-1)
    if idx is not None and end-i>threshold:best=(end,idx,k)
  if best is None:i+=1;continue
  end,idx,k=best;left.extend(b[last:i]);records.extend(k+struct.pack('<H',idx))
  covered+=end-i;hits+=1;i=last=end
 left.extend(b[last:])
 return bytes(records),bytes(left),{'matches':hits,'covered_bytes':covered,'catalog_entries':len(CAT)}
def restore(rec,left):
 out=bytearray();i=j=0
 while i<len(rec):
  g=s=0
  while True:
   if i>=len(rec) or s>=63:raise ValueError('invalid gap')
   x=rec[i];i+=1;g|=(x&127)<<s;s+=7
   if x<128:break
  if i+2>len(rec) or j+g>len(left):raise ValueError('invalid catalogue record')
  k=struct.unpack_from('<H',rec,i)[0];i+=2
  if k>=len(CAT):raise ValueError('invalid catalogue pointer')
  out.extend(left[j:j+g]);j+=g;out.extend(CAT[k])
 out.extend(left[j:]);return bytes(out)
