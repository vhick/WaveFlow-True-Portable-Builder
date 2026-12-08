import importlib.util, tempfile, unittest, json, struct, zipfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('auto', ROOT/'builder/waveflow_auto.py')
a=importlib.util.module_from_spec(spec); spec.loader.exec_module(a)
class TestAuto(unittest.TestCase):
    def test_latest(self): self.assertEqual(a.normalize('latest'),'latest')
    def test_normalize(self): self.assertEqual(a.normalize('2.4.0'),'v2.4.0')
    def test_reject_beta(self):
        with self.assertRaises(ValueError): a.normalize('v2.4.0-beta.1')
    def test_reject_overflow(self):
        with self.assertRaises(ValueError): a.normalize('v65536.1.0')
    def test_selection(self): self.assertEqual(a.select(dict(tag_name='v2.4.0',draft=False,prerelease=False),'latest'),'v2.4.0')
    def test_prerelease(self):
        with self.assertRaises(ValueError): a.select(dict(tag_name='v2.4.0',draft=False,prerelease=True),'latest')
    def test_mismatch(self):
        with self.assertRaises(ValueError): a.select(dict(tag_name='v2.4.0',draft=False,prerelease=False),'v2.3.0')
    def test_both(self):
        tag,title,names=a.identity('v2.4.0','both','r2'); self.assertEqual(tag,'portable-v2.4.0-waveflow-x64-both-r2'); self.assertEqual(len(names),3)
    def test_custom(self): self.assertEqual(len(a.identity('v2.4.0','custom-nsis','r1')[2]),2)
    def test_official(self): self.assertTrue(a.identity('v2.4.0','official','r1')[2][1].endswith('official-r1.paf.exe'))
    def test_revision(self):
        with self.assertRaises(ValueError): a.identity('v2.4.0','both','r0')
    def release(self):
        _,title,names=a.identity('v2.4.0','both','r1'); return dict(draft=False,prerelease=False,name=title,body='<!-- portable-release-publisher:managed:v2 -->',assets=[dict(name=n,size=1) for n in names+['SHA256SUMS.txt']]),title,names
    def test_duplicate(self): a.existing_complete(*self.release())
    def test_partial(self):
        r,t,n=self.release(); r['assets'].pop()
        with self.assertRaises(ValueError): a.existing_complete(r,t,n)
    def test_wrong_title(self):
        r,t,n=self.release(); r['name']='v1.8.4'
        with self.assertRaises(ValueError): a.existing_complete(r,t,n)
    def test_tag_crosscheck(self):
        h='a'*40
        with patch.object(a,'git',return_value=h+'\trefs/tags/v2.4.0'),patch.object(a,'api',return_value={'object':{'type':'commit','sha':h}}): self.assertEqual(a.resolve_commit('v2.4.0'),h)
    def test_tag_mismatch(self):
        with patch.object(a,'git',return_value='a'*40+'\trefs/tags/v2.4.0'),patch.object(a,'api',return_value={'object':{'type':'commit','sha':'b'*40}}):
            with self.assertRaises(ValueError): a.resolve_commit('v2.4.0')
    def test_adapt_patch_fixture(self):
        fixture='''config.get('version') != '1.8.4' or package.get('version') != '1.8.4'\nappDirectoriesOverride WAVEFLOW_PORTABLE_DATA WAVEFLOW_PORTABLE_ROOT manager.enable() plugin_hits != 1 default = ["sync_v2"]'''
        out=a.adapt_patch(fixture,'2.4.0'); self.assertNotIn('1.8.4',out); self.assertIn('WAVEFLOW_PORTABLE_DATA',out)
    def test_adapt_missing_guard(self):
        with self.assertRaises(ValueError): a.adapt_patch('unknown','2.4.0')
    def test_package_fixture(self):
        text='WaveFlowPortable-v1.8.4-win64.zip\nPackageVersion=1.8.4.0\nDisplayVersion=1.8.4\nAppID=WaveFlowPortable\nApp/WaveFlow.exe\nOther/Source/GPL-3.0-LICENSE.txt'
        self.assertIn('PackageVersion=2.4.0.0',a.adapt_package(text,'2.4.0'))
    def test_toolchain(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); (p/'rust-toolchain.toml').write_text('[toolchain]\nchannel="1.100.0"'); (p/'package.json').write_text(json.dumps({'packageManager':'bun@1.4.4'})); (p/'bun.lock').touch(); (p/'src-tauri').mkdir(); (p/'src-tauri/Cargo.lock').touch(); self.assertEqual(a.read_toolchains(p),('1.100.0','1.4.4'))
    def test_pe(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'a.exe'; b=bytearray(128); b[:2]=b'MZ'; struct.pack_into('<I',b,60,64); b[64:68]=b'PE\0\0'; struct.pack_into('<H',b,68,0x8664); p.write_bytes(b); a.pe_x64(p); struct.pack_into('<H',b,68,0x14c); p.write_bytes(b)
            with self.assertRaises(ValueError): a.pe_x64(p)
    def test_zip_matches(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); root=p/'WaveFlowPortable'; root.mkdir(); (root/'test.txt').write_text('ok'); archive=p/'test.zip'
            with zipfile.ZipFile(archive,'w') as z: z.write(root/'test.txt','WaveFlowPortable/test.txt')
            a.verify_zip(archive,root); (root/'test.txt').write_text('bad')
            with self.assertRaises(ValueError): a.verify_zip(archive,root)
    @unittest.skipUnless((ROOT/'scripts/patch_portable.py').is_file(),'Original repository not available in standalone update kit')
    def test_real_original_anchors(self):
        a.adapt_patch((ROOT/'scripts/patch_portable.py').read_text(encoding='utf-8-sig'),'2.4.0'); a.adapt_package((ROOT/'scripts/package.ps1').read_text(encoding='utf-8-sig'),'2.4.0')
if __name__=='__main__': unittest.main()
