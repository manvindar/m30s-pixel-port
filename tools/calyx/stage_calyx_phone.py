#!/usr/bin/env python3
"""Stage CalyxOS's own system_ext + product pieces (from the Pixel 9a "tegu" factory image) for the M30s port.
usage: stage_calyx_phone.py IMAGES_DIR OUT_DIR --keys DIR --build-tools DIR
IMAGES_DIR holds the unpacked system_ext.img and product.img (ext4). Output layout: OUT/<partition>/{app,priv-app,etc,overlay,...}, same as m30s-pixel-port's stage dir.
Apps signed with Calyx's platform certificate (same cert as SystemUI) are re-signed with the public AOSP platform test key (the GSI's platform cert). oat/, *.prof, fsverity metadata are dropped.
Pixel-only pieces (Shannon/Euicc/Pixel*/GoogleParts/Gearhead/ril) are left out: they need Tensor hardware services. Private: Calyx prebuilts are not for redistribution until licences are checked."""
import argparse, os, re, shutil, subprocess, sys
ap = argparse.ArgumentParser(); ap.add_argument('images'); ap.add_argument('out'); ap.add_argument('--keys', required=True); ap.add_argument('--build-tools', required=True)
ap.add_argument('--e2fs', default=''); a = ap.parse_args()
SKIP = re.compile(r'^(Shannon|Euicc|Pixel|GoogleParts|Gearhead|OemRil|ril-extension|Iwlan|CarrierConfig|ImsServiceEntitlement|AndroidAutoStub|ANGLE|Talkback|ThemesStub)')
def sh(*c): return subprocess.run(c, capture_output=True, text=True)
def ls(img, d): return [l.split('/')[5] for l in sh(os.path.join(a.e2fs, 'debugfs'), '-R', f'ls -p {d}', img).stdout.splitlines() if l.count('/') >= 6 and l.split('/')[5] not in ('', '.', '..')]
def rdump(img, src, dst):
    os.makedirs(dst, exist_ok=True); sh(os.path.join(a.e2fs, 'debugfs'), '-R', f'rdump {src} {dst}', img)
    inner = os.path.join(dst, os.path.basename(src)); assert os.path.isdir(inner), f'{src} missing in {img}'
    for r, ds, fs in os.walk(inner):
        ds[:] = [d for d in ds if d != 'oat']
        for f in fs:
            p = os.path.join(r, f)
            if f.endswith(('.prof', '.fsv_meta')) or os.path.islink(p): os.remove(p)
    return inner
def cert(apk):
    o = sh(os.path.join(a.build_tools, 'apksigner'), 'verify', '--print-certs', apk).stdout
    m = re.search(r'certificate SHA-256 digest: (\w+)', o); return m.group(1) if m else None
shutil.rmtree(a.out, ignore_errors=True); tmp = os.path.join(os.path.dirname(os.path.abspath(a.out)), '.calyx-x'); shutil.rmtree(tmp, ignore_errors=True)
img = {p: os.path.join(a.images, p + '.img') for p in ('system_ext', 'product')}
for part in img:
    for sub in ('app', 'priv-app'):
        for n in ls(img[part], '/' + sub):
            if SKIP.match(n): print('skip', part, sub, n); continue
            d = rdump(img[part], f'/{sub}/{n}', tmp); t = os.path.join(a.out, part, sub, n); os.makedirs(os.path.dirname(t), exist_ok=True); shutil.copytree(d, t); shutil.rmtree(d)
    for sub in ('etc/permissions', 'etc/sysconfig', 'etc/default-permissions', 'overlay', 'media', 'fonts', 'etc/fonts_customization.xml'):
        try: d = rdump(img[part], '/' + sub, tmp)
        except AssertionError: continue
        t = os.path.join(a.out, part, sub); os.makedirs(t, exist_ok=True)
        for n in os.listdir(d):
            if not SKIP.match(n): shutil.move(os.path.join(d, n), os.path.join(t, n))
        shutil.rmtree(d)
# re-sign everything that carries Calyx's platform cert
ref = next((cert(os.path.join(r, f)) for r, _, fs in os.walk(os.path.join(a.out, 'system_ext/priv-app/SystemUI')) for f in fs if f.endswith('.apk')), None); assert ref, 'SystemUI apk/cert not found'
n_re = 0
for r, _, fs in os.walk(a.out):
    for f in fs:
        p = os.path.join(r, f)
        if f.endswith('.apk') and cert(p) == ref:
            subprocess.run([os.path.join(a.build_tools, 'zipalign'), '-p', '-f', '4', p, p + '.al'], check=True)
            subprocess.run([os.path.join(a.build_tools, 'apksigner'), 'sign', '--key', os.path.join(a.keys, 'platform.pk8'), '--cert', os.path.join(a.keys, 'platform.x509.pem'), '--out', p, p + '.al'], check=True, capture_output=True)
            os.remove(p + '.al'); os.path.exists(p + '.idsig') and os.remove(p + '.idsig'); n_re += 1
# build_a17.py --pixel-phone expects system_ext/priv-app/{SystemUI/SystemUI.apk,Settings/Settings.apk} (same package as the GSI's own apps)
for n in ('SystemUI', 'Settings'):
    d = os.path.join(a.out, 'system_ext/priv-app', n); apks = [f for f in os.listdir(d) if f.endswith('.apk')]; assert len(apks) == 1, (n, apks)
    if apks[0] != n + '.apk': os.rename(os.path.join(d, apks[0]), os.path.join(d, n + '.apk'))
print(f'staged {sum(len(f) for _, _, f in os.walk(a.out))} files, {sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(a.out) for f in fs) >> 20} MB, re-signed {n_re} platform-cert apks (cert {ref[:16]}...)')
