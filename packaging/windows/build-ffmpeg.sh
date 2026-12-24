#!/usr/bin/env bash
# Compile the same FFmpeg ABI as the tested Linux packages, with MSVC x64.
set -euo pipefail
: "${FFMPEG_DIR:?Set FFMPEG_DIR}" "${RUNNER_TEMP:?Set RUNNER_TEMP}" "${ICONV_DIR:?Set ICONV_DIR}"
# MSYS supplies a POSIX link utility; FFmpeg needs the Visual Studio linker.
export PATH="$(dirname "$(command -v cl.exe)"):$PATH"
command -v cl.exe
command -v link.exe
work="$(cygpath -u "$RUNNER_TEMP")/subsync-ffmpeg-source"
prefix="$(cygpath -u "$FFMPEG_DIR")"
iconv_prefix="$(cygpath -u "$ICONV_DIR")"
# Use the actual MSVC import library, not a GNU -L search path (link.exe
# rejected that flag). An explicit absolute path also avoids guessing its name.
test -f "$iconv_prefix/include/iconv.h"
iconv_import="$iconv_prefix/lib/iconv.lib"
if [[ -f "$iconv_prefix/lib/libiconv.lib" ]]; then
    iconv_import="$iconv_prefix/lib/libiconv.lib"
fi
test -s "$iconv_import"
iconv_lib=$(cygpath -m "$iconv_import")
iconv_include=$(cygpath -m "$iconv_prefix/include")
mkdir -p "$prefix"
git -c core.autocrlf=false clone --depth 1 --branch n4.4.4 https://github.com/FFmpeg/FFmpeg.git "$work"
cd "$work"
# The tag's commit is also the one used in our successful Flatpak build.
test "$(git rev-parse --short=7 HEAD)" = 71fb613
# Link all three symbols before spending time compiling FFmpeg. Unlike
# configure's feature probe, these calls cannot be optimized away.
cat > iconv-link-test.c <<'EOF'
#include <iconv.h>
int main(void) {
    iconv_t cd = iconv_open("UTF-8", "WINDOWS-1252");
    if (cd == (iconv_t)-1) return 1;
    iconv(cd, 0, 0, 0, 0);
    return iconv_close(cd);
}
EOF
cl.exe -nologo "-I$iconv_include" -Feiconv-link-test.exe iconv-link-test.c "$iconv_lib"
rm -f iconv-link-test.c iconv-link-test.obj iconv-link-test.exe
# Avoid the incompatible legacy assembly path encountered on Linux. Keep
# all built-in formats/codecs; external libraries are not auto-detected.
./configure --toolchain=msvc --arch=x86_64 --prefix="$prefix" \
    --enable-shared --disable-static --disable-programs --disable-doc \
    --disable-debug --disable-x86asm --disable-inline-asm --disable-autodetect \
    --enable-iconv --extra-cflags="-I$iconv_include" \
    --extra-libs="$iconv_lib" \
    || { cat ffbuild/config.log; exit 1; }
# Explicitly fail if configure did not enable the feature.
grep -Fx '#define CONFIG_ICONV 1' config.h
# FFmpeg 4.4's --disable-autodetect takes the libc_iconv probe path.
# Verify our explicit dependency survived configure into the shared-library rules.
grep '^EXTRALIBS=' ffbuild/config.mak | grep -F -- "$iconv_lib"
make -j"$(nproc)"
make install
# Keep the converter DLL(s) in the existing PyInstaller DLL collection.
cp "$iconv_prefix"/bin/*.dll "$prefix/bin/"
mkdir -p "$prefix/licenses"
cp COPYING.LGPLv2.1 "$prefix/licenses/FFmpeg-LGPL-2.1.txt"
cp "$iconv_prefix/share/libiconv/copyright" "$prefix/licenses/libiconv-copyright.txt"
# MSVC import libraries can be installed beside the DLLs, depending on the
# FFmpeg build configuration. Normalize them to the layout setup.py expects.
for name in avdevice avformat avfilter avcodec swresample swscale avutil; do
    if [[ ! -f "$prefix/lib/$name.lib" && -f "$prefix/bin/$name.lib" ]]; then
        cp "$prefix/bin/$name.lib" "$prefix/lib/$name.lib"
    fi
    test -s "$prefix/lib/$name.lib"
    compgen -G "$prefix/bin/$name-*.dll" > /dev/null
    test -d "$prefix/include/lib$name"
done
