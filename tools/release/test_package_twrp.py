import importlib.util
import json
from pathlib import Path
import io, lzma, tempfile, zipfile
import unittest

spec = importlib.util.spec_from_file_location('package', Path(__file__).with_name('package_twrp.py'))
package = importlib.util.module_from_spec(spec); spec.loader.exec_module(package)


class CandidateGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.build = {'source_commit': 'exact-source', 'actions_run': 'https://github.com/owner/repo/actions/runs/123',
                      'experimental_dirty_flash': True, 'graphics_acceptance': False, 'system_bytes': 5033164800}
        self.graphics = {'status': 'experimental-mechanical-pass', 'acceptance': False}

    def write(self):
        (self.root / 'build-receipt.json').write_text(json.dumps(self.build))
        (self.root / 'graphics-compatibility-verification.json').write_text(json.dumps(self.graphics))

    def test_exact_mechanical_pass_retains_false_acceptance(self):
        self.write()
        b, g = package.validate_receipts(self.root, 'exact-source', '123')
        self.assertIs(b['graphics_acceptance'], False)
        self.assertIs(g['acceptance'], False)

    def test_identity_or_geometry_drift_rejected(self):
        for key, value in [('source_commit', 'different'), ('actions_run', 'https://github.com/owner/repo/actions/runs/124'),
                           ('system_bytes', 1), ('experimental_dirty_flash', False), ('graphics_acceptance', True)]:
            with self.subTest(key=key):
                old = self.build[key]; self.build[key] = value; self.write()
                with self.assertRaises(RuntimeError): package.validate_receipts(self.root, 'exact-source', '123')
                self.build[key] = old

    def test_failed_partial_or_acceptance_claim_rejected(self):
        for key, value in [('status', 'failure'), ('status', 'partial'), ('acceptance', True), ('error', 'failed linkage')]:
            with self.subTest(key=key):
                self.graphics = {'status': 'experimental-mechanical-pass', 'acceptance': False, key: value}; self.write()
                with self.assertRaises(RuntimeError): package.validate_receipts(self.root, 'exact-source', '123')

    def test_missing_receipts_do_not_pass(self):
        with self.assertRaises(FileNotFoundError): package.validate_receipts(self.root, 'exact-source', '123')


class CompleteArchiveTests(unittest.TestCase):
    def setUp(self):
        import hashlib, lzma
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'system.img.xz'
        self.raw = b'complete system image' * 1000
        self.path.write_bytes(lzma.compress(self.raw))
        self.sha = hashlib.sha256(self.raw).hexdigest()

    def test_complete_stream_matches_raw_identity(self):
        self.assertEqual(package.validate_system_archive(self.path, self.sha, len(self.raw)), len(self.raw))

    def test_short_image_and_wrong_hash_rejected(self):
        with self.assertRaises(RuntimeError):
            package.validate_system_archive(self.path, self.sha, len(self.raw) + 1)
        with self.assertRaises(RuntimeError):
            package.validate_system_archive(self.path, '0' * 64, len(self.raw))

    def test_truncated_stream_rejected(self):
        self.path.write_bytes(self.path.read_bytes()[:-8])
        with self.assertRaises((EOFError, package.lzma.LZMAError)):
            package.validate_system_archive(self.path, self.sha, len(self.raw))

    def test_single_file_size_limit_rejected(self):
        from unittest.mock import patch
        with patch.object(package, 'RELEASE_FILE_LIMIT', self.path.stat().st_size):
            with self.assertRaisesRegex(RuntimeError, 'never split'):
                package.validate_system_archive(self.path, self.sha, len(self.raw))


class EmbeddedZipStreamTests(unittest.TestCase):
    def test_truncated_embedded_stream_detected(self):
        data = bytes(range(256)) * 16; sha = package.hashlib.sha256(data).hexdigest(); xz = lzma.compress(data)
        def zipped(blob):
            b = io.BytesIO()
            with zipfile.ZipFile(b, 'w') as z: z.writestr('system.sha256', sha + '\n'); z.writestr('system.img.xz', blob)
            return zipfile.ZipFile(io.BytesIO(b.getvalue()))
        package.verify_zip_system(zipped(xz), sha, 4096)
        with self.assertRaises(Exception): package.verify_zip_system(zipped(xz[:len(xz) // 2]), sha, 4096)
        with self.assertRaises(RuntimeError): package.verify_zip_system(zipped(xz), sha, 4097)


class RenderInstallerTests(unittest.TestCase):
    T = (Path(__file__).with_name('twrp-system-update.sh')).read_text()

    def test_hashes_baked_and_no_placeholder_left(self):
        b, v1, v2 = 'a' * 64, 'b' * 64, 'c' * 64
        out = package.render_installer(self.T, b, [v1, v2])
        self.assertIn(b, out); self.assertIn(v1 + '|' + v2 + ')', out); self.assertNotIn('@BOOT_SHA@', out)

    def test_malformed_hash_rejected(self):
        for bad in ('x' * 64, 'a' * 63, 'A' * 64):
            with self.assertRaises(RuntimeError): package.render_installer(self.T, bad, ['b' * 64])
        with self.assertRaises(RuntimeError): package.render_installer(self.T, 'a' * 64, ['b' * 64 + '|' + 'c' * 64])
