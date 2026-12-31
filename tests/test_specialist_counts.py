import pathlib,tempfile,random,sys,unittest,types
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import specialist_counts as s, workbench_worker as w

def fixture(seed):
    rng=random.Random(seed)
    vals=[0]*70+[1]*20+[2]*7+[3]*2
    return bytes(rng.choice(vals) if rng.randrange(100) else rng.randrange(4,256) for _ in range(400001+seed*113))

@unittest.skipUnless(s.available(),'native count specialist not built')
class CountsTests(unittest.TestCase):
    def test_every_recipe(self):
        e=s.install(w.load_engine(False))
        with tempfile.TemporaryDirectory() as td:
            d=pathlib.Path(td)
            for seed in (47,89):
                src=d/f'{seed}.bin';src.write_bytes(fixture(seed));assert s.probe(src.read_bytes())
                for rid in s.RECIPES:
                    row=w.trial(e,src,rid,64,d/f'{seed}-{rid}.tt',d,w.sha(src))
                    self.assertTrue(row['exact']);self.assertIn(rid,row['used_blocks'])
            negative=d/'unsupported';negative.write_bytes(bytes(range(256))*133)
            self.assertFalse(s.probe(negative.read_bytes()))
            row=w.trial(e,negative,106,64,d/'neg.tt',d,w.sha(negative))
            self.assertTrue(row['exact']);self.assertEqual(row['used_blocks'],{0:1})
    def test_exact_overflows_and_rounding_edges(self):
        e=s.install(w.load_engine(False))
        with tempfile.TemporaryDirectory() as td:
            d=pathlib.Path(td)
            for tail in range(4):
                raw=b'\0'*2048+bytes(range(256))+b'\xff'*tail
                self.assertTrue(s.probe(raw));worker=e.Work(d)
                payload=worker.encode(raw,108);self.assertEqual(worker.decode(payload,108,len(raw)),raw)
                with self.assertRaises(ValueError):worker.decode(payload[:3],108,len(raw))
    def test_registry_nested_with_json(self):
        import specialist_ingredients as j
        if not j.available():self.skipTest('JSON native helper not built')
        # Process isolation avoids loading advanced overlays over an already patched base.
        import subprocess
        program=r"""import specialist_counts as s,specialist_ingredients as j,workbench_worker as w,types,tempfile,pathlib
e=s.install(j.install(w.load_engine(True)))
a=types.SimpleNamespace(no_grid=True,no_catalogue=True,exhaustive=True,jobs=1,shortlist=3,finalists=2,sample_kib=512)
for raw in (b'{"x":1,"v":"a","y":2}\n'*200,b'\0\1\2\3'*1000,bytes(range(256))*20):
 payload,t=e.discover(raw,a)
 assert set(s.RECIPES)|set(j.RECIPES)<=set(e.R)
 assert len(t['count_trials'])==(3 if s.probe(raw) else 0)
 assert len(t['prior']['specialist_trials'])==(6 if j.probe(raw) else 0)
 with tempfile.TemporaryDirectory() as d:
  assert e.Work(pathlib.Path(d)).decode(payload,t['selected'],len(raw))==raw
"""
        subprocess.run([sys.executable,'-c',program],cwd=ROOT,check=True,capture_output=True)

if __name__=='__main__':unittest.main()
