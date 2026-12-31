import bench_physics as bp,uproot,zstandard as z,pathlib as P,json,hashlib,time,struct,sys,statistics
H=struct.Struct('<5sIII')
R=struct.Struct('<QIIIB')
def make_skeleton(path,meta,baskets):
 original=P.Path(path).read_bytes();f=uproot.open(path);pos=[]
 assert isinstance(f.file.compression,uproot.ZLIB) and f.file.compression.level==1
 for j,(ch,i,st,en,w,n,raw) in enumerate(baskets):
  m=meta[ch];br=f[m['tree']][m['branch']];k=br.basket_key(i)
  a=int(k.fSeekKey+k.fKeylen);b=int(k.fSeekKey+k.fNbytes)
  old=original[a:b]
  if old==raw:mode=0
  elif old==bytes(uproot.compression.compress(raw,f.file.compression)):mode=1
  else:raise ValueError('Original compressed payload cannot be recreated exactly')
  pos.append((a,b-a,j,len(raw),mode))
 pos.sort()
 rest=[];p=0
 for a,n,j,rawlen,mode in pos:
  assert a>=p;rest.append(original[p:a]);p=a+n
 rest.append(original[p:]);skeleton=b''.join(rest)
 directory=z.ZstdCompressor(level=3).compress(b''.join(R.pack(*r) for r in pos))
 body=z.ZstdCompressor(level=3).compress(skeleton)
 prefix=H.pack(b'STRX1',len(directory),len(body),len(original))+directory+body
 return original,prefix
def restore(ar):
 magic,ds,ss,orig_len=H.unpack_from(ar);assert magic==b'STRX1'
 off=H.size;d=z.ZstdDecompressor().decompress(ar[off:off+ds]);off+=ds;s=z.ZstdDecompressor().decompress(ar[off:off+ss]);off+=ss
 r=bp.Reader(ar[off:]);out=[];sp=0;cursor=0
 for a,n,j,rawlen,mode in R.iter_unpack(d):
  size=a-cursor;out.append(s[sp:sp+size]);sp+=size
  raw=r.block(j);assert len(raw)==rawlen
  old=raw if mode==0 else bytes(uproot.compression.compress(raw,uproot.ZLIB(1)))
  assert len(old)==n;out.append(old);cursor=a+n
 out.append(s[sp:]);result=b''.join(out);assert len(result)==orig_len
 return result
def main():
 rows=[]
 for i in map(int,sys.argv[1:]):
  p=f'{i}.root';meta,baskets=bp.read_file(p)
  t=time.perf_counter();original,prefix=make_skeleton(p,meta,baskets);prep=time.perf_counter()-t
  gold=hashlib.sha256(original).hexdigest()
  for codec in ['ST Fast','ST Size','ROOT Zstd3','ROOT Zstd19','ROOT LZMA9']:
   t=time.perf_counter();a=prefix+bp.make_archive(meta,baskets,codec);encode=time.perf_counter()-t
   dt=[]
   for _ in range(2):
    t=time.perf_counter();back=restore(a);assert hashlib.sha256(back).hexdigest()==gold;dt.append(time.perf_counter()-t)
   row=dict(file=i,name=codec,source_bytes=len(original),all_in_bytes=len(a),wrapper_bytes=len(prefix),encode_s=encode,preflight_s=prep,exact_restore_s=statistics.median(dt),sha256=gold,exact=True)
   rows.append(row);print(row,flush=True);P.Path('exact-results.json').write_text(json.dumps(rows,indent=2))
   if codec.startswith('ST'): P.Path(f'{i}-{codec.split()[1].lower()}.stroot').write_bytes(a)
if __name__=='__main__':main()
