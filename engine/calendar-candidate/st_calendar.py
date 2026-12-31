"""ST Calendar ingredient prototype: exact dates, month partitions, named zone + actual offset.
Only canonical fixed-format input in these trials. All dictionaries and headers counted.
"""
from pathlib import Path
import datetime as dt,calendar,re,struct,urllib.request,zipfile,io,csv,json,hashlib,random,time,math
from zoneinfo import ZoneInfo
import zstandard as z
P=Path('.'); epoch=dt.date(1970,1,1); utc=dt.timezone.utc
def sha(b):return hashlib.sha256(b).hexdigest()
def v(n):
 assert n>=0;b=bytearray()
 while n>=128:b.append((n&127)|128);n>>=7
 b.append(n);return b
def rv(b,p):
 n=0;s=0
 while True:
  x=b[p];p+=1;n|=(x&127)<<s
  if not x&128:return n,p
  s+=7;assert s<70
def zz(n):return n*2 if n>=0 else -n*2-1
def unzz(n):return n//2 if n%2==0 else -(n//2)-1
def bw(vals):return max(vals,default=0).bit_length()
def bp(vals,w):
 b=bytearray();acc=bits=0
 for x in vals:
  assert 0<=x<1<<w if w else x==0
  acc|=x<<bits;bits+=w
  while bits>=8:b.append(acc&255);acc>>=8;bits-=8
 if bits:b.append(acc&255)
 return bytes(b)
def ub(b,p,n,w):
 vals=[];acc=bits=0;mask=(1<<w)-1
 for i in range(n):
  while bits<w:acc|=b[p]<<bits;p+=1;bits+=8
  vals.append(acc&mask);acc>>=w;bits-=w
 return vals,p
def date_text(days):return b''.join(f'{d.year:04d}{d.month:02d}{d.day:02d}'.encode() for d in (epoch+dt.timedelta(days=x) for x in days))
def date_parse(raw):
 assert len(raw)%8==0
 return [(dt.date(int(raw[i:i+4]),int(raw[i+4:i+6]),int(raw[i+6:i+8]))-epoch).days for i in range(0,len(raw),8)]
def month_fields(days):
 ds=[epoch+dt.timedelta(days=x) for x in days];starts=[(d.replace(day=1)-epoch).days for d in ds]
 lib=sorted(set(starts));ids={x:i for i,x in enumerate(lib)}
 return lib,[ids[x] for x in starts],[d.day-1 for d in ds]
def delta_pack(vals):
 first=vals[0] if vals else 0;d=[zz(b-a) for a,b in zip(vals,vals[1:])];w=bw(d)
 return v(zz(first))+bytes([w])+bp(d,w)
def delta_unpack(b,p,n):
 a,p=rv(b,p);w=b[p];p+=1;d,p=ub(b,p,max(0,n-1),w)
 out=[unzz(a)] if n else []
 for x in d:out.append(out[-1]+unzz(x))
 return out,p
def month_pack(days,runs=False):
 lib,ids,offs=month_fields(days);n=len(days)
 # One stored partition-start ordinal per month, delta coded as a dictionary.
 b=bytearray(v(len(lib))+delta_pack(lib))
 if runs:
  seq=[]
  for i in ids:
   if seq and seq[-1][0]==i:seq[-1][1]+=1
   else:seq.append([i,1])
  b+=v(len(seq))
  for i,k in seq:b+=v(i)+v(k)
 else:
  w=bw(ids);b+=bytes([w])+bp(ids,w)
 b+=bp(offs,5);return bytes(b)
def month_unpack(b,p,n,runs=False):
 k,p=rv(b,p);lib,p=delta_unpack(b,p,k);ids=[]
 if runs:
  r,p=rv(b,p)
  for _ in range(r):
   x,p=rv(b,p);c,p=rv(b,p);ids.extend([x]*c)
 else:
  w=b[p];p+=1;ids,p=ub(b,p,n,w)
 offs,p=ub(b,p,n,5);assert len(ids)==n
 return [lib[i]+o for i,o in zip(ids,offs)],p
def date_encode(raw,mode):
 d=date_parse(raw);n=len(d);b=bytearray(b'SCD1'+bytes([mode])+v(n))
 if mode==0:b+=raw
 elif mode==1:
  a=min(d);d1=[x-a for x in d];w=bw(d1);b+=v(zz(a))+bytes([w])+bp(d1,w)
 elif mode==2:b+=delta_pack(d)
 elif mode==3:
  b+=v(zz(d[0]))
  for a,c in zip(d,d[1:]):b+=v(zz(c-a))
 elif mode==4:b+=month_pack(d,False)
 elif mode==5:b+=month_pack(d,True)
 elif mode==6:
  # Sorted unique dates: store month presence bitmap plus direction.
  assert d==sorted(set(d)) or d==sorted(set(d),reverse=True)
  reverse=int(d[0]>d[-1]);lib,ids,offs=month_fields(d);masks=[0]*len(lib)
  for i,o in zip(ids,offs):masks[i]|=1<<o
  b+=bytes([reverse])+v(len(lib))+delta_pack(lib)+b''.join(struct.pack('<I',x) for x in masks)
 elif mode==7:
  # Strong generic ordered-date comparison: global epoch-day bitmap.
  assert d==sorted(set(d)) or d==sorted(set(d),reverse=True)
  a=min(d);span=max(d)-a+1;mask=bytearray((span+7)//8)
  for x in d:mask[(x-a)//8]|=1<<((x-a)%8)
  b+=bytes([int(d[0]>d[-1])])+v(zz(a))+v(span)+mask
 return bytes(b)
def date_decode(b):
 assert b[:4]==b'SCD1';mode=b[4];n,p=rv(b,5)
 if mode==0:assert len(b)-p==n*8;return b[p:]
 if mode==1:
  a,p=rv(b,p);w=b[p];p+=1;q,p=ub(b,p,n,w);d=[unzz(a)+x for x in q]
 elif mode==2:d,p=delta_unpack(b,p,n)
 elif mode==3:
  a,p=rv(b,p);d=[unzz(a)]
  for _ in range(n-1):a,p=rv(b,p);d.append(d[-1]+unzz(a))
 elif mode in (4,5):d,p=month_unpack(b,p,n,mode==5)
 elif mode==6:
  rev=b[p];p+=1;k,p=rv(b,p);lib,p=delta_unpack(b,p,k);d=[]
  for x in lib:
   m,=struct.unpack_from('<I',b,p);p+=4;d.extend(x+j for j in range(31) if m>>j&1)
  if rev:d.reverse()
 elif mode==7:
  rev=b[p];p+=1;a,p=rv(b,p);span,p=rv(b,p);d=[unzz(a)+i for i in range(span) if b[p+i//8]>>(i%8)&1];p+=(span+7)//8
  if rev:d.reverse()
 else:raise ValueError(mode)
 assert len(d)==n and p==len(b)
 return date_text(d)
def offset_seconds(s):
 sign=1 if s[0]=='+' else -1
 return sign*(int(s[1:3])*3600+int(s[3:5])*60)
def timestamp_parse(raw):
 ds=[];times=[];zs=[];seconds=[]
 for line in raw.decode().splitlines():
  m=re.fullmatch(r'(\d{8})T(\d{6})([+-]\d{4})\[([^\]]+)\]',line);assert m
  d=date_parse(m[1].encode())[0];s=int(m[2][:2])*3600+int(m[2][2:4])*60+int(m[2][4:])
  ds.append(d);times.append(s);zs.append((m[3],m[4]));seconds.append(d*86400+s-offset_seconds(m[3]))
 return ds,times,zs,seconds
def zone_pack(zs):
 lib=sorted(set(zs));i={x:j for j,x in enumerate(lib)};ids=[i[x] for x in zs];w=bw(ids)
 return v(len(lib))+b''.join(off.encode()+v(len(name.encode()))+name.encode() for off,name in lib)+bytes([w])+bp(ids,w)
def zone_unpack(b,p,n):
 k,p=rv(b,p);lib=[]
 for _ in range(k):
  off=b[p:p+5].decode();p+=5;l,p=rv(b,p);name=b[p:p+l].decode();p+=l;lib.append((off,name))
 w=b[p];p+=1;ids,p=ub(b,p,n,w)
 return [lib[i] for i in ids],p
def ts_encode(raw,mode):
 d,s,zones,seconds=timestamp_parse(raw);n=len(d);b=bytearray(b'SCT1'+bytes([mode])+v(n))
 if mode==0:return bytes(b)+raw
 b+=zone_pack(zones)
 if mode==1:b+=delta_pack(seconds)
 elif mode==2:
  b+=month_pack(d,False)+bp(s,17)
 elif mode==3:
  b+=month_pack(d,True)+bp(s,17)
 elif mode==5:
  # Separate hour/minute/second byte planes, same exact local-date and zone streams.
  b+=month_pack(d,True)+bytes(x//3600 for x in s)+bytes((x//60)%60 for x in s)+bytes(x%60 for x in s)
 elif mode==4:
  # Generic absolute epoch-day partition (no calendar interpretation), seconds-of-day.
  a=min(d);q=[x-a for x in d];w=bw(q);b+=v(zz(a))+bytes([w])+bp(q,w)+bp(s,17)
 return bytes(b)
def ts_decode(b):
 assert b[:4]==b'SCT1';mode=b[4];n,p=rv(b,5)
 if mode==0:return b[p:]
 zones,p=zone_unpack(b,p,n)
 if mode==1:
  secs,p=delta_unpack(b,p,n);pairs=[divmod(s+offset_seconds(j[0]),86400) for s,j in zip(secs,zones)];d,s=zip(*pairs)
 elif mode in (2,3):
  d,p=month_unpack(b,p,n,mode==3);s,p=ub(b,p,n,17)
 elif mode==5:
  d,p=month_unpack(b,p,n,True);hh=b[p:p+n];mm=b[p+n:p+2*n];ss=b[p+2*n:p+3*n];p+=3*n;s=[a*3600+b0*60+c for a,b0,c in zip(hh,mm,ss)]
 elif mode==4:
  a,p=rv(b,p);w=b[p];p+=1;q,p=ub(b,p,n,w);d=[unzz(a)+x for x in q];s,p=ub(b,p,n,17)
 else:raise ValueError(mode)
 assert p==len(b)
 out=[]
 for x,y,(off,name) in zip(d,s,zones):
  date=epoch+dt.timedelta(days=x);day=f'{date.year:04d}{date.month:02d}{date.day:02d}';hh,rem=divmod(y,3600);mm,ss=divmod(rem,60);out.append(f'{day}T{hh:02d}{mm:02d}{ss:02d}{off}[{name}]\n')
 return ''.join(out).encode()
def benchmark(label,raw,enc,dec,modes):
 out=[]
 for mode,name in modes:
  a=time.perf_counter();f=enc(raw,mode);e=time.perf_counter()-a
  a=time.perf_counter();r=dec(f);d=time.perf_counter()-a;assert r==raw
  a=time.perf_counter();c=z.ZstdCompressor(level=19,threads=0).compress(f);ze=time.perf_counter()-a
  a=time.perf_counter();fr=z.ZstdDecompressor().decompress(c);rr=dec(fr);zd=time.perf_counter()-a
  assert rr==raw
  out.append(dict(mode=name,archive_bytes=len(f),zstd19_bytes=len(c),encode_s=e,decode_s=d,zstd19_encode_s=e+ze,zstd19_decode_s=zd,exact=True))
 # The direct ordinary compressor has no custom calendar header.
 a=time.perf_counter();c=z.ZstdCompressor(level=19,threads=0).compress(raw);e=time.perf_counter()-a
 a=time.perf_counter();rr=z.ZstdDecompressor().decompress(c);d=time.perf_counter()-a;assert rr==raw
 result=dict(dataset=label,raw_bytes=len(raw),raw_sha256=sha(raw),direct_zstd19_bytes=len(c),direct_encode_s=e,direct_decode_s=d,recipes=out,all_exact=True)
 print(json.dumps(result),flush=True);return result
def main():
 url='https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip'
 data=urllib.request.urlopen(url,timeout=30).read();(P/'ecb-source.zip').write_bytes(data)
 with zipfile.ZipFile(io.BytesIO(data)) as f:
  name=next(n for n in f.namelist() if n.lower().endswith('.csv'));csvdata=f.read(name)
 rows=list(csv.DictReader(io.StringIO(csvdata.decode('utf-8-sig'))));dates=[r['Date'].replace('-','').encode() for r in rows];raw=b''.join(dates)
 ords=date_parse(raw);assert len(ords)==len(set(ords))
 manifest=dict(source=url,source_sha256=sha(data),csv_sha256=sha(csvdata),date_count=len(ords),first=dates[0].decode(),last=dates[-1].decode(),canonical='YYYYMMDD 8 ASCII bytes per record; only dates extracted, no exchange-rate values')
 (P/'manifest.json').write_text(json.dumps(manifest,indent=2));(P/'ecb-dates.bin').write_bytes(raw)
 modes=list(enumerate(['literal','epoch-base-bitpack','epoch-delta-bitpack','epoch-delta-varint','month-library-ID+5bit-offset','month-run+5bit-offset','month-bitmap','epoch-bitmap']))
 results=[benchmark('ECB historical published business dates (original order)',raw,date_encode,date_decode,modes)]
 rng=random.Random(20261224);sh=dates.copy();rng.shuffle(sh);rr=b''.join(sh)
 results.append(benchmark('ECB same dates shuffled (stress control)',rr,date_encode,date_decode,modes[:6]))
 repeat=[rng.choice(dates) for _ in range(30000)]
 results.append(benchmark('ECB observed dates sampled with replacement (synthetic order)',b''.join(repeat),date_encode,date_decode,modes[:6]))
 zones=['UTC','Europe/London','America/New_York','Asia/Kolkata','Australia/Sydney']
 start=dt.datetime(2024,1,1,tzinfo=utc);t=start;lines=[]
 for i in range(30000):
  t+=dt.timedelta(seconds=rng.randrange(60,9000));zone=zones[i%len(zones)];loc=t.astimezone(ZoneInfo(zone))
  lines.append(loc.strftime('%Y%m%dT%H%M%S%z')+'['+zone+']\n')
 # Explicit DST fall-back duplicate local wall time: different offsets retained.
 for fold in (0,1):
  loc=dt.datetime(2024,11,3,1,30,tzinfo=ZoneInfo('America/New_York'),fold=fold);lines.append(loc.strftime('%Y%m%dT%H%M%S%z')+'[America/New_York]\n')
 ts=''.join(lines).encode();(P/'synthetic-zone-test.txt').write_bytes(ts)
 results.append(benchmark('Synthetic timestamp + named zone + exact UTC offsets (DST fold included)',ts,ts_encode,ts_decode,list(enumerate(['literal','UTC-epoch-delta+zone-dictionary','month-library+seconds+zone-dictionary','month-runs+seconds+zone-dictionary','epoch-day-base+seconds+zone-dictionary']))))
 (P/'calendar-results.json').write_text(json.dumps(results,indent=2));print('complete',manifest,flush=True)
if __name__=='__main__':
 import argparse
 parser=argparse.ArgumentParser(description='Optional ECB calendar research benchmark; explicitly opt in to network access.')
 parser.add_argument('--download-ecb',action='store_true',required=True,help='Download the public ECB historical-date CSV ZIP.')
 parser.add_argument('--output-dir',type=Path,required=True,help='New directory for benchmark artefacts; must not already exist.')
 args=parser.parse_args()
 P=args.output_dir.resolve()
 P.mkdir(parents=True,exist_ok=False)
 main()

