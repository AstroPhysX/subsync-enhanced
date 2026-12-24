#!/usr/bin/env python3
"""Build Windows x64 release candidates using an existing native SDK layout."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import release_version as rv

ROOT = rv.ROOT
HERE = Path(__file__).resolve().parent
NATIVE_LIBRARIES = {
    'FFMPEG_DIR': ('avdevice', 'avformat', 'avfilter', 'avcodec',
                   'swresample', 'swscale', 'avutil'),
    'SPHINXBASE_DIR': ('sphinxbase',),
    'POCKETSPHINX_DIR': ('pocketsphinx',),
}


def msi_version(version):
    parts = tuple(map(int, rv.validate(version).split('.')))
    if any(n > limit for n, limit in zip(parts, (255, 255, 65535))):
        raise ValueError('MSI versions must fit 255.255.65535')
    return parts + (0,)


def native_paths(env):
    roots = []
    for var, libraries in NATIVE_LIBRARIES.items():
        if not env.get(var):
            raise ValueError(f'Set {var} to the absolute native dependency directory')
        root = Path(env[var]).resolve()
        candidates = [root / 'lib', root / 'bin/Release/x64', root]
        if not (root / 'include').is_dir():
            raise ValueError(f'Missing headers in {root / "include"}')
        for name in libraries:
            if not any((p / (name + '.lib')).is_file() for p in candidates):
                raise ValueError(f'Missing MSVC import library {name}.lib in {root}')
        roots.extend([root / 'bin', root / 'lib', root / 'bin/Release/x64', root])
    return roots


def collect_dlls(paths):
    dlls = {}
    for path in paths:
        for file in sorted(path.glob('*.dll')):
            key = file.name.lower()
            if key in dlls and hashlib.sha256(file.read_bytes()).digest() != hashlib.sha256(dlls[key].read_bytes()).digest():
                raise ValueError(f'Conflicting DLLs: {file} and {dlls[key]}')
            dlls[key] = file
    for name in ('avcodec', 'avdevice', 'avfilter', 'avformat', 'avutil', 'swresample', 'swscale', 'sphinxbase', 'pocketsphinx'):
        if not any(k == name + '.dll' or k.startswith(name + '-') for k in dlls):
            raise ValueError(f'Missing runtime DLL for {name}')
    return list(dlls.values())


def version_resource(version):
    numbers = msi_version(version)
    return f'''VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers!r}, prodvers={numbers!r},
    mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('FileDescription', 'SubSync Enhanced'),
    StringStruct('ProductName', 'SubSync Enhanced'),
    StringStruct('FileVersion', {version!r}),
    StringStruct('ProductVersion', {version!r})])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
'''


def run(*args, env=None):
    return subprocess.run([str(a) for a in args], cwd=ROOT, env=env, check=True)


def build(version, exe_only=False):
    if sys.platform != 'win32' or struct.calcsize('P') != 8:
        raise ValueError('Use 64-bit Windows Python on a Windows x64 build machine')
    msi_version(version)
    paths = native_paths(os.environ)
    dlls = collect_dlls(paths)
    staging = ROOT / 'build/windows-native-dlls'
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    for dll in dlls:
        shutil.copy2(dll, staging / dll.name)
    env = os.environ.copy()
    env.update(SUBSYNC_RELEASE_VERSION=version, USE_PKG_CONFIG='no',
               SUBSYNC_WINDOWS_DLL_DIR=str(staging))
    env['PATH'] = str(staging) + os.pathsep + env['PATH']
    # Build from the tracked default rather than packaging a local developer config.
    config = ROOT / 'subsync/config.py'
    if config.exists() and config.read_bytes() != (ROOT / 'subsync/config.py.template').read_bytes():
        raise ValueError('Existing subsync/config.py differs from template; use a clean checkout for release builds')
    shutil.copyfile(ROOT / 'subsync/config.py.template', config)
    rv.write(version, ROOT)
    resource = ROOT / 'build/windows-version.txt'
    resource.write_text(version_resource(version), encoding='utf-8')
    env['SUBSYNC_WINDOWS_VERSION_RESOURCE'] = str(resource)
    run(sys.executable, 'setup.py', 'build_ext', '--inplace', '--force', env=env)
    # Python >=3.8 uses explicit DLL search directories for extension modules.
    run(sys.executable, '-c',
        'import os; dlls = os.add_dll_directory(os.environ["SUBSYNC_WINDOWS_DLL_DIR"]); '
        'import gizmo, wx, subsync; from subsync import config; '
        'assert config.assetupd is None; '
        'assert subsync.version()[0] == os.environ["SUBSYNC_RELEASE_VERSION"]', env=env)
    run(sys.executable, ROOT / 'packaging/smoke_subtitle.py', env=env)
    env['SUBSYNC_WINDOWS_LICENSE_DIR'] = str(Path(env['FFMPEG_DIR']) / 'licenses')
    run(sys.executable, '-m', 'PyInstaller', '--clean', '--noconfirm',
        HERE / 'windows.spec', env=env)
    dist = ROOT / 'dist'
    bundle = dist / 'subsync-enhanced-windows'
    command = bundle / 'subsync-cmd.exe'
    # Test the frozen command without relying on the dependency staging directory.
    output = subprocess.check_output([str(command), '--version'], cwd=ROOT, text=True)
    if f'subsync version {version} on win32' not in output.splitlines():
        raise RuntimeError(f'Unexpected frozen version: {output!r}')
    for asset in ('img/logo.png', 'img/icon.png', 'key.pub', 'LICENSE'):
        if not (bundle / '_internal' / asset).is_file():
            raise RuntimeError(f'Missing frozen asset: {asset}')
    portable = dist / f'SubSync-Enhanced-{version}-windows-x86_64-portable.exe'
    if portable.exists():
        portable.unlink()
    (dist / 'subsync-enhanced-portable.exe').rename(portable)
    if not exe_only:
        wix = shutil.which('wix')
        if wix is None:
            raise ValueError('WiX CLI 5.x is required for the MSI (or use --exe-only)')
        run(wix, 'build', '-arch', 'x64', '-ext', 'WixToolset.UI.wixext',
            '-d', f'Version={version}', '-d', f'SourceDir={bundle}',
            '-d', f'LicenseRtf={ROOT / "resources/LICENSE.rtf"}',
            '-d', f'IconPath={ROOT / "resources/icon.ico"}',
            '-o', dist / f'SubSync-Enhanced-{version}-windows-x86_64.msi',
            HERE / 'installer.wxs')
    print('Windows release candidate files are in dist/. Test on Windows before publication.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('version', nargs='?')
    parser.add_argument('--exe-only', action='store_true')
    args = parser.parse_args()
    try:
        build(rv.resolve(args.version), args.exe_only)
    except (ValueError, OSError, subprocess.CalledProcessError, RuntimeError) as exc:
        parser.exit(1, str(exc) + '\n')


if __name__ == '__main__':
    main()
