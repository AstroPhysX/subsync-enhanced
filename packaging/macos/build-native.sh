#!/usr/bin/env bash
# Build the same native library ABIs used by the Linux and Windows releases.
set -euo pipefail
: "${MAC_NATIVE_PREFIX:?Set MAC_NATIVE_PREFIX}" "${MACOSX_DEPLOYMENT_TARGET:?Set MACOSX_DEPLOYMENT_TARGET}"
[[ $(uname -s) == Darwin ]] || { echo 'This script requires macOS' >&2; exit 1; }
prefix="$MAC_NATIVE_PREFIX"
work=$(mktemp -d "${RUNNER_TEMP:-/tmp}/subsync-mac-native.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
jobs=$(sysctl -n hw.logicalcpu)
mkdir -p "$prefix/licenses"
export CC=clang CXX=clang++
export PKG_CONFIG_PATH="$prefix/lib/pkgconfig"
export PKG_CONFIG_LIBDIR="$prefix/lib/pkgconfig"
export CFLAGS="-O2 -mmacosx-version-min=$MACOSX_DEPLOYMENT_TARGET"
export LDFLAGS="-mmacosx-version-min=$MACOSX_DEPLOYMENT_TARGET"

cd "$work"
git clone --depth 1 --branch n4.4.4 https://github.com/FFmpeg/FFmpeg.git ffmpeg
cd ffmpeg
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
# macOS provides libiconv in its system SDK; no Homebrew dependency needed.
clang "-mmacosx-version-min=$MACOSX_DEPLOYMENT_TARGET" iconv-link-test.c -liconv -o iconv-link-test
./iconv-link-test
rm -f iconv-link-test.c iconv-link-test
./configure --prefix="$prefix" --enable-shared --disable-static \
    --disable-programs --disable-doc --disable-debug --disable-autodetect \
    --disable-x86asm --disable-inline-asm --enable-iconv --cc=clang \
    --extra-cflags="-mmacosx-version-min=$MACOSX_DEPLOYMENT_TARGET" \
    --extra-ldflags="-mmacosx-version-min=$MACOSX_DEPLOYMENT_TARGET" \
    --extra-libs=-liconv \
    || { cat ffbuild/config.log; exit 1; }
grep -Fx '#define CONFIG_ICONV 1' config.h
# Require the system iconv library in the actual shared-library link flags.
grep '^EXTRALIBS=' ffbuild/config.mak | grep -E -- '(^|[=[:space:]])-liconv([[:space:]]|$)'
make -j"$jobs"
make install
cp COPYING.LGPLv2.1 "$prefix/licenses/FFmpeg-LGPL-2.1.txt"

build_sphinx() {
    local name=$1 url=$2 checksum=$3 archive="$work/$1.tar.gz" src="$work/$1"
    curl --fail --location --retry 3 --output "$archive" "$url"
    printf '%s  %s\n' "$checksum" "$archive" | shasum -a 256 -c -
    mkdir -p "$src"
    tar -xzf "$archive" -C "$src" --strip-components=1
    cd "$src"
    # The old GNU platform detection scripts predate Apple Silicon.
    local automake_dir
    automake_dir=$(automake --print-libdir)
    while IFS= read -r -d '' path; do
        cp "$automake_dir/$(basename "$path")" "$path"
    done < <(find . \( -name config.guess -o -name config.sub \) -print0)
    # These releases use pre-C99 declarations. Retain clang's diagnostics,
    # but allow the legacy C source to build on recent SDKs.
    CFLAGS="$CFLAGS -Wno-error=implicit-function-declaration" \
        ./configure --prefix="$prefix" --without-python --disable-static
    make -j"$jobs"
    make install
    if [[ -f LICENSE ]]; then
        cp LICENSE "$prefix/licenses/$name-LICENSE.txt"
    else
        cp COPYING "$prefix/licenses/$name-LICENSE.txt"
    fi
}
build_sphinx sphinxbase \
    'https://deb.debian.org/debian/pool/main/s/sphinxbase/sphinxbase_0.8+5prealpha+1.orig.tar.gz' \
    f72bdb59e50b558bed47cc2105777200d2b246a0f328e913de16a9b22f9a246f
build_sphinx pocketsphinx \
    'https://archive.ubuntu.com/ubuntu/pool/universe/p/pocketsphinx/pocketsphinx_0.8.0+real5prealpha+1.orig.tar.gz' \
    ef5bb5547e2712bdf571f256490ef42a47962033892efd9d7df8eed7fe573ed9
pkg-config --modversion libavcodec pocketsphinx sphinxbase
for name in avdevice avformat avfilter avcodec swresample swscale avutil pocketsphinx sphinxbase; do
    lipo -verify_arch "$(uname -m)" "$prefix/lib/lib$name.dylib"
done
