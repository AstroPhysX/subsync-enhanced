# Building SubSync Enhanced releases

## Linux AppImage

Run from the existing Ubuntu 22.04 development environment with its Python virtual environment active. This assumes the native engine already builds and the GUI runs. Install PyInstaller 6 in that environment.

```sh
bash packaging/build-linux.sh 0.1.0
```

The script generates version metadata, builds the native extension, freezes the program and runs a version smoke test. Outputs: `dist/subsync-enhanced/` and `dist/SubSync-Enhanced.AppDir/`.

Launch `dist/subsync-enhanced/subsync-enhanced` to test the frozen application. Then test `dist/SubSync-Enhanced.AppDir/AppRun` from the Fedora host, outside Distrobox.

Obtain the x86-64 appimagetool from https://github.com/AppImage/appimagetool/releases and make it executable. To assemble the already-tested AppDir without rebuilding:

```sh
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 /absolute/path/to/appimagetool dist/SubSync-Enhanced.AppDir dist/SubSync-Enhanced-0.1.0-linux-x86_64.AppImage
```

Test the AppImage on a clean Linux system. Ubuntu 22.04 is the build baseline, not a guarantee of compatibility with older distributions. GTK and graphics integration may require host libraries. Verify native dependency resolution, both synchronization modes, assets, linked tasks and drag-and-drop. Do not publish until these pass and bundled dependency licenses and corresponding-source obligations have been reviewed. See the following sections for Flatpak and Windows packaging.

## Release versioning (all platforms)

Release builds use one exact Git tag, `vX.Y.Z`, pointing at the commit being
built. The resolver strips the `v`; it does not use the nearest older tag.
For local candidate builds without a tag, supply the version explicitly:

```sh
python3 packaging/release_version.py resolve 0.1.0
# Ubuntu 22.04 with the existing virtual environment active:
bash packaging/build-linux.sh 0.1.0
# Fedora host with the existing Flatpak Builder and GNOME SDK:
bash packaging/build-flatpak.sh 0.1.0
```

Once a release tag exists on HEAD, both scripts can be called without an
argument. The version is embedded in the Python application, passed to
`setup.py` through `SUBSYNC_RELEASE_VERSION`, and used in the output filenames.
Flatpak AppStream release metadata is generated in the staging copy with the
same version and current UTC build date; the tracked XML is a template.
It remains marked as a development release until publication is finalized.
Do not create or push a public release tag until the release workflow is ready.

The version resolver and metadata generator can be tested without any native
build dependencies:

```sh
python3 -m unittest discover -s packaging -p 'test_release_version.py'
```

## Windows x64 release candidate (native Windows runner)

The upstream Windows packaging uses PyInstaller, WiX and a portable launcher.
The enhanced build uses PyInstaller 6 and a separate WiX 5 MSI identity. The
portable output is a direct one-file executable (no extra 7-Zip extraction
wrapper). The installed app uses `%APPDATA%/subsync-enhanced` for settings and
assets; portable settings and assets remain beside the executable. Original
SubSync application updates are disabled on Windows, but the signed language
asset source is unchanged. The installer supplies a Start Menu shortcut and
installation directory wizard, not the old optional desktop shortcut.

On a **64-bit Windows** runner with MSVC, Python 3.12 x64, WiX 5 and its matching
`WixToolset.UI.wixext` installed, install the Python requirements and build:

```powershell
python -m pip install -r packaging/windows/requirements.txt
# Set these to the native dependency roots containing headers, .lib import
# libraries and x64 DLLs. The Sphinx VS bin/Release/x64 layout is also accepted.
$env:FFMPEG_DIR = 'C:\native\ffmpeg'
$env:SPHINXBASE_DIR = 'C:\native\sphinxbase'
$env:POCKETSPHINX_DIR = 'C:\native\pocketsphinx'
python packaging/windows/build.py 0.1.0
```

For an exact release tag, omit the version argument. Use `--exe-only` to build
and smoke-test the installed executables and portable EXE without WiX. The build
expects compatible FFmpeg 4.4 and legacy SphinxBase/PocketSphinx (5prealpha)
native libraries; provisioning those on the hosted runner is a separate step.
Do not run this command on Fedora. Test installation, upgrade, uninstall,
portable launch, language downloads, both synchronization modes and all batch
operations on Windows before releasing. The artifacts are unsigned candidates.
Review dependency licensing, corresponding source and security before release.


## macOS candidates (native hosted runners)

Use **Build macOS (Apple Silicon and Intel)** in GitHub Actions. Choose `both`,
`arm64` or `x86_64`. The default runner image is macOS 15; macOS 26 is an
optional fallback for runner availability, not a verified compatibility fix.
The two targets use their own native architecture and native-library cache.
The minimum target is macOS 14, not a confirmed minimum supported version.
DMGs are ad-hoc signed, not Developer ID signed or notarized. Do not advertise
macOS support until the native builds and actual application tests pass.
A hosted runner allocation failure is not a compilation failure: retry a
specific architecture, and inspect the first failing build step if it starts.

## First public release (v0.1.0)

The `release.yml` workflow builds the AppImage, Flatpak, Windows MSI and
portable EXE from the exact tagged commit, checks their SHA-256 digests and
creates a draft release. macOS candidates remain independent of this gate.
Manual workflow dispatch only builds artifacts; it does not publish a release.

Before publishing a draft:

- Confirm the performance patches and regression tests are in the tagged commit.
- Download the four newly built assets and check their SHA-256 digests; do not
  reuse packages built before the performance changes.
- Smoke-test all four packages, including automatic audio and subtitle batch
  completion, linked tasks and Save & Next/Skip. Check the saved timestamps.
  Bottles/Wine testing is useful but not equivalent to native Windows testing.
- Review the bundled dependency licenses, notices, exact corresponding source
  and redistribution requirements for all four packages. The GitHub source
  archive contains this project, not necessarily the full corresponding source
  of bundled third-party libraries. Supply the required notices, source and
  build instructions with the release. See https://ffmpeg.org/legal.html.
- Review the security implications of shipping the legacy FFmpeg and Sphinx
  libraries and document remaining limitations. The draft is not a security or
  license compliance certification.
- Review `packaging/release-notes/0.1.0.md` and publish manually only after the
  checks above. Do not move an already published tag to a different commit.

The versioned release notes are used automatically for a matching tag.
