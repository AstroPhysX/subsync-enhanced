# Linux release build (candidate)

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

Test the AppImage on a clean Linux system. Ubuntu 22.04 is the build baseline, not a guarantee of compatibility with older distributions. GTK and graphics integration may require host libraries. Verify native dependency resolution, both synchronization modes, assets, linked tasks and drag-and-drop. Do not publish until these pass and bundled dependency licenses and corresponding-source obligations have been reviewed. Flatpak and Windows packaging are separate subsequent steps.
