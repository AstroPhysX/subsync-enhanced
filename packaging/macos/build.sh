#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ $(uname -s) == Darwin ]] || { echo 'This script requires macOS' >&2; exit 1; }
: "${MAC_NATIVE_PREFIX:?Set MAC_NATIVE_PREFIX}" "${MACOSX_DEPLOYMENT_TARGET:?Set MACOSX_DEPLOYMENT_TARGET}"
[[ $# -le 1 ]] || { echo "Usage: $0 [X.Y.Z]" >&2; exit 1; }
version=$(python packaging/release_version.py resolve "$@")
export SUBSYNC_RELEASE_VERSION="$version"
export MAC_TARGET_ARCH=$(uname -m)
[[ $MAC_TARGET_ARCH == arm64 || $MAC_TARGET_ARCH == x86_64 ]]
python -c 'import platform, os; assert platform.machine() == os.environ["MAC_TARGET_ARCH"]'
export PKG_CONFIG_PATH="$MAC_NATIVE_PREFIX/lib/pkgconfig"
export PKG_CONFIG_LIBDIR="$PKG_CONFIG_PATH"
export USE_PKG_CONFIG=yes
# Do not silently overwrite a developer's local configuration.
if [[ -f subsync/config.py ]]; then
    cmp subsync/config.py subsync/config.py.template
else
    cp subsync/config.py.template subsync/config.py
fi
python packaging/release_version.py write "$version"
python setup.py build_ext --inplace --force -j "$(sysctl -n hw.logicalcpu)"
python packaging/smoke_subtitle.py
python -c 'import os, gizmo, wx; from subsync.config import assetupd; from subsync.version import version, version_short; assert assetupd is None; assert version == version_short == os.environ["SUBSYNC_RELEASE_VERSION"]'
python -m PyInstaller --clean --noconfirm packaging/macos/macos.spec
app="dist/SubSync Enhanced.app"
exe="$app/Contents/MacOS/subsync-enhanced"
lipo -verify_arch "$MAC_TARGET_ARCH" "$exe"
# PyInstaller performs ad-hoc signing for native execution, not notarization.
codesign --verify --deep --strict "$app"
for name in avdevice avformat avfilter avcodec swresample swscale avutil pocketsphinx sphinxbase; do
    test -n "$(find "$app/Contents/Frameworks" -name "lib$name*.dylib" -print -quit)" || { echo "Missing bundled $name"; exit 1; }
done
# Check the actual frozen program without relying on any DYLD overrides.
env -u DYLD_LIBRARY_PATH -u DYLD_FALLBACK_LIBRARY_PATH "$exe" --version | grep -Fx "subsync version $version on darwin"
# Verify the bundled executable, library and version metadata before packaging.
/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$app/Contents/Info.plist" | grep -Fx "$version"
work=$(mktemp -d "${RUNNER_TEMP:-/tmp}/subsync-mac-dmg.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
ditto "$app" "$work/SubSync Enhanced.app"
ln -s /Applications "$work/Applications"
output="dist/SubSync-Enhanced-$version-macos-$MAC_TARGET_ARCH.dmg"
hdiutil create -ov -volname 'SubSync Enhanced' -srcfolder "$work" -format UDZO "$output"
hdiutil verify "$output"
(cd dist && shasum -a 256 "$(basename "$output")" > "$(basename "$output").sha256")
