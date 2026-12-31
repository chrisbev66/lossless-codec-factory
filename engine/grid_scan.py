"""Reversible diagonal permutations. ID mapping is immutable in TSD1.
Global variant cyclically shifts rows then reads columns.
Local variant does the same inside independent W x W tiles.
Partial final row/tile is unchanged, no position sidecar."""
GRID={}
for mode,widths,base in (('global',(8,16,32,64,128,256),16),('tile',(4,8,16,32),28)):
 for i,w in enumerate(widths):
  for j,s in enumerate((-1,1)):
   GRID[base+2*i+j]=(mode,w,s)
def name(r):
 m,w,s=GRID[r];return f'Diagonal-{m}-{w}-s{s:+d}/sequence+P8'
def global_scan(b,width,slope,inverse=False):
 n=len(b)//width*width;rows=n//width;tail=b[n:];grid=b[:n]
 if inverse:
  out=bytearray(n)
  for x in range(width):out[x::width]=grid[x*rows:(x+1)*rows]
  grid=out
 shifted=bytearray(n)
 for y in range(rows):
  i=y*width;row=grid[i:i+width];k=(y*slope)%width
  if inverse:k=(-k)%width
  shifted[i:i+width]=row[k:]+row[:k]
 return (bytes(shifted) if inverse else b''.join(shifted[x::width] for x in range(width)))+tail
def tile_scan(b,w,s,rev=False):
 d=w*w;n=len(b)//d*d
 if not n:return b
 p=[y*w+(x+s*y)%w for x in range(w) for y in range(w)]
 if rev:
  inv=[0]*d
  for i,j in enumerate(p):inv[j]=i
  p=inv
 out=bytearray(n)
 for i,j in enumerate(p):out[i:n:d]=b[j:n:d]
 return bytes(out)+b[n:]
def transform(b,r,rev=False):
 mode,w,s=GRID[r]
 return (global_scan if mode=='global' else tile_scan)(b,w,s,rev)
