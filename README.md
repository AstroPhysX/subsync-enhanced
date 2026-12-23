# SubSync Enhanced

Automatic subtitle synchronization for movies and TV shows, with an enhanced batch workflow. Based on [SubSync by Michał Szymaniak (sc0ty)](https://github.com/sc0ty/subsync).

SubSync aligns existing subtitles to a movie's audio or another subtitle track. It can correct timing offsets and playback-rate differences. It is not a subtitle generator or a general-purpose translation application.

## Download and install

Open the **Releases** section of this repository. Packages are being prepared; use the instructions below when the corresponding release asset is available.

| Platform | Package | How to use |
| --- | --- | --- |
| Linux (x86-64) | AppImage | Make executable and open it. |
| Linux (x86-64) | Flatpak (planned) | Install the downloaded bundle with Flatpak. |
| Windows (x64) | Installer EXE (planned) | Run the installer. |

For an AppImage, right-click the downloaded file, open Properties and allow execution, or run:

```sh
chmod +x SubSync-Enhanced-*.AppImage
./SubSync-Enhanced-*.AppImage
```

Use these commands in a directory containing only one matching AppImage. No Python development environment is needed for packaged releases. Speech recognition and dictionary assets may need to be downloaded on first use.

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

## Compatibility and limitations

Synchronization quality depends on the reference, subtitle content and available language assets. Review results before replacing original files. Linked tasks must reference earlier tasks. The upstream asset service is still used; its availability is outside this fork's control.

## Building from source

See [release build instructions](packaging/README.md) for the Linux packaging workflow. The native engine requires compatible FFmpeg, PocketSphinx and SphinxBase development libraries, plus a C++ compiler, Python and wxPython.

## Credits and license

This fork builds on the original [SubSync](https://github.com/sc0ty/subsync) project by Michał Szymaniak and its contributors. The original project is no longer actively maintained ([upstream notice](https://github.com/sc0ty/subsync/issues/197)). This fork focuses on batch usability and desktop packaging.

Licensed under the [GNU General Public License v3](LICENSE). Third-party components retain their own licenses.
