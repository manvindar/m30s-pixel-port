#!/usr/bin/env python3
"""Skip Settings' forced ProcStats reload on Developer options when PSS profiling is off.

MemoryUsagePreferenceController.lambda$updateState$0 calls ProcStatsData.refreshStats(true) (a full process-stats reload over Binder) and only afterwards reads
force_enable_pss_profiling; with it off (the default) the result is discarded. The patch reads the setting first and returns early. Behaviour with profiling on is unchanged.

Fail closed: the method must decode to exactly the known upstream body (EXPECTED_SHA256, line-number/blank lines stripped), or nothing is written.
Only the one dex holding the class is replaced; the caller re-signs with the platform key (stage_pixel_phone.py RESIGN).
usage: patch_settings_memusage.py IN.apk OUT.apk apktool.jar
"""
import hashlib, os, re, shutil, subprocess, sys, tempfile, zipfile
CLS = b'Lcom/android/settings/development/MemoryUsagePreferenceController;'
REL = 'com/android/settings/development/MemoryUsagePreferenceController.smali'
HEAD = '.method private synthetic lambda$updateState$0()V\n    .locals 6\n'
EXPECTED_SHA256 = 'fe9bc66489e89882434ba21477f3240ef364ce4607f21a59d097c3f77f51038d'
NEW = HEAD + '''
    iget-object v0, p0, Lcom/android/settingslib/core/AbstractPreferenceController;->mContext:Landroid/content/Context;

    invoke-virtual {v0}, Landroid/content/Context;->getContentResolver()Landroid/content/ContentResolver;

    move-result-object v1

    const-string v2, "force_enable_pss_profiling"

    const/4 v3, 0x0

    invoke-static {v1, v2, v3}, Landroid/provider/Settings$Global;->getInt(Landroid/content/ContentResolver;Ljava/lang/String;I)I

    move-result v1

    const/4 v2, 0x1

    if-eq v1, v2, :m30s_pss_on

    sget v1, Lcom/android/settings/R$string;->pss_profiling_disabled:I

    invoke-virtual {v0, v1}, Landroid/content/Context;->getString(I)Ljava/lang/String;

    move-result-object v0

    new-instance v1, Lcom/android/settings/development/MemoryUsagePreferenceController$$ExternalSyntheticLambda1;

    invoke-direct {v1, p0, v0}, Lcom/android/settings/development/MemoryUsagePreferenceController$$ExternalSyntheticLambda1;-><init>(Lcom/android/settings/development/MemoryUsagePreferenceController;Ljava/lang/String;)V

    invoke-static {v1}, Lcom/android/settingslib/utils/ThreadUtils;->postOnMainThread(Ljava/lang/Runnable;)V

    return-void

    :m30s_pss_on
'''
def method_of(s):
    i = s.index(HEAD); j = s.index('.end method', i)
    return s[i:j]
def canon(m):      # baksmali renames labels on re-decode; compare with labels numbered by first appearance
    names = {}
    return re.sub(r'(?<=[\s,]):[A-Za-z_]\w*(?=\s|$)', lambda x: names.setdefault(x.group(), f':L{len(names)}'), m)
def norm(m): return '\n'.join(l.rstrip() for l in m.splitlines() if l.strip() and not l.strip().startswith('.line'))
def main(src, dst, jar):
    z = zipfile.ZipFile(src)
    dexes = [n for n in z.namelist() if re.fullmatch(r'classes\d*\.dex', n) and CLS in z.read(n)]
    assert len(dexes) == 1, f'MemoryUsagePreferenceController must be in exactly one dex, found {dexes}'
    dex = dexes[0]; t = tempfile.mkdtemp()
    try:
        mini = os.path.join(t, 'mini.apk')
        with zipfile.ZipFile(mini, 'w', zipfile.ZIP_DEFLATED) as mz:
            mz.writestr('AndroidManifest.xml', z.read('AndroidManifest.xml')); mz.writestr('classes.dex', z.read(dex))     # apktool only decodes the primary dex name
        tree = os.path.join(t, 'tree')
        subprocess.run(['java', '-jar', jar, 'd', '-r', '-f', mini, '-o', tree], check=True, capture_output=True)
        sd = next(d for d in os.listdir(tree) if d.startswith('smali'))
        p = os.path.join(tree, sd, REL); s = open(p).read()
        h = hashlib.sha256(norm(method_of(s)).encode()).hexdigest()
        assert h == EXPECTED_SHA256, f'lambda$updateState$0 differs from the known upstream body ({h}); not patching'
        assert 'refreshStats' in method_of(s)
        orig = method_of(s)
        open(p, 'w').write(s.replace(orig, NEW + orig[len(HEAD):], 1))      # guard, then the untouched original body after :m30s_pss_on
        built = os.path.join(t, 'built.apk')
        subprocess.run(['java', '-jar', jar, 'b', tree, '-o', built], check=True, capture_output=True)
        newdex = zipfile.ZipFile(built).read('classes.dex')
        assert b'force_enable_pss_profiling' in newdex
        # re-decode the rebuilt dex and check both control-flow paths: guard prefix, then the original body byte-for-byte, ending in return-void
        chk = os.path.join(t, 'chk.apk')
        with zipfile.ZipFile(chk, 'w') as cz:
            cz.writestr('AndroidManifest.xml', z.read('AndroidManifest.xml')); cz.writestr('classes.dex', newdex)
        subprocess.run(['java', '-jar', jar, 'd', '-r', '-f', chk, '-o', os.path.join(t, 'chk')], check=True, capture_output=True)
        m = canon(norm(method_of(open(os.path.join(t, 'chk', sd, REL)).read())))
        want = canon(norm(NEW + orig[len(HEAD):]))
        if os.environ.get('M30S_DBG'): open(os.environ['M30S_DBG'], 'w').write(m + '\n=====\n' + want)
        assert m == want, 'rebuilt method differs from guard + original body'
        assert 'refreshStats' in m and m.index(':L0\n') < m.index('refreshStats') and m.rstrip().endswith('return-void'), 'profiling-on path lost'
        assert m.count('return-void') == 2 and 'refreshStats' in m
        with zipfile.ZipFile(dst, 'w') as zo:
            for i in z.infolist():
                if re.fullmatch(r'META-INF/([^/]+\.(SF|RSA|DSA|EC)|MANIFEST\.MF)', i.filename): continue          # only the old signature files are void (the caller re-signs); META-INF/services etc. stay
                zo.writestr(i, newdex if i.filename == dex else z.read(i), compress_type=i.compress_type)
        print(f'patched {dex} of {os.path.basename(src)}')
    finally:
        shutil.rmtree(t, ignore_errors=True)
if __name__ == '__main__':
    main(*sys.argv[1:4])
