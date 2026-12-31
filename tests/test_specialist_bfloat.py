import pathlib,tempfile,random,struct,subprocess,sys,unittest,json
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import specialist_bfloat as bf
import workbench_worker as w

def generate(seed,n):
    r=random.Random(seed)
    exps=[124,125,126,127,128,129,130]
    weights=[3,8,25,42,12,8,2]
    words=[(r.randrange(2)<<15)|(r.choices(exps,weights)[0]<<7)|r.randrange(128) for _ in range(n)]
    # Include every exceptional exponent, sign, NaN payload and subnormal bit pattern.
    words[:256]=[(i<<7)|(i&127) for i in range(256)]
    return struct.pack('<'+'H'*len(words),*words)

@unittest.skipUnless(bf.available(),'optional BF16 helper not built')
class BfloatTests(unittest.TestCase):
    def test_two_independent_exact_blocks_and_fallback(self):
        engine=bf.install(w.load_engine(False))
        with tempfile.TemporaryDirectory() as td:
            d=pathlib.Path(td)
            for idx,n in ((0,65536),(1,65540)):
                raw=generate(113+idx,n);self.assertTrue(bf.probe(raw))
                if idx:raw+=b'\x01\x02\x03'
                src=d/f'source-{idx}';src.write_bytes(raw)
                arc=d/f'archive-{idx}.tt'
                row=w.trial(engine,src,110,64,arc,d,w.sha(src))
                self.assertTrue(row['exact'])
                self.assertGreater(row['used_blocks'].get(110,0),0)
                print(json.dumps(row))
            raw=random.Random(42).randbytes(65536)
            self.assertFalse(bf.probe(raw))
            src=d/'random.bin';src.write_bytes(raw)
            row=w.trial(engine,src,110,64,d/'fallback.tt',d,w.sha(src))
            self.assertEqual(row['used_blocks'],{0:1})
    def test_invalid_payload(self):
        engine=bf.install(w.load_engine(False))
        with tempfile.TemporaryDirectory() as td:
            x=engine.Work(pathlib.Path(td))
            raw=generate(1,4096);enc=x.encode(raw,110)
            self.assertEqual(x.decode(enc,110,len(raw)),raw)
            with self.assertRaises(ValueError):x.decode(enc[:-1],110,len(raw))

if __name__=='__main__':unittest.main()
