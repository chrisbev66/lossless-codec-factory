"""Synthetic-only reproducible structured-JSON recipe discovery, with matched controls."""
import pathlib,sys,tempfile,json,subprocess,time,platform
root=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import specialist_ingredients as s, workbench_worker as w

def fixture(seed):
    return b'\r\n'.join((f'{{"category":"test-{j%13}","id":{seed*100000+j},"amount":{j%500}.00,"notation":"a\\\\b","active":true}}'.encode() for j in range(13000)))+b'\r\n'

def main():
    engine=s.install(w.load_engine(False))
    out={'source':'generated structured JSON/NDJSON, no user/client or public-source content','platform':platform.platform(),'block_kib':256,'objective':'minimum all-in bytes on training', 'training':[], 'holdout':[]}
    with tempfile.TemporaryDirectory() as td:
        d=pathlib.Path(td)
        def direct(src,rid):
            # Native mode 0, same MJA1 bytes and outer TSD1 headers, same entropy level.
            original=engine.Work
            class Control(original):
                def encode(self,raw,r):
                    if r!=rid: return super().encode(raw,r)
                    a,b=self.w/'ctrl-input',self.w/'ctrl-arc'
                    a.write_bytes(raw)
                    subprocess.run([str(s.BIN),'encode',str(a),str(b),'0',str(s.RECIPES[r][1]),'1'],check=True,capture_output=True)
                    return b.read_bytes()
            engine.Work=Control
            try: return w.trial(engine,src,rid,256,d/'control.tt',d,w.sha(src))
            finally:
                engine.Work=original
                (d/'control.tt').unlink(missing_ok=True)
        for seed,key in [(0,'training'),(1,'holdout')]:
            src=d/f'{key}.bin'; src.write_bytes(fixture(seed))
            candidates=list(s.RECIPES) if seed==0 else [out['frozen_method']]
            rows=out[key]
            for rid in candidates:
                arc=d/f'{key}-{rid}.tt'
                result=w.trial(engine,src,rid,256,arc,d,w.sha(src))
                result['kind']='specialist'
                rows.append(result)
            if seed==0: out['frozen_method']=min(rows,key=lambda r:r['archive_bytes'])['method']
            for rid in (100,101,102):
                r=direct(src,rid);r['name']=f"Matched direct Zstd{s.RECIPES[rid][1]} (MJA1+TSD1)";r['kind']='control';rows.append(r)
    print(json.dumps(out,indent=2))
if __name__=='__main__': main()
