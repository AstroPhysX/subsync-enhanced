# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 6 adaptation of the upstream installed/portable Windows spec.
import os
from pathlib import Path

root = Path(SPECPATH).parents[1]
dll_dir = Path(os.environ['SUBSYNC_WINDOWS_DLL_DIR'])
version_resource = os.environ['SUBSYNC_WINDOWS_VERSION_RESOURCE']
icon = str(root / 'resources/icon.ico')
datas = [(str(root / 'LICENSE'), '.'), (str(root / 'subsync/key.pub'), '.'),
         (str(root / 'subsync/img'), 'img'), (str(root / 'subsync/locale'), 'locale')]
license_dir = Path(os.environ['SUBSYNC_WINDOWS_LICENSE_DIR'])
datas += [(str(path), 'licenses') for path in sorted(license_dir.glob('*.txt'))]
binaries = [(str(path), '.') for path in sorted(dll_dir.glob('*.dll'))]
imports = ['gizmo', 'wx.adv', 'wx.lib.agw.ultimatelistctrl', 'subsync.version']

main = Analysis([str(root / 'bin/subsync')], pathex=[str(root)], binaries=binaries,
                datas=datas, hiddenimports=imports, noarchive=False)
pyz = PYZ(main.pure)
app = EXE(pyz, main.scripts, [], exclude_binaries=True, name='subsync-enhanced',
          console=False, upx=False, icon=icon, version=version_resource)
cmd = EXE(pyz, main.scripts, [], exclude_binaries=True, name='subsync-cmd',
          console=True, upx=False, icon=icon, version=version_resource)
debug = EXE(pyz, main.scripts, [], exclude_binaries=True, name='subsync-debug',
            console=True, debug=True, upx=False, icon=icon, version=version_resource)
COLLECT(app, cmd, debug, main.binaries, main.datas, strip=False, upx=False,
        name='subsync-enhanced-windows')

portable = Analysis([str(root / 'bin/portable')], pathex=[str(root)], binaries=binaries,
                    datas=datas, hiddenimports=imports, noarchive=False)
portable_pyz = PYZ(portable.pure)
EXE(portable_pyz, portable.scripts, portable.binaries, portable.datas, [],
    name='subsync-enhanced-portable', console=False, upx=False, icon=icon,
    version=version_resource)
