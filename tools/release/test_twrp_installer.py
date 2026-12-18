"""Exercise the shipped installer flow with host-only fake partitions and commands (xz plays the bundled decoder; the real aarch64 decoder is run under qemu in CI)."""
import hashlib
import lzma
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile

BOOT = '95a51c57d70358209ba9ef003285eb77248d04f66fb3d14ffb16a95bbbe12190'
VENDOR = 'b6d7a31df460dcee31ad08aae0c2c7751a77032631fcc0f4365d7df5691f11e1'
WRAPPER = b'#!/bin/sh\nexec xz "$@"\n'


def load_package():
    import importlib.util
    spec = importlib.util.spec_from_file_location('package', Path(__file__).with_name('package_twrp.py'))
    pkg = importlib.util.module_from_spec(spec); spec.loader.exec_module(pkg); return pkg


@unittest.skipUnless(shutil.which('xz') and shutil.which('unzip'), 'host xz/unzip required')
class RecoveryFlowTests(unittest.TestCase):
    SIZE_MIB = 1                      # small fixture; the real size path is covered by BigStreamTest

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name); self.bin = self.root / 'bin'; self.bin.mkdir()
        for name in ('system', 'boot', 'vendor'): (self.root / name).write_bytes(('old-' + name).encode())
        self.size = self.SIZE_MIB * 1024 * 1024
        self.payload = (b'exact-system-fixture' * 65536)[:self.size]
        self.image_hash = hashlib.sha256(self.payload).hexdigest()
        self.zip = self.root / 'update.zip'; self.make_zip()
        self.pkg = load_package()
        self.render()
        self.command('id', 'echo 0')
        self.command('getprop', 'case "$1" in ro.product.device) echo "${DEVICE-m30s}";; ro.boot.em.model) echo "${EM_MODEL-SM-M307F}";; ro.product.model) echo "${MODEL_NAME-Galaxy M30s}";; ro.twrp.version) echo "${TWRP_VERSION-3.7}";; ro.bootmode) echo "${BOOTMODE:-recovery}";; esac')
        self.command('blockdev', f'echo "${{GEOMETRY:-{self.size}}}"')
        real_dd = shutil.which('dd')
        self.command('dd', f'case "$*" in *of=*) touch "$FIXTURE/write-attempted"; [ "${{FAIL_WRITE:-0}}" = 0 ] || exit 1;; *if=*) [ "${{FAIL_READ:-0}}" = 0 ] || exit 1;; esac\n'
                           f'[ "${{CORRUPT_AFTER_WRITE:-0}}" = 0 ] || case "$*" in *of=*) cat >/dev/null; printf corrupt > "$FIXTURE/system"; exit 0;; esac\nexec "{real_dd}" "$@"')
        self.command('sha256sum', '''case "$1" in
 "$FIXTURE/boot") echo "${BOOT_HASH:-%s}  $1";;
 "$FIXTURE/vendor") echo "${VENDOR_HASH:-%s}  $1";;
 *) exec python3 -c 'import hashlib,sys;print(hashlib.sha256(sys.stdin.buffer.read() if not sys.argv[1:] else open(sys.argv[1],"rb").read()).hexdigest()+"  -")' "$@";;
esac''' % (BOOT, VENDOR))
        self.env = dict(os.environ, PATH=str(self.bin) + ':' + os.environ['PATH'], FIXTURE=str(self.root))

    def render(self, xz_sha=None):
        script = self.pkg.render_installer(Path(__file__).with_name('twrp-system-update.sh').read_text(), BOOT, [VENDOR],
                                           xz_sha or hashlib.sha256(WRAPPER).hexdigest(), self.size)
        for name in ('system', 'boot', 'vendor'): script = script.replace('/dev/block/by-name/' + name, str(self.root / name))
        script = script.replace('[ -b "$SYSTEM" ] && [ -b "$BOOT" ] && [ -b "$VENDOR" ]', '[ -f "$SYSTEM" ] && [ -f "$BOOT" ] && [ -f "$VENDOR" ]')
        (self.root / 'mounts').write_text('')
        script = script.replace('/proc/mounts', str(self.root / 'mounts')).replace('/proc/self/fd/', '/dev/fd/')
        script = script.replace('/tmp/m30s-', str(self.root) + '/m30s-')
        self.script = self.root / 'installer'; self.script.write_text(script)

    def command(self, name, body):
        p = self.bin / name; p.write_text('#!/bin/sh\n' + body + '\n'); p.chmod(0o755)

    def make_zip(self, checksum=None, compressed=None, decoder=WRAPPER):
        with zipfile.ZipFile(self.zip, 'w') as z:
            z.writestr('system.sha256', (checksum or self.image_hash) + '\n')
            z.writestr('xzdec', decoder)
            z.writestr('system.img.xz', lzma.compress(self.payload) if compressed is None else compressed)

    def run_installer(self, **extra):
        return subprocess.run(['bash', str(self.script), '3', '1', str(self.zip)],
                              env=dict(self.env, **extra), capture_output=True, text=True, timeout=60)

    def test_success_writes_exact_system_and_preserves_other_partitions(self):
        r = self.run_installer(); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.root / 'system').read_bytes(), self.payload)
        self.assertEqual((self.root / 'boot').read_bytes(), b'old-boot')
        self.assertEqual((self.root / 'vendor').read_bytes(), b'old-vendor')
        self.assertIn('System readback verified', r.stdout)
        self.assertIn('Installed boot sha256', (self.root / 'm30s-install.log').read_text())

    def test_real_recovery_properties_accepted(self):
        # TWRP 3.7.0_9-0 on the M30s: em.model SM-M307F, product.model "Galaxy M30s"
        self.assertEqual(self.run_installer(EM_MODEL='SM-M307F', MODEL_NAME='Galaxy M30s').returncode, 0)

    def test_wrong_identity_geometry_boot_vendor_or_checksum_never_write(self):
        cases = ({'TWRP_VERSION': '', 'BOOTMODE': 'normal'}, {'DEVICE': 'another-device'}, {'EM_MODEL': 'SM-M307FN'}, {'EM_MODEL': '', 'MODEL_NAME': 'Galaxy M30s'},
                 {'EM_MODEL': '', 'MODEL_NAME': 'SM-M307FN'}, {'GEOMETRY': '1'}, {'BOOT_HASH': '0' * 64}, {'VENDOR_HASH': '0' * 64})
        for extra in cases:
            with self.subTest(extra=extra):
                self.assertNotEqual(self.run_installer(**extra).returncode, 0)
                self.assertFalse((self.root / 'write-attempted').exists())
        self.make_zip(checksum='0' * 64)
        self.assertNotEqual(self.run_installer().returncode, 0)
        self.assertFalse((self.root / 'write-attempted').exists())

    def test_fallback_to_product_model_when_boot_model_absent(self):
        self.assertEqual(self.run_installer(EM_MODEL='', MODEL_NAME='SM-M307F').returncode, 0)

    def test_bundled_decoder_tamper_or_failure_never_write(self):
        self.make_zip(decoder=b'#!/bin/sh\nexit 0\n')                     # hash differs from the baked one
        r = self.run_installer(); self.assertNotEqual(r.returncode, 0); self.assertIn('decoder checksum', r.stdout)
        bad = b'#!/bin/sh\nexit 3\n'; self.render(hashlib.sha256(bad).hexdigest()); self.make_zip(decoder=bad)   # right hash, does not run
        r = self.run_installer(); self.assertNotEqual(r.returncode, 0); self.assertIn('does not run', r.stdout)
        self.assertFalse((self.root / 'write-attempted').exists())

    def test_corrupt_compressed_payload_never_write(self):
        self.make_zip(compressed=b'not-xz')
        self.assertNotEqual(self.run_installer().returncode, 0)
        self.assertFalse((self.root / 'write-attempted').exists())

    def test_truncated_compressed_payload_never_write(self):
        self.make_zip(compressed=lzma.compress(self.payload)[:-200])
        r = self.run_installer(); self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.root / 'write-attempted').exists())

    def test_failed_write_reports_stay_in_recovery(self):
        r = self.run_installer(FAIL_WRITE='1')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('stay in recovery', r.stdout)
        self.assertNotIn('System readback verified', r.stdout)

    def test_mounted_system_rejects_before_write(self):
        (self.root / 'mounts').write_text(str(self.root / 'system') + ' /system ext4 ro 0 0\n')
        r = self.run_installer()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('Unmount', r.stdout)
        self.assertFalse((self.root / 'write-attempted').exists())

    def test_incorrect_readback_rejects_success(self):
        r = self.run_installer(CORRUPT_AFTER_WRITE='1')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('Readback mismatch', r.stdout)
        self.assertNotIn('System readback verified', r.stdout)

    def test_readback_command_failure_is_reported(self):
        r = self.run_installer(FAIL_READ='1')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('stay in recovery', r.stdout)
        self.assertNotIn('System readback verified', r.stdout)

    def test_live_root_ext4_rejected_even_with_alias_block_source(self):
        (self.root / 'mounts').write_text('/dev/root / ext4 ro 0 0\n')
        self.assertNotEqual(self.run_installer().returncode, 0)
        self.assertFalse((self.root / 'write-attempted').exists())


@unittest.skipUnless(os.environ.get('M30S_BIG_TEST') and shutil.which('xz') and shutil.which('unzip'), 'set M30S_BIG_TEST=1 (needs ~12 GB free)')
class BigStreamTest(RecoveryFlowTests):
    """Real 5033164800-byte geometry: streams > 4 GiB through unzip | decoder | dd and the bounded dd readback."""
    SIZE_MIB = 4800

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.size = self.SIZE_MIB * 1024 * 1024
        raw = self.root / 'payload.raw'
        with raw.open('wb') as f:                                          # zeros with markers before, at and after the 4 GiB and 2 GiB boundaries
            f.truncate(self.size)
            for off in (0, 2**31 - 5, 2**32 - 5, 2**32 + 7, self.size - 16): f.seek(off); f.write(os.urandom(16))
        h = hashlib.sha256()
        with raw.open('rb') as f:
            for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
        self.image_hash = h.hexdigest()
        subprocess.run(['xz', '-T0', '-1', '-k', '-f', str(raw)], check=True); self.xz = Path(str(raw) + '.xz')
        self.payload = None
        super_setup = RecoveryFlowTests.setUp.__wrapped__ if hasattr(RecoveryFlowTests.setUp, '__wrapped__') else None
        self.bin = self.root / 'bin'; self.bin.mkdir()
        for name in ('boot', 'vendor'): (self.root / name).write_bytes(('old-' + name).encode())
        (self.root / 'system').write_bytes(b'old-system')
        self.zip = self.root / 'update.zip'
        with zipfile.ZipFile(self.zip, 'w', allowZip64=True) as z:
            z.writestr('system.sha256', self.image_hash + '\n'); z.writestr('xzdec', WRAPPER); z.write(self.xz, 'system.img.xz', compress_type=zipfile.ZIP_STORED)
        self.pkg = load_package(); self.render()
        self.command('id', 'echo 0')
        self.command('getprop', 'case "$1" in ro.product.device) echo m30s;; ro.boot.em.model) echo SM-M307F;; ro.twrp.version) echo 3.7;; esac')
        self.command('blockdev', f'echo {self.size}')
        self.command('sha256sum', '''case "$1" in
 "$FIXTURE/boot") echo "%s  $1";; "$FIXTURE/vendor") echo "%s  $1";;
 *) exec sha256sum_real "$@";; esac''' % (BOOT, VENDOR))
        real = shutil.which('sha256sum') or shutil.which('shasum')
        (self.bin / 'sha256sum_real').write_text('#!/bin/sh\nexec %s %s "$@"\n' % (real, '' if real.endswith('sha256sum') else '-a 256')); (self.bin / 'sha256sum_real').chmod(0o755)
        self.env = dict(os.environ, PATH=str(self.bin) + ':' + os.environ['PATH'], FIXTURE=str(self.root))

    def test_streams_over_4gib_and_reads_back_bounded(self):
        r = self.run_installer(); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.root / 'system').stat().st_size, self.size)
        self.assertIn('System readback verified', r.stdout)

    # inherited small-fixture tests do not apply to the big fixture
    for _n in [n for n in dir(RecoveryFlowTests) if n.startswith('test_')]:
        locals()[_n] = None
    test_streams_over_4gib_and_reads_back_bounded = test_streams_over_4gib_and_reads_back_bounded
