import tempfile
import unittest
import pathlib
import sys
import json
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import specialist_ingredients as s
import workbench_worker as w

@unittest.skipUnless(s.available(), 'optional JSON helper not built')
class SpecialistTests(unittest.TestCase):
    def test_exact_archives_and_probe_fallback(self):
        engine=s.install(w.load_engine(False))
        self.assertTrue(set(s.RECIPES)<=set(engine.R))
        self.assertFalse(s.probe(b'\x00'*1000))
        # Generated independent synthetic documents; exact lexical variation preserved.
        with tempfile.TemporaryDirectory() as name:
            d=pathlib.Path(name)
            for fixture in range(2):
                raw=b'\r\n'.join((f'{{"category":"test-{j%13}","id":{fixture*100000+j},"amount":{j%500}.00,"notation":"a\\\\b","active":true}}'.encode()
                                 for j in range(13000))) + b'\r\n'
                src=d/f'source-{fixture}';src.write_bytes(raw)
                self.assertTrue(s.probe(raw))
                for rid in s.RECIPES:
                    arc=d/f'{fixture}-{rid}.tt'
                    result=w.trial(engine,src,rid,256,arc,d,w.sha(src))
                    self.assertTrue(result['exact'])
                    print(json.dumps({**result,'fixture':fixture}))
                fallback=d/f'fallback-{fixture}'
                fallback.write_bytes(bytes(range(256))*100)
                row=w.trial(engine,fallback,100,64,d/f'fallback-{fixture}.tt',d,w.sha(fallback))
                self.assertEqual(row['used_blocks'],{0:1})
    def test_marker_and_lexical_restore(self):
        e=s.install(w.load_engine(False))
        raw=(b'{ "x": "a\\\"b", "n": 1.20e+05, "x": "z" }\r\n' * 5000)+b'\x01'
        self.assertTrue(s.probe(raw))
        with tempfile.TemporaryDirectory() as td:
            d=pathlib.Path(td)
            src=d/'source';src.write_bytes(raw)
            row=w.trial(e,src,105,64,d/'out.tt',d,w.sha(src))
            self.assertTrue(row['exact'])

    def test_normal_discovery_cli(self):
        import subprocess
        import types
        e=s.install(w.load_engine(False))
        args=types.SimpleNamespace(no_grid=True,no_catalogue=True,exhaustive=True,jobs=1,shortlist=3,finalists=2,sample_kib=512)
        data=b'{"key":"value","amount":12.30,"id":1234}\n'*200
        payload,trace=e.discover(data,args)
        self.assertEqual(len(trace['specialist_trials']),6)
        self.assertFalse(set(x['id'] for x in trace['prior']['final']) & set(s.RECIPES))
        self.assertTrue(set(s.RECIPES)<=set(e.R))
        with tempfile.TemporaryDirectory() as td:
            d=pathlib.Path(td); src=d/'source';src.write_bytes(data)
            cli=[sys.executable,str(ROOT/'specialist_ingredients.py')]
            subprocess.run(cli+['encode',str(src),str(d/'file.tt'),'--report',str(d/'report.json'),'--exhaustive','--no-grid','--no-catalogue','--block-mib','1','--jobs','1'],check=True,capture_output=True)
            subprocess.run(cli+['decode',str(d/'file.tt'),str(d/'restored')],check=True,capture_output=True)
            self.assertEqual((d/'restored').read_bytes(),data)
            self.assertEqual(json.loads((d/'report.json').read_text())['blocks'][0]['mode'],'specialist-discovery')
        _,skip=e.discover(b'\x00'*1000,args)
        self.assertEqual(skip['specialist_trials'],[])
    @unittest.skipUnless((ROOT/'engine/st-s-ppmd-high-candidate/ppmd-high').is_file(),'advanced native build unavailable')
    def test_advanced_registry_survives_repeated_discovery(self):
        import subprocess
        program=r"""import specialist_ingredients as s, workbench_worker as w, types
e=s.install(w.load_engine(True))
a=types.SimpleNamespace(no_grid=True,no_catalogue=True,exhaustive=True,jobs=1,shortlist=3,finalists=2,sample_kib=512)
for raw in (b'{"a":"value","x":1.20,"n":3}\n'*200,b'\0'*1000,b'{"a":"value","x":1.30,"n":5}\n'*200):
 payload,t=e.discover(raw,a)
 assert set(s.RECIPES) <= set(e.R)
 assert len(t['specialist_trials'])==(6 if s.probe(raw) else 0)
 import tempfile,pathlib
 with tempfile.TemporaryDirectory() as d:
  assert e.Work(pathlib.Path(d)).decode(payload,t['selected'],len(raw))==raw
"""
        subprocess.run([sys.executable,'-c',program],cwd=ROOT,check=True,capture_output=True)
if __name__=='__main__':unittest.main()
