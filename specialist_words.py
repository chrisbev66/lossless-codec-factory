"""Archived climate numeric transforms adapted to exact raw little-endian 32-bit words.

The original climate_float.py uses unsigned bitwise arithmetic and byte shuffle
on typed arrays. Here assume no dimensions or physical meaning, preserve the
original bits (including NaNs) and any trailing partial word. XOR+shuffle is
an adaptation of the archived bitwise-XOR predictor (original used Blosc).
"""
import struct
try:
    import numpy as np
    import zstandard as z
except ImportError:
    np=z=None

RECIPES={111:('delta',1),112:('delta',9),113:('xor',1),114:('xor',9)}
NAMES={rid:f'32-bit raw {mode} + byte planes / Zstd{level}' for rid,(mode,level) in RECIPES.items()}
DT='<u4'

def available():return np is not None and z is not None

def probe(raw):
    """Conservative heuristic: high byte repeats across nearby 32-bit words.
    Doesn't infer a floating-point file type; unsupported blocks use literal.
    """
    if not available() or len(raw)<256:return False
    n=min(len(raw)//4,16384)
    words=np.frombuffer(raw,dtype=DT,count=n)
    top=words>>np.uint32(24)
    near=np.count_nonzero(top[1:]==top[:-1])
    return near*100>=70*(n-1)

# Adapted from archived climate_float.py shuffle/unshuffle/delta/accum and
# pfloat(mode=4), all operate on unsigned bit patterns, never float values.
def shuffle(a):return np.ascontiguousarray(a,dtype=DT).view('u1').reshape(-1,4).T.copy().tobytes()
def unshuffle(b):return np.frombuffer(b,'u1').reshape(4,-1).T.copy().reshape(-1).view(DT)
def predict(a,mode):
    if mode=='delta':return np.diff(a,prepend=np.zeros_like(a[:1]))
    if mode=='xor':
        d=a.copy();d[1:]=a[1:]^a[:-1];return d
    raise ValueError('Unknown predictor')
def inverse(a,mode):
    if mode=='delta':return np.cumsum(a,dtype=np.uint32).astype(DT,copy=False)
    if mode=='xor':return np.bitwise_xor.accumulate(a).astype(DT,copy=False)
    raise ValueError('Unknown predictor')

def encode(raw,rid):
    mode,level=RECIPES[rid]
    n=len(raw)//4*4; words=np.frombuffer(raw,dtype=DT,count=n//4)
    return z.ZstdCompressor(level=level).compress(shuffle(predict(words,mode)))+raw[n:]

def decode(payload,rid,n):
    if n<0 or n>48*(1<<20):raise ValueError('Word block length')
    mode,_=RECIPES[rid];tail=n%4
    a=payload[:-tail] if tail else payload
    try:
        if z.frame_content_size(a)!=n-tail:raise ValueError('Declared word predictor size mismatch')
        b=z.ZstdDecompressor().decompress(a,max_output_size=n-tail,allow_extra_data=False)
    except z.ZstdError as e:raise ValueError('Invalid word predictor stream') from e
    if len(b)!=n-tail:raise ValueError('Word predictor length mismatch')
    return inverse(unshuffle(b),mode).tobytes()+(payload[-tail:] if tail else b'')

def install(engine):
    if getattr(engine,'_specialist_words_installed',False):return engine
    if not available():raise RuntimeError('Install optional NumPy + zstandard dependencies')
    if set(RECIPES)&set(engine.R):raise RuntimeError('Specialist recipe ID collision')
    original=engine.Work; previous=engine.discover
    class Work(original):
        def encode(self,raw,rid):
            if rid not in RECIPES:return super().encode(raw,rid)
            return encode(raw,rid) if probe(raw) else raw
        def decode(self,payload,rid,n):
            return decode(payload,rid,n) if rid in RECIPES else super().decode(payload,rid,n)
    def discover(raw,args):
        for rid in RECIPES:engine.R.pop(rid,None)
        try:prior,trace=previous(raw,args)
        finally:engine.R.update(NAMES)
        best,selected=prior,trace['selected'];rows=[]
        if probe(raw):
            for rid in RECIPES:
                try:
                    payload,row=engine.trial(raw,rid);rows.append(row)
                    if len(payload)<len(best):best,selected=payload,rid
                except Exception as exc:
                    rows.append({'id':rid,'name':NAMES[rid],'exact':False,'error':type(exc).__name__})
        return best,dict(selected=selected,mode='word-predictor-discovery',prior=trace,word_trials=rows)
    engine.Work=Work;engine.discover=discover;engine.R.update(NAMES);engine._specialist_words_installed=True
    return engine
