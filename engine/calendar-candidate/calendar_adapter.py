"""Optional ST Calendar ingredient adapter; self-identifying raw/Zstd and typed frames.
The existing codec factory is unchanged; use this adapter as an explicit candidate.
"""
import argparse,json,time,hashlib
from pathlib import Path
import zstandard as z
import st_calendar as c
def decode(b):
 if b[:4]==b'\x28\xb5\x2f\xfd':b=z.ZstdDecompressor().decompress(b)
 if b[:4]==b'SCD1':return c.date_decode(b)
 if b[:4]==b'SCT1':return c.ts_decode(b)
 return b
def encode(raw,kind):
 # Only canonical inputs are eligible; raw Zstd remains the fallback.
 options=[('direct-Zstd19',z.ZstdCompressor(level=19,threads=0).compress(raw))]
 enc,dec,modes=(c.date_encode,c.date_decode,range(1,8)) if kind=='date' else (c.ts_encode,c.ts_decode,range(1,6))
 labels=['literal','epoch-base-bitpack','epoch-delta-bitpack','epoch-delta-varint','month-library','month-runs','month-bitmap','epoch-bitmap'] if kind=='date' else ['literal','UTC-delta+zones','month-library+zones','month-runs+zones','epoch-day+zones','month-runs+HMS-bytes+zones']
 for mode in modes:
  try:
   a=enc(raw,mode)
   if dec(a)!=raw:continue
   options.extend([(labels[mode],a),(labels[mode]+'+Zstd19',z.ZstdCompressor(level=19,threads=0).compress(a))])
  except (AssertionError,ValueError,IndexError,OverflowError):continue
 name,out=min(options,key=lambda x:len(x[1]))
 assert decode(out)==raw
 return out,name,[(n,len(a)) for n,a in options]
def main():
 p=argparse.ArgumentParser();p.add_argument('operation',choices=['pack','unpack']);p.add_argument('source');p.add_argument('destination');p.add_argument('--type',choices=['date','zoned-timestamp'],default='date');args=p.parse_args()
 src=Path(args.source);dst=Path(args.destination);assert not dst.exists()
 raw=src.read_bytes();t=time.perf_counter()
 if args.operation=='pack':
  a,name,options=encode(raw,args.type);print(json.dumps(dict(selected=name,source_bytes=len(raw),archive_bytes=len(a),sha256=hashlib.sha256(raw).hexdigest(),options=options,wall_s=time.perf_counter()-t,exact=True)))
 else:
  a=decode(raw);print('RESTORED',len(a),hashlib.sha256(a).hexdigest())
 dst.write_bytes(a)
if __name__=='__main__':main()

