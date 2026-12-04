#!/usr/bin/env python3
"""Build only the M30s back-gesture overlay (config_useBackGestureML=false) for the Calyx stage.
usage: make_gesture_overlay.py OUT_OVERLAY_DIR KEYS_DIR BUILD_TOOLS ANDROID_JAR
Reuses the reviewed overlay source and signer check from tools/pixel; the Safety overlay is Play-services only and is not built."""
import subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pixel'))
from make_compat_overlays import PLATFORM_CERT, certificate

out, keys, bt, jar = (Path(a) for a in sys.argv[1:5])
src = Path(__file__).resolve().parents[1] / 'pixel' / 'overlay-m30s-gesture'
assert certificate(keys / 'platform.x509.pem') == PLATFORM_CERT, 'platform certificate mismatch'
out.mkdir(parents=True, exist_ok=True)
apk = out / 'M30sGestureOverlay.apk'
with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    run = lambda *c: subprocess.run([str(x) for x in c], check=True)
    run(bt / 'aapt2', 'compile', '--dir', src / 'res', '-o', t / 'res.zip')
    run(bt / 'aapt2', 'link', '-o', t / 'raw.apk', '-I', jar, '--manifest', src / 'AndroidManifest.xml', '--min-sdk-version', '37', '--target-sdk-version', '37', t / 'res.zip')
    run(bt / 'zipalign', '-p', '-f', '4', t / 'raw.apk', t / 'al.apk')
    run(bt / 'apksigner', 'sign', '--key', keys / 'platform.pk8', '--cert', keys / 'platform.x509.pem', '--v4-signing-enabled', 'false', '--out', apk, t / 'al.apk')
res = subprocess.check_output([str(bt / 'aapt2'), 'dump', 'resources', str(apk)], text=True)
assert 'bool/config_useBackGestureML' in res and 'false' in res and 'true' not in res, res
print('built', apk, apk.stat().st_size, 'bytes')
