# SubSync Enhanced

Automatic subtitle synchronization for movies and TV shows, with an enhanced batch workflow. Based on [SubSync by Michał Szymaniak (sc0ty)](https://github.com/sc0ty/subsync).

SubSync aligns existing subtitles to a movie's audio or another subtitle track. It can correct timing offsets and playback-rate differences. It is not a subtitle generator or a general-purpose translation application.

## Download and install

Download the package for your operating system from [GitHub Releases](https://github.com/AstroPhysX/subsync-enhanced/releases). The first public release targets 64-bit Linux and Windows. macOS builds are in development and are not yet supported release packages.

| Platform | Package | How to use |
| --- | --- | --- |
| Linux (x86-64) | AppImage | Make executable and launch. |
| Linux (x86-64) | Flatpak | Install the downloaded bundle with Flatpak. |
| Windows (x64) | MSI installer | Run the installer; launch from the Start menu. |
| Windows (x64) | Portable EXE | Run from a writable folder; no installer required. |

### Linux AppImage

From the directory containing the downloaded file:

```sh
chmod +x SubSync-Enhanced-0.1.0-linux-x86_64.AppImage
./SubSync-Enhanced-0.1.0-linux-x86_64.AppImage
```

On a host without working FUSE support, the AppImage also supports `--appimage-extract-and-run`.

### Linux Flatpak

Install Flatpak using your distribution's instructions, then configure Flathub if it is not already configured for your user. The bundle uses the GNOME 51 runtime.

```sh
flatpak remote-add --user --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo
flatpak install --user ./SubSync-Enhanced-0.1.0-linux-x86_64.flatpak
flatpak run io.github.subsync_enhanced.SubSync
```

Use `--reinstall` with `flatpak install` if replacing an earlier local build of the same version. This is a standalone bundle, not a listing on Flathub.

### Windows

Open `SubSync-Enhanced-0.1.0-windows-x86_64.msi` to install the application, or run `SubSync-Enhanced-0.1.0-windows-x86_64-portable.exe` directly. The Windows packages are unsigned and may trigger a SmartScreen warning. Verify the download and do not disable operating system security protections. Initial functional testing used Bottles/Wine on Linux; native Windows GUI testing is still needed.

No Python development environment is needed for packaged releases. Speech recognition and dictionary assets may need to be downloaded on first use. Compare the downloads against the published `SHA256SUMS.txt` (on Linux, run `sha256sum -c SHA256SUMS.txt`; on Windows, use PowerShell `Get-FileHash -Algorithm SHA256 <file>`). A checksum verifies integrity against the published file, not publisher identity.

## Quick start

1. Open SubSync and select the subtitle you want to synchronize.
2. Select a movie/audio file or a correctly timed subtitle as the reference.
3. Confirm the languages and output location.
4. Start synchronization and review the saved subtitle in your media player.

## Enhanced batch workflow

- Queue multiple subtitle synchronization jobs and add more while a batch is running.
- Drag files directly into the batch window.
- Monitor the live timing formula, correlation, matching points and elapsed time.
- Use **Save & Next** to save the current result and advance, or **Skip** to advance without saving.
- Drag an earlier task's output into a later task's reference column. The output does not need to exist yet; the actual saved file is used when the dependent task runs.
- Create linked references before adding the input subtitle. The blue drop preview indicates valid destinations.
- Skipping an unsaved parent automatically skips dependent tasks, including chained dependencies.
- Add new tasks after a batch completes and start again without clearing previous results.
- Export and import linked queue configurations (not live synchronization progress).

For example, align subtitle A to a movie, then use the synchronized A as the reference for subtitle B. This allows several subtitle versions to share a common timeline.

## Performance

This release caches existing Unicode lowercase mappings and optimizes repeated candidate-line distance calculations. Once a synchronization has been finalized, audio pipelines discard unneeded recognition word parsing during cleanup, except when word dumps are requested. The original recognition models and matching rules are retained. Speed depends on the media, language, settings and hardware; manually using **Save & Next** is not a comparable full-run benchmark.

## Compatibility and limitations

Synchronization quality depends on the reference, subtitle content and available language assets. Review results before replacing original files. Linked tasks must reference earlier tasks. The upstream asset service is still used; its availability is outside this fork's control. Telugu audio recognition is not included in this release. The application uses legacy native multimedia and recognition dependencies; use trusted media and subtitle files. The Flatpak has host filesystem and network access for the batch workflow.

## Building from source

See [release build instructions](packaging/README.md) for build instructions and the release workflow. The native engine requires compatible FFmpeg, PocketSphinx and SphinxBase development libraries, plus a C++ compiler, Python and wxPython.

## Credits and license

This fork builds on the original [SubSync](https://github.com/sc0ty/subsync) project by Michał Szymaniak and its contributors. The original project is no longer actively maintained ([upstream notice](https://github.com/sc0ty/subsync/issues/197)). This fork focuses on batch usability and desktop packaging.

Licensed under the [GNU General Public License v3](LICENSE). Third-party components retain their own licenses.
