"""WaveFlow source-build integration. Reuses guarded original portability patches."""
import configparser, hashlib, json, os, re, shutil, struct, subprocess, sys, tomllib, urllib.request, urllib.error, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = 'InstaZDLL/WaveFlow'
SOURCE = ROOT / '_waveflow_upstream'
WORK = ROOT / '_waveflow_work'
DIST = ROOT / '_waveflow_dist'
STAGE = WORK / 'dist/WaveFlowPortable'
ENGINES = ('custom-nsis', 'official', 'both')

def require(ok, msg):
    if not ok: raise ValueError(msg)

def api(path, missing=False):
    headers = {'Accept':'application/vnd.github+json','User-Agent':'waveflow-auto','X-GitHub-Api-Version':'2022-11-28'}
    if os.getenv('GH_TOKEN'): headers['Authorization'] = 'Bearer ' + os.environ['GH_TOKEN']
    try:
        with urllib.request.urlopen(urllib.request.Request('https://api.github.com/'+path, headers=headers), timeout=60) as res:
            return json.load(res)
    except urllib.error.HTTPError as e:
        if missing and e.code == 404: return None
        raise

def normalize(s):
    s = s.strip()
    if s in ('','latest'): return 'latest'
    require(re.fullmatch(r'v?(0|[1-9]\d{0,4})\.(0|[1-9]\d{0,4})\.(0|[1-9]\d{0,4})',s), 'Use a stable vX.Y.Z or latest.')
    tag = 'v'+s.removeprefix('v')
    require(all(int(x)<=65535 for x in tag[1:].split('.')), 'Version exceeds Windows version limits.')
    return tag

def select(release, request):
    tag = release['tag_name']
    require(tag != 'latest' and normalize(tag)==tag and not release['draft'] and not release['prerelease'], 'Not a stable official release.')
    require(request in ('latest',tag), 'Release selection mismatch.')
    return tag

def identity(tag, engine, revision):
    require(tag != 'latest' and normalize(tag)==tag, 'Invalid tag.')
    require(engine in ENGINES and re.fullmatch(r'r[1-9]\d{0,5}',revision), 'Invalid engine/revision.')
    v=tag[1:]
    names=[f'WaveFlowPortable-v{v}-win64.zip']+[f'WaveFlowPortable_{v}.0_{e}-{revision}.paf.exe' for e in (ENGINES[:2] if engine=='both' else (engine,))]
    return f'portable-{tag}-waveflow-x64-{engine}-{revision}', f'WaveFlow Portable {tag} (x64, {engine}, {revision})', names

def existing_complete(release,title,names):
    require(not release['draft'] and not release['prerelease'] and release['name']==title, 'Conflicting release status/title; use a new revision.')
    require('<!-- portable-release-publisher:managed:v2 -->' in (release.get('body') or ''), 'Unmanaged release; inspect manually.')
    assets=release['assets']; expected=set(names+['SHA256SUMS.txt'])
    require(len(assets)==len(expected) and {a['name'] for a in assets}==expected and all(a['size']>0 for a in assets), 'Incomplete or conflicting existing release; use a new revision.')

def git(*args, cwd=None):
    return subprocess.check_output(['git',*args],cwd=cwd,text=True,encoding='utf-8').strip()

def resolve_commit(tag):
    ref=f'refs/tags/{tag}'
    refs={r.split('\t')[1]:r.split('\t')[0] for r in git('ls-remote',f'https://github.com/{UPSTREAM}.git',ref,ref+'^{}').splitlines() if '\t' in r}
    commit=refs.get(ref+'^{}',refs.get(ref,''))
    require(re.fullmatch(r'[0-9a-f]{40}',commit), 'Cannot resolve official tag commit.')
    # Cross-check GitHub API resolution, including annotated tags.
    obj=api(f'repos/{UPSTREAM}/git/ref/tags/{tag}')['object']
    for _ in range(8):
        if obj['type']=='commit': break
        require(obj['type']=='tag' and re.fullmatch(r'[0-9a-f]{40}',obj['sha']), 'Unexpected tag object.')
        obj=api(f'repos/{UPSTREAM}/git/tags/{obj["sha"]}')['object']
    require(obj['type']=='commit' and obj['sha']==commit, 'Official API and Git tag disagree.')
    return commit

def output(values):
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as f:
        for k,v in values.items(): print(f'{k}={v}',file=f)
    print(json.dumps(values,indent=2))

def discover():
    request=normalize(os.getenv('REQUEST_VERSION','latest')); engine=os.getenv('REQUEST_ENGINE','custom-nsis'); rev=os.getenv('REQUEST_REVISION','r1')
    publish=os.getenv('REQUEST_PUBLISH')=='true'; scheduled=os.environ['GITHUB_EVENT_NAME']=='schedule'
    require(not publish or os.getenv('SOURCE_ACCESS_CONFIRMED')=='true','Publishing requires confirmation of GPL Corresponding Source access.')
    tag=select(api(f'repos/{UPSTREAM}/releases/'+('latest' if request=='latest' else 'tags/'+request)),request)
    commit=resolve_commit(tag); release_tag,title,names=identity(tag,engine,rev)
    repo=os.environ['GITHUB_REPOSITORY']; build=not scheduled or publish
    if publish:
        current=api(f'repos/{repo}/releases/tags/{release_tag}',True)
        if current is not None:
            existing_complete(current,title,names); build=False; print('SKIP: matching release exists.')
        else: require(api(f'repos/{repo}/git/ref/tags/{release_tag}',True) is None,'Existing tag without release; use a new revision.')
    if scheduled and not publish: print('CHECK ONLY: scheduled publishing disabled.')
    output(dict(tag=tag,commit=commit,release_tag=release_tag,title=title,engine=engine,revision=rev,build=str(build).lower(),publish=str(publish).lower()))

def selected():
    tag,commit,engine,rev=(os.environ['WAVEFLOW_'+k] for k in ('TAG','COMMIT','ENGINE','REVISION'))
    identity(tag,engine,rev); require(re.fullmatch(r'[0-9a-f]{40}',commit),'Invalid source commit.')
    return tag,commit,engine,rev

def adapt_patch(text, version):
    # Preserve the existing fail-closed patch algorithm. Only replace its reviewed version guard and messages.
    require(text.count("config.get('version') != '1.8.4'")==1 and text.count("package.get('version') != '1.8.4'")==1,'Original version guard changed.')
    for marker in ['appDirectoriesOverride','WAVEFLOW_PORTABLE_DATA','WAVEFLOW_PORTABLE_ROOT','manager.enable()','plugin_hits != 1','default = ["sync_v2"]']:
        require(marker in text,'Original portability guard missing: '+marker)
    return text.replace('1.8.4',version)

def adapt_package(text, version):
    for marker in ['WaveFlowPortable-v1.8.4-win64.zip','PackageVersion=1.8.4.0','DisplayVersion=1.8.4','AppID=WaveFlowPortable','App/WaveFlow.exe','Other/Source/GPL-3.0-LICENSE.txt']:
        require(text.count(marker)>=1,'Original package anchor missing: '+marker)
    return text.replace('1.8.4',version)

def read_toolchains(src):
    rust=tomllib.loads((src/'rust-toolchain.toml').read_text(encoding='utf-8'))['toolchain']['channel']
    bun=json.loads((src/'package.json').read_text(encoding='utf-8'))['packageManager']
    require(re.fullmatch(r'\d+\.\d+\.\d+',rust) and re.fullmatch(r'bun@\d+\.\d+\.\d+',bun),'Unpinned upstream toolchain; inspect release.')
    require((src/'bun.lock').is_file() or (src/'bun.lockb').is_file(),'No upstream Bun lockfile.')
    require((src/'src-tauri/Cargo.lock').is_file(),'No upstream Cargo lockfile.')
    return rust,bun[4:]

def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def prepare():
    tag,commit,engine,rev=selected(); v=tag[1:]
    require(not SOURCE.exists() and not WORK.exists() and not DIST.exists(),'Build workspace already exists; use a clean checkout.')
    subprocess.run(['git','clone','-c','core.autocrlf=false','--depth','1','--branch',tag,f'https://github.com/{UPSTREAM}.git',str(SOURCE)],check=True)
    require(git('rev-parse','HEAD',cwd=SOURCE)==commit and git('rev-parse',tag+'^{commit}',cwd=SOURCE)==commit,'Upstream tag moved or checkout mismatch.')
    require(not (SOURCE/'.gitmodules').exists(),'Submodule layout requires review.')
    rust,bun=read_toolchains(SOURCE)
    WORK.mkdir(); DIST.mkdir()
    shutil.copytree(ROOT/'launcher',WORK/'launcher')
    # Original sources remain untouched in the builder repository.
    (WORK/'patch_portable.py').write_text(adapt_patch((ROOT/'scripts/patch_portable.py').read_text(encoding='utf-8-sig'),v),encoding='utf-8')
    (WORK/'package.ps1').write_text(adapt_package((ROOT/'scripts/package.ps1').read_text(encoding='utf-8-sig'),v),encoding='utf-8')
    subprocess.run([sys.executable,str(WORK/'patch_portable.py'),'--source',str(SOURCE)],check=True)
    git('diff','--check',cwd=SOURCE)
    config=json.loads((SOURCE/'src-tauri/crates/app/tauri.conf.json').read_text(encoding='utf-8'))
    require(config['version']==v and config['app']['appDirectoriesOverride']=='../Data/Tauri' and not config['bundle']['active'],'Portable Tauri configuration mismatch.')
    lock=tomllib.loads((SOURCE/'src-tauri/Cargo.lock').read_text(encoding='utf-8'))
    tauri={p['version'] for p in lock['package'] if p['name']=='tauri'}
    require(len(tauri)==1 and next(iter(tauri)).startswith('2.'),'Unexpected Tauri lockfile graph.')
    info=dict(tag=tag,commit=commit, rust=rust,bun=bun,tauri=next(iter(tauri)),cargo_lock_sha256=sha(SOURCE/'src-tauri/Cargo.lock'), bun_lock_sha256=sha(SOURCE/('bun.lock' if (SOURCE/'bun.lock').is_file() else 'bun.lockb')))
    (WORK/'UPSTREAM.json').write_text(json.dumps(info,indent=2)+'\n',encoding='utf-8')
    # Binary diff preserves exact original line endings and patch contents.
    with (WORK/'PORTABILITY.patch').open('wb') as f: subprocess.run(['git','diff','--binary','HEAD'],cwd=SOURCE,stdout=f,check=True)
    require((WORK/'PORTABILITY.patch').stat().st_size>0,'Empty portability patch.')
    output(dict(rust=rust,bun=bun))

def pe_x64(p):
    with p.open('rb') as f:
        require(f.read(2)==b'MZ','Invalid PE: '+str(p)); f.seek(60); offset=struct.unpack('<I',f.read(4))[0]
        require(64<=offset<p.stat().st_size-6,'Invalid PE offset.'); f.seek(offset)
        require(f.read(4)==b'PE\0\0' and struct.unpack('<H',f.read(2))[0]==0x8664,'Not an x64 executable: '+str(p))

def package():
    tag,commit,engine,rev=selected(); v=tag[1:]
    info=json.loads((WORK/'UPSTREAM.json').read_text(encoding='utf-8'))
    require(info['commit']==commit and info['tag']==tag,'Source identity mismatch.')
    require(sha(SOURCE/'src-tauri/Cargo.lock')==info['cargo_lock_sha256'],'Cargo lockfile changed during build; review dependency resolution.')
    require(sha(SOURCE/('bun.lock' if (SOURCE/'bun.lock').is_file() else 'bun.lockb'))==info['bun_lock_sha256'],'Bun lockfile changed during build.')
    subprocess.run(['pwsh','-NoProfile','-File',str(WORK/'package.ps1'),'-Source',str(SOURCE),'-BuilderRoot',str(WORK)],check=True)
    # Add help and corresponding-source materials before creating the final ZIP.
    shutil.copy2(ROOT/'builder/waveflow-help.html',STAGE/'help.html'); shutil.copy2(STAGE/'help.html',STAGE/'Other/help.html')
    src=STAGE/'Other/Source'; shutil.copy2(WORK/'UPSTREAM.json',src/'UPSTREAM.json'); shutil.copy2(WORK/'PORTABILITY.patch',src/'PORTABILITY.patch')
    for f in ('patch_portable.py','package.ps1'): shutil.copy2(WORK/f,src/f)
    # Explicit manifest: never copy the whole checkout, caches or private Data.
    for rel in ('launcher/WaveFlowPortable.cpp','launcher/icon.rc','builder/waveflow_auto.py','builder/waveflow-help.html','.github/workflows/build-waveflow-autolatest.yml','README-AUTO-LATEST.md'):
        shutil.copy2(ROOT/rel,src/Path(rel).name)
    shutil.copy2(SOURCE/'src-tauri/Cargo.lock',src/'Cargo.lock')
    for name in ('bun.lock','bun.lockb','rust-toolchain.toml','package.json'):
        if (SOURCE/name).is_file(): shutil.copy2(SOURCE/name,src/name)
    (src/'SOURCE-ACCESS.txt').write_text(f'Exact upstream source: https://github.com/{UPSTREAM}/tree/{commit}\nTag: {tag}\nApply PORTABILITY.patch to that commit. Build using the included scripts and lockfiles.\nGPL-3.0-only: distributors must provide equivalent access to complete Corresponding Source and all required build materials, including dependencies as applicable. These materials are not a complete vendored source tree.\n',encoding='utf-8')
    # Ensure official toolchain has conventional icon names; original upstream supplies these PNGs.
    for n in (32,128):
        icon=SOURCE/f'src-tauri/crates/app/icons/{n}x{n}.png'
        if icon.is_file(): shutil.copy2(icon,STAGE/f'App/AppInfo/appicon_{n}.png')
    verify_root(STAGE,tag)
    dest=DIST/identity(tag,engine,rev)[2][0]
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(STAGE.rglob('*')):
            require(not p.is_symlink(),'Unexpected staged symlink.')
            z.write(p, p.relative_to(STAGE.parent).as_posix())
    verify_zip(dest,STAGE)
    print('Final package:',dest,sha(dest))

def verify_zip(path,root):
    expected={root.name+'/'+p.relative_to(root).as_posix():p for p in root.rglob('*') if p.is_file()}
    with zipfile.ZipFile(path) as z:
        entries=[i for i in z.infolist() if not i.is_dir()]
        require(len(entries)==len(expected) and {i.filename for i in entries}==set(expected),'ZIP file list differs from staged app.')
        for i in entries:
            with z.open(i) as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
            require(digest==sha(expected[i.filename]),'ZIP payload mismatch: '+i.filename)

def verify_root(root,tag):
    v=tag[1:]; ini=configparser.ConfigParser(interpolation=None); ini.read(root/'App/AppInfo/appinfo.ini',encoding='utf-8-sig')
    require(ini['Details']['AppID']=='WaveFlowPortable' and ini['Control']['Start']=='WaveFlowPortable.exe','Application identity mismatch.')
    require(ini['Version']['PackageVersion']==v+'.0' and ini['Version']['DisplayVersion']==v,'Package version mismatch.')
    for rel in ('WaveFlowPortable.exe','App/WaveFlow.exe','App/AppInfo/appicon.ico','help.html','Other/help.html','Other/Source/GPL-3.0-LICENSE.txt','Other/Source/PORTABILITY.patch','App/plugins/web-radio/plugin.wasm','App/plugins/web-radio/manifest.toml'):
        p=root/rel; require(p.is_file() and p.stat().st_size>0,'Missing '+rel)
    for rel in ('WaveFlowPortable.exe','App/WaveFlow.exe'): pe_x64(root/rel)
    require((root/'Data').is_dir(),'Missing Data folder.')
    require({p.relative_to(root/'Data').as_posix() for p in (root/'Data').rglob('*') if p.is_file()}=={'KEEP.txt','TraceGuard/KEEP.txt'},'Unexpected Data files; refusing to publish.')

def verify():
    tag,commit,engine,rev=selected(); names=identity(tag,engine,rev)[2]
    require(os.environ['PACKAGE_APP_ID']=='WaveFlowPortable' and os.environ['PACKAGE_APP_VERSION']==tag[1:]+'.0','Installer identity mismatch.')
    require({p.name for p in DIST.glob('*.zip')}|{p.name for p in DIST.glob('*.paf.exe')}==set(names),'Unexpected release file set.')
    for e in ENGINES[:2]:
        key='CUSTOM' if e=='custom-nsis' else 'OFFICIAL'; file=os.getenv(key+'_FILE',''); digest=os.getenv(key+'_SHA','')
        if engine in (e,'both'):
            p=Path(file); require(p.resolve().parent==DIST.resolve() and p.name==f'WaveFlowPortable_{tag[1:]}.0_{e}-{rev}.paf.exe' and re.fullmatch(r'[a-fA-F0-9]{64}',digest) and sha(p)==digest.lower(),'Installer output checksum/path mismatch.')
        else: require(not file,'Unrequested installer.')
    verify_root(STAGE,tag)
    verify_zip(DIST/names[0],STAGE)
    print('Package identities and hashes verified.')

def prepublish():
    tag,commit,engine,rev=selected(); release_tag=identity(tag,engine,rev)[0]; repo=os.environ['GITHUB_REPOSITORY']
    require(api(f'repos/{repo}/releases/tags/{release_tag}',True) is None and api(f'repos/{repo}/git/ref/tags/{release_tag}',True) is None,'Release/tag appeared during build; refusing overwrite.')

if __name__=='__main__':
    commands={'discover':discover,'prepare':prepare,'package':package,'verify':verify,'prepublish':prepublish}
    commands[sys.argv[1]]()
