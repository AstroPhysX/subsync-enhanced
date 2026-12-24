from pathlib import Path
import os
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent


class MacOSPackagingTests(unittest.TestCase):
    def test_mac_config_is_independent(self):
        namespace = {'__file__': 'config.py'}
        source = (ROOT / 'subsync/config.py.template').read_text()
        with patch.object(sys, 'platform', 'darwin'):
            exec(compile(source, 'config.py', 'exec'), namespace)
        self.assertEqual(namespace['appname'], 'subsync-enhanced')
        self.assertTrue(namespace['configdir'].endswith(os.path.join('Library', 'Preferences', 'subsync-enhanced')))
        self.assertIsNone(namespace['assetupd'])
        self.assertTrue(namespace['assetsurl'].endswith('/assets/assets.json'))

    def test_macos_spec_parses(self):
        path = ROOT / 'packaging/macos/macos.spec'
        compile(path.read_text(), str(path), 'exec')


if __name__ == '__main__':
    unittest.main()
