"""Synthetic raw-word predictor, training-only select then independent holdout."""
import pathlib,sys,tempfile,platform,json
root=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'tests'))
import specialist_words as s,workbench_worker as w
from test_specialist_words import fixture
def main():
    e=s.install(w.load_engine(False))
    results={'source':'generated slowly varying little-endian float32 word stream + 3 trailing bytes; no netCDF or customer data','platform':platform.platform(),'block_kib':64,'objective':'archive bytes on training','training':[],'holdout':[]}
    with tempfile.TemporaryDirectory() as td:
        d=pathlib.Path(td)
        for seed,key in [(47,'training'),(89,'holdout')]:
            src=d/f'{key}.bin';src.write_bytes(fixture(seed));rows=results[key]
            for rid in list(s.RECIPES) if seed==47 else [results['frozen_method']]:
                row=w.trial(e,src,rid,64,d/f'{key}-{rid}.tt',d,w.sha(src));row['kind']='specialist';rows.append(row)
            if seed==47:results['frozen_method']=min(rows,key=lambda r:r['archive_bytes'])['method']
            for rid in (111,112):
                level=s.RECIPES[rid][1];original=e.Work
                class Control(original):
                    def encode(self,raw,r):return s.z.ZstdCompressor(level=level).compress(raw) if r==rid else super().encode(raw,r)
                    def decode(self,p,r,n):return s.z.ZstdDecompressor().decompress(p,max_output_size=n,allow_extra_data=False) if r==rid else super().decode(p,r,n)
                e.Work=Control
                try:row=w.trial(e,src,rid,64,d/f'{key}-control-{rid}.tt',d,w.sha(src))
                finally:e.Work=original
                row['name']=f'Matched direct Zstd{level} + TSD1';row['kind']='control';rows.append(row)
    print(json.dumps(results,indent=2))
if __name__=='__main__':main()
