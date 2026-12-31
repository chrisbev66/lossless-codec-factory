"""Optional exact BF16 exponent-lane ingredient (archived FLAR2 host experiment).

Works on aligned little-endian 16-bit words only. The probe is distribution-based,
not a file-format claim; arbitrary words are still exactly restored. TSD1 literal
fallback avoids expansion and ineligible blocks. No quantisation or model training.
"""
import ctypes as C
import pathlib, struct, sys
from collections import Counter
ROOT=pathlib.Path(__file__).resolve().parent
LIB=ROOT/'engine/bin'/('bfloat_lanes.dylib' if sys.platform=='darwin' else 'bfloat_lanes.so')
RECIPES={110:'BF16 exact exponent lanes (archived interleaved LUT)'}
HEAD=struct.Struct('<4s9s')
def available():return sys.byteorder=='little' and LIB.is_file()
def probe(raw):
    if len(raw)<512 or len(raw)%8:return False
    sample=raw[:65536]
    counts=Counter((x[0]>>7)&255 for x in struct.iter_unpack('<H',sample))
    return sum(v for _,v in counts.most_common(9))>=len(sample)//2*.75
def setup():
    lib=C.CDLL(str(LIB))
    lib.encode.argtypes=[C.c_void_p,C.c_uint32,C.c_void_p,C.c_void_p];lib.encode.restype=C.c_uint32
    lib.decode.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32,C.c_void_p,C.c_void_p];lib.decode.restype=C.c_int
    return lib
def install(engine):
    if getattr(engine,'_specialist_bfloat_installed',False):return engine
    if not available():raise RuntimeError('Build BF16 specialist helper first')
    if set(RECIPES)&set(engine.R):raise RuntimeError('BF16 recipe ID collision')
    lib=setup();previous=engine.Work;previous_discover=engine.discover
    class Work(previous):
        def encode(self,raw,rid):
            if rid not in RECIPES:return super().encode(raw,rid)
            if not probe(raw):return raw
            n=len(raw)//2
            src=C.create_string_buffer(raw)
            # 16 exponent bits per word worst-case, one sign/mantissa byte,
            # lane offsets and final safe word. n divisible by 4 ensures alignment.
            lanes=((n+8191)//8192)*32
            dst=C.create_string_buffer(3*n+4*(lanes+3)+16)
            keys=C.create_string_buffer(9)
            size=lib.encode(src,n,dst,keys)
            if size>len(dst):raise ValueError('BF16 output length')
            return HEAD.pack(b'BFL1',keys.raw)+dst.raw[:size]
        def decode(self,payload,rid,n):
            if rid not in RECIPES:return super().decode(payload,rid,n)
            if n<512 or n%8 or len(payload)<HEAD.size:raise ValueError('BF16 length')
            magic,keys=HEAD.unpack_from(payload)
            if magic!=b'BFL1' or len(set(keys))!=9:raise ValueError('BF16 header')
            body=payload[HEAD.size:];words=n//2
            lanes=((words+8191)//8192)*32
            offset_bytes=4*(lanes+1)
            if len(body)<words+offset_bytes+8 or len(body)%4:raise ValueError('BF16 payload size')
            offsets=struct.unpack_from('<'+'I'*(lanes+1),body,words)
            if offsets[0] or any(a>b for a,b in zip(offsets,offsets[1:])):raise ValueError('BF16 lane offsets')
            bit_bytes=len(body)-words-offset_bytes
            if (offsets[-1]+31)//32+1!=bit_bytes//4:raise ValueError('BF16 stream extent')
            # The archived decoder assumes each lane has enough bits for every word.
            for i in range(lanes):
                start=(i//32)*8192+i%32
                count=max(0,(min(words,((i//32)+1)*8192)-start+31)//32)
                span=offsets[i+1]-offsets[i]
                if not 2*count<=span<=16*count:raise ValueError('BF16 lane span')
            src=C.create_string_buffer(body);dst=C.create_string_buffer(n)
            if lib.decode(src,len(body),words,C.create_string_buffer(keys),dst):raise ValueError('BF16 native restore')
            return dst.raw
    def discover(raw,args):
        # Keep other registered families independent; the old search may reset R.
        for rid in RECIPES:engine.R.pop(rid,None)
        try: payload,trace=previous_discover(raw,args)
        finally:engine.R.update(RECIPES)
        if not probe(raw):return payload,trace
        try:
            packed,row=engine.trial(raw,110)
        except Exception:
            return payload,trace
        if len(packed)<len(payload):
            return packed,dict(selected=110,mode='optional-BF16-lanes',prior=trace,bfloat_trial=row)
        return payload,dict(selected=trace['selected'],mode='optional-BF16-lanes',prior=trace,bfloat_trial=row)
    engine.Work=Work;engine.discover=discover;engine.R.update(RECIPES)
    engine._specialist_bfloat_installed=True
    return engine
