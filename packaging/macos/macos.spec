# PyInstaller 6: native macOS application bundle, using the original icon.
import os
from pathlib import Path

root = Path(SPECPATH).parents[1]
prefix = Path(os.environ['MAC_NATIVE_PREFIX'])
version = os.environ['SUBSYNC_RELEASE_VERSION']
arch = os.environ['MAC_TARGET_ARCH']
datas = [(str(root / 'LICENSE'), '.'), (str(root / 'subsync/key.pub'), '.'),
         (str(root / 'subsync/img'), 'img'), (str(root / 'subsync/locale'), 'locale')]
datas += [(str(p), 'licenses') for p in sorted((prefix / 'licenses').glob('*.txt'))]
a = Analysis([str(root / 'bin/subsync')], pathex=[str(root)],
    binaries=[], datas=datas,
    hiddenimports=['gizmo', 'wx.adv', 'wx.lib.agw.ultimatelistctrl', 'subsync.version'],
    noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='subsync-enhanced',
    console=False, upx=False, target_arch=arch, codesign_identity=None,
    entitlements_file=None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False,
    name='subsync-enhanced-macos')
app = BUNDLE(coll, name='SubSync Enhanced.app',
    icon=str(root / 'resources/icon.icns'),
    bundle_identifier='io.github.subsync_enhanced.SubSync', version=version,
    info_plist={'CFBundleDisplayName': 'SubSync Enhanced',
                'CFBundleShortVersionString': version, 'CFBundleVersion': version,
                'LSMinimumSystemVersion': os.environ['MACOSX_DEPLOYMENT_TARGET'],
                'NSHighResolutionCapable': True})
