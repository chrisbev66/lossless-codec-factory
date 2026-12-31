import json,pathlib,subprocess,sys,tempfile,unittest,zipfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import codec_export as ex
import workbench_worker as w
class ExportTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.d=pathlib.Path(self.t.name)
    def tearDown(self):self.t.cleanup()
    def test_native_fixed_and_mixed_package(self):
        self.d.joinpath('hold.bin').write_bytes((b'Lossless Codec Factory holdout repeat 123456789\n'*8000)+bytes(range(256))*2)
        engine=w.load_engine(False)
        source=self.d/'hold.bin'
        expected=w.trial(engine,source,-1,64,self.d/'expected.tt',self.d,w.sha(source),[1,5])
        p=ex.make_profile(expected,ex.native_host(),2,'portable')
        z=self.d/'mixed.zip'
        receipt=ex.package(z,p,source,expected['archive_sha256'])
        self.assertTrue(receipt['validation']['smoke']['exact'])
        self.assertTrue(receipt['validation']['independent_holdout']['exact'])
        self.assertTrue(receipt['validation']['independent_holdout']['matches_measured_archive'])
        self.assertNotIn('source_sha256',receipt['validation']['independent_holdout'])
        extracted=self.d/'unpacked';extracted.mkdir()
        with zipfile.ZipFile(z) as f:
            self.assertNotIn('hold.bin',f.namelist());self.assertNotIn('expected.tt',f.namelist())
            self.assertNotIn('workbench.py',f.namelist())
            self.assertIn('LICENSE',f.namelist())
            self.assertIn('THIRD-PARTY-NOTICES.md',f.namelist())
            self.assertIn(b'MIT License',f.read('LICENSE'))
            self.assertNotIn('engine/bin/ppmd-source.json',f.namelist())
            self.assertFalse(any(n.startswith('engine/ultra-p8-64/bin/') or n.endswith('/ppmd-high') or '/count_lanes.' in n or '/bfloat_lanes.' in n or n.endswith('/json_lanes') for n in f.namelist()))
            f.extractall(extracted)
        data=json.loads((extracted/'profile.json').read_text())
        self.assertEqual(data['methods'],[1,5]);self.assertEqual(data['workers'],2)
        fresh=self.d/'archive.tt';back=self.d/'restore.bin'
        subprocess.run([sys.executable,str(extracted/'codec.py'),'encode',str(source),str(fresh)],check=True,capture_output=True)
        subprocess.run([sys.executable,str(extracted/'codec.py'),'decode',str(fresh),str(back)],check=True,capture_output=True)
        self.assertEqual(back.read_bytes(),source.read_bytes())
        self.assertEqual(ex.digest(fresh),expected['archive_sha256'])
    def test_source_only_target(self):
        target='macos-arm64' if ex.native_host()!='macos-arm64' else 'linux-x86_64'
        p=ex.make_profile({'method':5,'block_kib':64},target,1,'portable')
        z=self.d/'source.zip';r=ex.package(z,p)
        self.assertFalse(r['profile']['native_payload'])
        with zipfile.ZipFile(z) as f:
            self.assertFalse(set(ex.BINARIES)&set(f.namelist()))
            self.assertIn('engine/native/coreencode.cpp',f.namelist())
        self.assertIn('source-only',r['validation']['target_status'])
        with self.assertRaises(ValueError):ex.make_profile({'method':5,'block_kib':64},target,1,'host-native')
    @unittest.skipUnless(ex.native_host().startswith('linux-'),'host-native build requires Linux')
    def test_host_native_compilation(self):
        p=ex.make_profile({'method':5,'block_kib':64},ex.native_host(),1,'host-native')
        r=ex.package(self.d/'tuned.zip',p)
        self.assertTrue(r['validation']['smoke']['exact'])
        self.assertEqual(r['profile']['tuning'],'host-native')
        self.assertIn('5',r['validation']['extracted_smoke']['used_blocks'])
        extracted=self.d/'tuned';extracted.mkdir()
        with zipfile.ZipFile(self.d/'tuned.zip') as f:f.extractall(extracted)
        raw=self.d/'host-source.bin';raw.write_bytes(b'0123456789 predictable bytes\n'*10000)
        arc=self.d/'host.tt';out=self.d/'host-restored.bin'
        subprocess.run([sys.executable,str(extracted/'codec.py'),'encode',str(raw),str(arc)],check=True,capture_output=True)
        # Separately compiled baseline Workbench reader, not bundled helper.
        subprocess.run([sys.executable,str(ROOT/'codec_factory.py'),'decode',str(arc),str(out)],check=True)
        self.assertEqual(raw.read_bytes(),out.read_bytes())
    @unittest.skipUnless(ex.native_host().startswith('linux-') and (ROOT/'engine/bin/ppmd-source.json').is_file(),'pinned advanced source path not configured')
    def test_advanced_host_native_without_private_checkout(self):
        p=ex.make_profile({'method':36,'block_kib':64},ex.native_host(),1,'host-native')
        r=ex.package(self.d/'advanced.zip',p)
        self.assertTrue(r['validation']['smoke']['exact'])
        self.assertIn('36',r['validation']['extracted_smoke']['used_blocks'])
        with zipfile.ZipFile(self.d/'advanced.zip') as z:
            self.assertIn('engine/st-s-ppmd-high-candidate/ppmd-high',z.namelist())
            self.assertNotIn('engine/bin/ppmd-source.json',z.namelist())
            self.assertFalse(any('/count_lanes.' in n or '/bfloat_lanes.' in n or n.endswith('/json_lanes') for n in z.namelist()))
if __name__=='__main__':unittest.main()
