"""Source-backed optional low-count uint8 transform (archived cryo-EM).

Generic byte-block ingredient, not a decoder for EER/MRC/TIFF containers.
"""
import ctypes as C
import platform
from pathlib import Path

ROOT=Path(__file__).resolve().parent
LIB=ROOT/'engine/bin'/('count_lanes.dylib' if platform.system()=='Darwin' else 'count_lanes.so')
RECIPES={106:1,107:3,108:9}
NAMES={rid:f'Low-count 2-bit + exact overflow / Zstd{level}' for rid,level in RECIPES.items()}

def available():return LIB.is_file()

def probe(raw):
    """Gate on low-count byte distribution, not guessed image metadata."""
    sample=raw[:65536]
    return len(sample)>=64 and sum(sample.count(bytes([v])) for v in range(4))*100>=85*len(sample)

def helper():
    lib=C.CDLL(str(LIB))
    lib.cryo_encode.argtypes=[C.c_void_p,C.c_size_t,C.c_void_p,C.c_size_t,C.c_int]
    lib.cryo_encode.restype=C.c_size_t
    lib.cryo_decode.argtypes=[C.c_void_p,C.c_size_t,C.c_void_p,C.c_size_t]
    lib.cryo_decode.restype=C.c_int
    return lib

def install(engine):
    if getattr(engine,'_specialist_counts_installed',False):return engine
    if not available():raise RuntimeError('Build optional count helper (python3 build_count_specialist.py)')
    if set(RECIPES)&set(engine.R):raise RuntimeError('Specialist recipe ID collision')
    lib=helper(); original=engine.Work; previous=engine.discover
    class Work(original):
        def encode(self,raw,rid):
            if rid not in RECIPES:return super().encode(raw,rid)
            if not probe(raw):return raw
            buf=C.create_string_buffer(2*len(raw)+4096)
            n=lib.cryo_encode(raw,len(raw),buf,len(buf),RECIPES[rid])
            if not n or n>len(buf):raise ValueError('Count transform compression failed')
            return buf.raw[:n]
        def decode(self,payload,rid,n):
            if rid not in RECIPES:return super().decode(payload,rid,n)
            if n<0 or n>48*(1<<20):raise ValueError('Count block length')
            buf=C.create_string_buffer(n)
            if not lib.cryo_decode(payload,len(payload),buf,n):raise ValueError('Invalid count transform')
            return buf.raw
    def discover(raw,args):
        for rid in RECIPES:engine.R.pop(rid,None)
        try: prior,trace=previous(raw,args)
        finally:engine.R.update(NAMES)
        best,selected=prior,trace['selected'];rows=[]
        if probe(raw):
            for rid in RECIPES:
                try:
                    payload,row=engine.trial(raw,rid);rows.append(row)
                    if len(payload)<len(best):best,selected=payload,rid
                except Exception as exc:
                    rows.append({'id':rid,'name':NAMES[rid],'exact':False,'error':type(exc).__name__})
        return best,dict(selected=selected,mode='low-count-discovery',prior=trace,count_trials=rows)
    engine.Work=Work;engine.discover=discover;engine.R.update(NAMES);engine._specialist_counts_installed=True
    return engine
