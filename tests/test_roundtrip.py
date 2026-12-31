import hashlib,pathlib,random,subprocess,sys,tempfile,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1];CLI=[sys.executable,str(ROOT/'codec_factory.py')]
def run(*args,ok=True):
    p=subprocess.run([*CLI,*map(str,args)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if ok and p.returncode:raise AssertionError(p.stderr.decode(errors='replace'))
    if not ok and not p.returncode:raise AssertionError('unexpected success')
    return p
class LosslessCodecFactoryTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.p=pathlib.Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def fixture(self,raw,advanced=False):
        src=self.p/'input';arc=self.p/'archive';out=self.p/'restored';rep=self.p/'report.json'
        src.write_bytes(raw);prefix=['--advanced'] if advanced else []
        run(*prefix,'encode',src,arc,'--report',rep,'--jobs','1','--no-grid','--block-mib','1')
        run(*prefix,'decode',arc,out);self.assertEqual(out.read_bytes(),raw)
        return src,arc,out,rep
    def test_empty(self):self.fixture(b'')
    def test_text(self):self.fixture(b'Lossless Codec Factory local lossless archive\n'*160)
    def test_binary(self):self.fixture(bytes(range(256))*12)
    def test_incompressible(self):self.fixture(random.Random(7293).randbytes(4096))
    def test_corruption_and_no_overwrite(self):
        src,arc,out,rep=self.fixture(b'abc123'*1000)
        run('decode',arc,out,ok=False);self.assertEqual(out.read_bytes(),src.read_bytes())
        q=self.p/'bad';q.write_bytes(arc.read_bytes()[:-1]);target=self.p/'bad-restored'
        run('decode',q,target,ok=False);self.assertFalse(target.exists())
        z=bytearray(arc.read_bytes());z[16]^=1;q.write_bytes(z)
        run('decode',q,target,ok=False);self.assertFalse(target.exists())
    @unittest.skipUnless((ROOT/'engine/st-s-ppmd-high-candidate/ppmd-high').is_file(),'advanced native build not supplied')
    def test_advanced(self):
        try:import zstandard
        except ImportError:self.skipTest('optional zstandard not installed')
        self.fixture(b'202612302026123120270101'*64,advanced=True)
if __name__=='__main__':unittest.main()
