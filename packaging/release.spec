# PyInstaller 6; run from repository root.
import sys
from pathlib import Path
root = Path(SPECPATH).parent
analysis = Analysis([str(root / 'bin/subsync')], pathex=[str(root)],
    datas=[(str(root / 'LICENSE'), '.'), (str(root / 'subsync/key.pub'), '.'),
           (str(root / 'subsync/img'), 'img'), (str(root / 'subsync/locale'), 'locale')],
    hiddenimports=['gizmo', 'wx.adv', 'wx.lib.agw.ultimatelistctrl', 'subsync.version'],
    binaries=[], excludes=[], noarchive=False)
pyz = PYZ(analysis.pure)
exe = EXE(pyz, analysis.scripts, [], exclude_binaries=True, name='subsync-enhanced',
          console=sys.platform != 'win32', upx=False,
          icon=str(root / 'resources/icon.ico') if sys.platform == 'win32' else None)
coll = COLLECT(exe, analysis.binaries, analysis.datas, strip=False, upx=False,
               name='subsync-enhanced')
