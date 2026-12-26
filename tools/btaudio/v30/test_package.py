"""Exercise installer control flow on a temporary directory without mounting anything."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import hashlib
import subprocess
import sys

archive = Path(sys.argv[1]).resolve()
with ZipFile(archive) as z:
    script = z.read("META-INF/com/google/android/update-binary").decode()
    sums = z.read("vendor.sha256").decode().splitlines()
    for line in sums:
        expected, name = line.split()
        assert hashlib.sha256(z.read("vendor/" + name[2:])).hexdigest() == expected
with TemporaryDirectory() as tmp:
    root = Path(tmp)
    vendor = root / "vendor"
    for line in sums:
        (vendor / line.split()[1]).parent.mkdir(parents=True,exist_ok=True)
    manifest = vendor / "etc/vintf/manifest.xml"
    manifest.write_bytes(b"fixture")
    test = script.replace("/proc/self/fd/", "/dev/fd/").replace("[ -b \"$v\" ]","true")
    test = test.replace("/tmp/m30saudio.",tmp+"/m30saudio.").replace("/proc/mounts","/dev/null")
    test = test.replace("mnt=$dir/vendor", "mnt="+str(vendor)).replace('rmdir "$mnt" "$dir"', 'rmdir "$dir"')
    test = test.replace("d0bf714d0bde10307d3e6501ed3c29e063a8af9578a0ac406176137210cd90a1",
                        hashlib.sha256(b"fixture").hexdigest())
    test = test.replace('mkdir "$mnt" "$dir/files"', 'mkdir -p "$mnt" "$dir/files"')
    setup = """
getprop(){ echo m30s; }
mount(){ :; }
umount(){ :; }
blockdev(){ echo 629145600; }
readlink(){ echo /fakevendor; }
chown(){ :; }
chcon(){ :; }
sync(){ :; }
sha256sum(){ shasum -a 256 "$@"; }
"""
    def run(code, success):
        r = subprocess.run(["bash","-c",setup+code,"test","3","1",str(archive)],capture_output=True)
        assert (r.returncode==0)==success,(r.stdout,r.stderr)
    run(test.replace("chcon \"u:object_r:", "false \"u:object_r:"),False)
    assert all(not (vendor / line.split()[1]).exists() for line in sums)
    run(test,True)
    run(test,True)
    first = vendor / sums[0].split()[1]
    first.write_bytes(b"unrelated")
    run(test,False)
    assert first.read_bytes()==b"unrelated"
print("Payload, cleanup, install, repeat and conflict checks passed")
