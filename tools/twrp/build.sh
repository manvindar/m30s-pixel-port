#!/bin/bash
# build.sh <system.img raw> <outdir>: patched services.jar + TWRP installer zips + gzip image parts (<2 GB each).
set -euo pipefail
IMG=$1; OUT=$2; HERE=$(cd "$(dirname "$0")" && pwd); W=$(mktemp -d); mkdir -p "$OUT"
debugfs -R "dump /system/framework/services.jar $W/services.jar" "$IMG" 2>/dev/null
[ -s "$W/services.jar" ] || debugfs -R "dump /framework/services.jar $W/services.jar" "$IMG"
apktool d -r -f "$W/services.jar" -o "$W/d" >/dev/null
python3 "$HERE/patch_services.py" "$W/d"
apktool b -f "$W/d" -o "$W/new.jar" >/dev/null
FIX=$(sha256sum "$W/new.jar" | cut -d' ' -f1)
RAW=$(sha256sum "$IMG" | cut -d' ' -f1)
sed "s/@FIX_SHA@/$FIX/" "$HERE/update-binary" > "$W/update-binary"
python3 - "$W" "$OUT" "$RAW" <<'PY'
import sys, zipfile
w, out, raw = sys.argv[1:]
ub = open(w + '/update-binary', 'rb').read()
def mk(name, full):
    with zipfile.ZipFile(out + '/' + name, 'w') as z:
        for n, d in (('META-INF/com/google/android/update-binary', ub), ('META-INF/com/google/android/updater-script', b'# Handled by guarded update-binary\n')):
            i = zipfile.ZipInfo(n, (2026, 1, 1, 0, 0, 0)); i.external_attr = 0o755 << 16; i.compress_type = zipfile.ZIP_DEFLATED; z.writestr(i, d)
        z.writestr(zipfile.ZipInfo('services.jar', (2026, 1, 1, 0, 0, 0)), open(w + '/new.jar', 'rb').read())
        if full: z.writestr(zipfile.ZipInfo('system.sha256', (2026, 1, 1, 0, 0, 0)), raw + '\n')
mk('M30s-A17-TWRP-fix-only.zip', False); mk('M30s-A17-TWRP-full.zip', True)
PY
gzip -6 -c "$IMG" | split -b 1900m -a 2 - "$OUT/M30s-A17-system.img.gz.part-"
echo "$RAW" > "$OUT/system-raw.sha256"; (cd "$OUT" && sha256sum * > SHA256SUMS); cat "$OUT/SHA256SUMS"
