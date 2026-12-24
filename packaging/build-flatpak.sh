#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $# -le 1 ]] || { echo "Usage: $0 [X.Y.Z]" >&2; exit 1; }
version=$(python3 packaging/release_version.py resolve "$@")
app=io.github.subsync_enhanced.SubSync
rm -rf -- build/flatpak-source
mkdir -p build/flatpak-source dist
# Copy tracked source (including working-tree edits), never the local venv or binaries.
git ls-files -z | tar --null -T - -cf - | tar -xf - -C build/flatpak-source
# Include the new packaging files even before they are committed.
mkdir -p build/flatpak-source/packaging
cp -a packaging/flatpak build/flatpak-source/packaging/
python3 packaging/release_version.py write "$version" --root build/flatpak-source --flatpak
flatpak run org.flatpak.Builder --user --state-dir=build/flatpak-state --force-clean --repo=build/flatpak-repo \
  build/flatpak-app "packaging/flatpak/$app.json"
flatpak build-bundle build/flatpak-repo "dist/SubSync-Enhanced-$version-linux-x86_64.flatpak" "$app"
