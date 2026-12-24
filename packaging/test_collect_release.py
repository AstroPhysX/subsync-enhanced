import hashlib
from pathlib import Path
import tempfile
import unittest

from collect_release import collect


class CollectReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.incoming = self.root / 'incoming'
        self.output = self.root / 'output'
        self.files = []
        for group, suffix in [('appimage', 'linux-x86_64.AppImage'),
                              ('flatpak', 'linux-x86_64.flatpak'),
                              ('windows', 'windows-x86_64.msi'),
                              ('windows', 'windows-x86_64-portable.exe')]:
            file = self.incoming / group / ('SubSync-Enhanced-0.1.0-' + suffix)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(suffix.encode('ascii'))
            digest = hashlib.sha256(file.read_bytes()).hexdigest()
            file.with_name(file.name + '.sha256').write_bytes(
                (digest + '  ' + file.name + '\r\n').encode('ascii'))
            self.files.append(file)

    def test_collect(self):
        collect('0.1.0', self.incoming, self.output)
        self.assertEqual(len(list(self.output.iterdir())), 5)
        self.assertEqual(len((self.output / 'SHA256SUMS.txt').read_text().splitlines()), 4)

    def test_corrupted_file(self):
        self.files[0].write_bytes(b'corrupt')
        with self.assertRaisesRegex(ValueError, 'Checksum mismatch'):
            collect('0.1.0', self.incoming, self.output)
        self.assertFalse(self.output.exists())

    def test_missing_file(self):
        self.files[-1].unlink()
        with self.assertRaisesRegex(ValueError, 'Missing or empty'):
            collect('0.1.0', self.incoming, self.output)
        self.assertFalse(self.output.exists())
