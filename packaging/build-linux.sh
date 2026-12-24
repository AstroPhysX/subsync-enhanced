#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $# -le 1 ]] || { echo "Usage: $0 [X.Y.Z]" >&2; exit 1; }
version=$(python packaging/release_version.py resolve "$@")
export SUBSYNC_RELEASE_VERSION="$version"
[[ $(uname -m) == x86_64 ]] || { echo 'Expected x86_64'; exit 1; }
# Preserve local configuration; generate only if absent.
[[ -f subsync/config.py ]] || cp subsync/config.py.template subsync/config.py
python packaging/release_version.py write "$version"
python -m PyInstaller --version
python setup.py build_ext --inplace -j "${JOBS:-4}"
python -c 'import gizmo, wx, subsync; print(subsync.version(), wx.version())'
python -m PyInstaller --clean --noconfirm packaging/release.spec
bundle=dist/subsync-enhanced
"$bundle/subsync-enhanced" --version | grep -Fx "subsync version $version on linux"
appdir=dist/SubSync-Enhanced.AppDir
rm -rf -- "$appdir"
mkdir -p "$appdir/usr/bin"
cp -a "$bundle/." "$appdir/usr/bin/"
install -m 755 packaging/AppRun "$appdir/AppRun"
install -m 644 packaging/subsync-enhanced.desktop "$appdir/subsync-enhanced.desktop"
install -m 644 subsync/img/icon.png "$appdir/subsync-enhanced.png"
install -m 644 subsync/img/icon.png "$appdir/.DirIcon"
install -Dm 644 subsync/img/icon.png "$appdir/usr/share/icons/hicolor/128x128/apps/subsync-enhanced.png"
install -Dm 644 packaging/subsync-enhanced.desktop "$appdir/usr/share/applications/subsync-enhanced.desktop"
test -s "$bundle/_internal/img/logo.png"
test -s "$bundle/_internal/img/icon.png"
if [[ -n ${APPIMAGETOOL:-} ]]; then
  ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$APPIMAGETOOL" "$appdir" "dist/SubSync-Enhanced-$version-linux-x86_64.AppImage"
else
  echo 'AppDir ready. Set APPIMAGETOOL to the absolute path of appimagetool to create the AppImage.'
fi
