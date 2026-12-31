"""Generated raw uint8 count streams; matched direct Zstd and frozen holdout."""
import pathlib,sys,tempfile,platform,json,ctypes as C
root=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'tests'))
import specialist_counts as s,workbench_worker as w
from test_specialist_counts import fixture
def main():
    e=s.install(w.load_engine(False));lib=s.helper()
    lib.ZSTD_compress.argtypes=[C.c_void_p,C.c_size_t,C.c_void_p,C.c_size_t,C.c_int]
    lib.ZSTD_compress.restype=C.c_size_t
    lib.ZSTD_decompress.argtypes=[C.c_void_p,C.c_size_t,C.c_void_p,C.c_size_t]
    lib.ZSTD_decompress.restype=C.c_size_t
    results={'source':'generated sparse uint8 counts with occasional exact high-count overflow, no real microscopy or customer data','platform':platform.platform(),'block_kib':64,'objective':'archive bytes on training','training':[],'holdout':[]}
    with tempfile.TemporaryDirectory() as td:
        d=pathlib.Path(td)
        for seed,key in [(47,'training'),(89,'holdout')]:
            src=d/f'{key}.bin';src.write_bytes(fixture(seed));rows=results[key]
            for rid in list(s.RECIPES) if seed==47 else [results['frozen_method']]:
                row=w.trial(e,src,rid,64,d/f'{key}-{rid}.tt',d,w.sha(src))
                row['kind']='specialist';rows.append(row)
            if seed==47:results['frozen_method']=min(rows,key=lambda r:r['archive_bytes'])['method']
            for rid,level in s.RECIPES.items():
                original=e.Work
                class Control(original):
                    def encode(self,raw,r):
                        if r!=rid:return super().encode(raw,r)
                        out=C.create_string_buffer(2*len(raw)+4096)
                        n=lib.ZSTD_compress(out,len(out),raw,len(raw),level)
                        if n>len(out):raise ValueError('Direct compress')
                        return out.raw[:n]
                    def decode(self,p,r,n):
                        if r!=rid:return super().decode(p,r,n)
                        out=C.create_string_buffer(n)
                        if lib.ZSTD_decompress(out,n,p,len(p))!=n:raise ValueError('Direct decode')
                        return out.raw
                e.Work=Control
                try:row=w.trial(e,src,rid,64,d/f'{key}-control-{rid}.tt',d,w.sha(src))
                finally:e.Work=original
                row['name']=f'Matched direct Zstd{level} + TSD1';row['kind']='control';rows.append(row)
    print(json.dumps(results,indent=2))
if __name__=='__main__':main()
