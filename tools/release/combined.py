"""Build the SM-M307F recovery update from verified release inputs."""
from pathlib import Path
import hashlib, sys, zipfile, re
from package_twrp import digest, verify_zip_system
base = Path(__file__).parent
raw = '3bf218c92056442898ece5c19fb19c7df1b3688c10ceac12c1ffd4077637bb9c'
def check(ok, message):
    if not ok:
        raise ValueError(message)

def camera_files(apk):
    check(digest(apk)=='b127a9b4c606a7b849aa772247bff0d504f7da1bff14a4b221314a3489513b08', 'wrong camera')
    files={'camera/SamsungCamera.apk':apk.read_bytes()}
    with zipfile.ZipFile(apk) as z:
        for name in z.namelist():
            if re.fullmatch(r'lib/arm64-v8a/[A-Za-z0-9_.+-]+\.so',name):
                files['camera/lib/arm64/'+Path(name).name]=z.read(name)
    check(len(files)==25, 'camera libraries')
    return files

def payload(apk, audio, decoder):
    files=camera_files(apk)
    check(digest(audio)=='a351c1addd5e68687879fd476320521c485d726b99af39b454e96207bed94ac8','wrong Bluetooth release')
    with zipfile.ZipFile(audio) as z:
        for line in (base.parent/'btaudio/v30/vendor.sha256').read_text().splitlines():
            h,n=line.split()
            path='vendor/'+n[2:]
            files[path]=z.read(path)
            check(hashlib.sha256(files[path]).hexdigest()==h,path)
    check(digest(decoder)=='fd3b6f1a6ff274d64aff46fcb2513fb7d4b627bf5f6db8747d80b9e35a8f4ab4','wrong decoder')
    files['xzdec']=decoder.read_bytes()
    return files

def write_package(files, system, out):
    manifest=''.join(hashlib.sha256(data).hexdigest()+'  '+name+'\n' for name,data in sorted(files.items())).encode()
    script=(base/'combined.sh').read_text().replace('@SUM@',hashlib.sha256(manifest).hexdigest())
    with zipfile.ZipFile(out,'x',allowZip64=False) as z:
        entry=zipfile.ZipInfo('META-INF/com/google/android/update-binary')
        entry.external_attr=0o100755<<16
        z.writestr(entry,script)
        z.writestr(zipfile.ZipInfo('META-INF/com/google/android/updater-script'),'# Handled by update-binary\n')
        z.writestr(zipfile.ZipInfo('files.sha256'),manifest)
        for name,data in sorted(files.items()):
            z.writestr(zipfile.ZipInfo(name),data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
        z.writestr(zipfile.ZipInfo('system.sha256'),raw+'\n')
        with system.open('rb') as src,z.open(zipfile.ZipInfo('system.img.xz'),'w') as dst:
            import shutil
            shutil.copyfileobj(src,dst,1024*1024)
    check(out.stat().st_size<2_000_000_000,'asset too large')

if __name__=='__main__':
    apk,audio,decoder,system,out=map(Path,sys.argv[1:])
    files=payload(apk,audio,decoder)
    check(digest(system)=='4829417dcaae975a3451253d9b34bbf103884050f5ec89bf4471a53f501425b8','wrong image')
    write_package(files,system,out)
    print('Built',out.stat().st_size,digest(out),flush=True)
    with zipfile.ZipFile(out) as z:
        for n,data in files.items():
            check(z.read(n)==data,n)
        verify_zip_system(z,raw)
    print('Verified',raw)
