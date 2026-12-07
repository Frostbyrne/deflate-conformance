#!/usr/bin/env bash
# Fetches lodepng, tinf and uzlib at pinned commits into vendor/ and builds bin/*.
set -euo pipefail
cd "$(dirname "$0")"
LODEPNG_SHA=079d5f920f602d306fef17e3edeb5810d82c9e55
TINF_SHA=57ffa1f1d5e3dde19011b2127bd26d01689b694b
UZLIB_SHA=6d60d651a4499a64f2e5b21b4cc08d98cb84b5c1
fetch() { # dir url sha
  if [ ! -d "vendor/$1/.git" ]; then git clone -q "$2" "vendor/$1"; fi
  git -C "vendor/$1" fetch -q origin "$3" 2>/dev/null || true
  git -C "vendor/$1" checkout -q --detach "$3"
  test "$(git -C "vendor/$1" rev-parse HEAD)" = "$3"
}
mkdir -p vendor bin
fetch lodepng https://github.com/lvandeve/lodepng "$LODEPNG_SHA"
fetch tinf    https://github.com/jibsen/tinf     "$TINF_SHA"
fetch uzlib   https://github.com/pfalcon/uzlib   "$UZLIB_SHA"
CC=${CC:-cc}
CFLAGS="-O2 -g -std=c99 -D_DEFAULT_SOURCE"
nice -n 19 $CC $CFLAGS -DLODEPNG_NO_COMPILE_PNG -DLODEPNG_NO_COMPILE_DISK -DLODEPNG_NO_COMPILE_CPP \
  -Ivendor/lodepng -x c vendor/lodepng/lodepng.cpp -x none lodepng_harness.c -o bin/lodepng_harness
nice -n 19 $CC $CFLAGS -Ivendor/tinf/src tinf_harness.c vendor/tinf/src/*.c -o bin/tinf_harness
nice -n 19 $CC $CFLAGS -Ivendor/uzlib/src uzlib_harness.c \
  $(ls vendor/uzlib/src/*.c) -o bin/uzlib_harness
echo built
