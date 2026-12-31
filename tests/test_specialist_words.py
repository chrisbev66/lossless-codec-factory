import pathlib,tempfile,struct,random,sys,unittest,types,subprocess
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import specialist_words as s, workbench_worker as w

def fixture(seed):
    rng=random.Random(seed);out=bytearray()
    # Synthetic slowly varying values, preserve every raw float bit.
    x=10.0+seed/10
    for i in range(100003+seed):
        x+=rng.uniform(-.01,.01)
        out+=struct.pack('<f',x)
    return bytes(out)+b'\xff\x00\x1a'
@unittest.skipUnless(s.available(),'optional numpy/zstandard unavailable')
class WordTests(unittest.TestCase):
    def test_every_recipe_and_fallback(self):
        e=s.install(w.load_engine(False))
        with tempfile.TemporaryDirectory() as td:
            d=pathlib.Path(td)
            for seed in (47,89):
                src=d/f'{seed}.bin';src.write_bytes(fixture(seed));self.assertTrue(s.probe(src.read_bytes()))
                for rid in s.RECIPES:
                    row=w.trial(e,src,rid,64,d/f'{seed}-{rid}.tt',d,w.sha(src))
                    self.assertTrue(row['exact']);self.assertIn(rid,row['used_blocks'])
            src=d/'random';src.write_bytes(random.Random(124).randbytes(20000))
            self.assertFalse(s.probe(src.read_bytes()))
            row=w.trial(e,src,111,64,d/'random.tt',d,w.sha(src));self.assertEqual(row['used_blocks'],{0:1})
    def test_exact_nan_signedzero_wraparound_and_tails(self):
        # Predictor takes uint32 bit patterns, cannot canonicalize NaNs or negative zero.
        bits=[0,0x80000000,0x7fc00001,0xffa12345,0x7f800000,0xffffffff,0x00000001,0x80000001,0xffff0000]
        for tail in range(4):
            raw=(struct.pack('<9I',*bits)*32)+bytes(range(tail))
            for rid in s.RECIPES:
                payload=s.encode(raw,rid);self.assertEqual(s.decode(payload,rid,len(raw)),raw)
                with self.assertRaises(ValueError):s.decode(payload[:3],rid,len(raw))
    def test_nested_discovery(self):
        program=r"""import specialist_words as s,specialist_counts as c,specialist_ingredients as j,workbench_worker as w,types,tempfile,pathlib,struct
e=w.load_engine(True)
if j.available():j.install(e)
if c.available():c.install(e)
s.install(e)
a=types.SimpleNamespace(no_grid=True,no_catalogue=True,exhaustive=True,jobs=1,shortlist=3,finalists=2,sample_kib=512)
for raw in (struct.pack('<500f',*[i/100+10 for i in range(500)]), b'{"a":1,"b":"v","c":2}\n'*100,bytes(range(256))*4):
 payload,t=e.discover(raw,a)
 assert set(s.RECIPES)<=set(e.R)
 if j.available():assert set(j.RECIPES)<=set(e.R)
 if c.available():assert set(c.RECIPES)<=set(e.R)
 assert len(t['word_trials'])==(4 if s.probe(raw) else 0)
 with tempfile.TemporaryDirectory() as d:
  assert e.Work(pathlib.Path(d)).decode(payload,t['selected'],len(raw))==raw
"""
        if not (ROOT/'engine/st-s-ppmd-high-candidate/ppmd-high').is_file():self.skipTest('advanced unavailable')
        subprocess.run([sys.executable,'-c',program],cwd=ROOT,check=True,capture_output=True)
if __name__=='__main__':unittest.main()
