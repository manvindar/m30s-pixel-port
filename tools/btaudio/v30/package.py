import hashlib
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

base = Path(__file__).resolve().parent
sums = (base / "vendor.sha256").read_bytes()
script = (base / "update-binary").read_bytes().replace(
    b"@MANIFEST@", hashlib.sha256(sums).hexdigest().encode())
payload = {}
for line in sums.decode().splitlines():
    expected, name = line.split()
    data = (Path(sys.argv[1]) / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise SystemExit("Unexpected payload " + name)
    payload["vendor/" + name.removeprefix("./")] = data
with ZipFile(sys.argv[2], "w", ZIP_DEFLATED) as z:
    entry = ZipInfo("META-INF/com/google/android/update-binary")
    entry.external_attr = 0o100755 << 16
    z.writestr(entry, script)
    z.writestr("META-INF/com/google/android/updater-script", "# Recovery shell installer\n")
    z.writestr("vendor.sha256", sums)
    for path, data in payload.items():
        z.writestr(path, data)
