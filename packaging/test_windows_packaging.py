import importlib.util
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

spec = importlib.util.spec_from_file_location('windows_build', Path(__file__).parent / 'windows/build.py')
win = importlib.util.module_from_spec(spec)
spec.loader.exec_module(win)


class WindowsPackagingTests(unittest.TestCase):
    def test_version(self):
        self.assertEqual(win.msi_version('0.1.0'), (0, 1, 0, 0))
        self.assertIn("'0.1.0'", win.version_resource('0.1.0'))
        for version in ('256.0.0', '0.256.0', '0.0.65536', 'v0.1.0'):
            with self.assertRaises(ValueError):
                win.msi_version(version)

    def test_dlls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for names in win.NATIVE_LIBRARIES.values():
                for name in names:
                    (root / (name + '.dll')).write_bytes(b'example')
            self.assertEqual(len(win.collect_dlls([root])), 9)
            other = root / 'other'
            other.mkdir()
            (other / 'avcodec.dll').write_bytes(b'different')
            with self.assertRaisesRegex(ValueError, 'Conflicting DLLs'):
                win.collect_dlls([root, other])
            (root / 'avcodec.dll').unlink()
            with self.assertRaisesRegex(ValueError, 'Missing runtime DLL'):
                win.collect_dlls([root])

    def test_native_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {}
            for var, names in win.NATIVE_LIBRARIES.items():
                folder = root / var
                (folder / 'include').mkdir(parents=True)
                (folder / 'lib').mkdir()
                for name in names:
                    (folder / 'lib' / (name + '.lib')).touch()
                env[var] = str(folder)
            self.assertEqual(len(win.native_paths(env)), 12)
            with self.assertRaisesRegex(ValueError, 'Set FFMPEG_DIR'):
                win.native_paths({})

    def test_installer_identity(self):
        ns = {'w': 'http://wixtoolset.org/schemas/v4/wxs'}
        new = ET.parse(win.HERE / 'installer.wxs').find('w:Package', ns)
        old = ET.parse(win.ROOT / 'resources/subsync.wxs').find('{http://schemas.microsoft.com/wix/2006/wi}Product')
        self.assertNotEqual(new.get('UpgradeCode').lower(), old.get('UpgradeCode').lower())
        self.assertEqual(new.get('Version'), '$(var.Version)')

    def test_windows_config(self):
        from unittest.mock import patch
        import sys
        import os
        source = (win.ROOT / 'subsync/config.py.template').read_text()
        namespace = {'__file__': 'config.py'}
        with patch.object(sys, 'platform', 'win32'), patch.dict(os.environ, {'APPDATA': 'test-appdata'}):
            exec(compile(source, 'config.py', 'exec'), namespace)
        self.assertEqual(namespace['appname'], 'subsync-enhanced')
        self.assertIsNone(namespace['assetupd'])
        self.assertEqual(namespace['configdir'], namespace['shareddir'])
        self.assertIn('/assets/assets.json', namespace['assetsurl'])


if __name__ == '__main__':
    unittest.main()
