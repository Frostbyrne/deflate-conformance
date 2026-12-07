#!/usr/bin/env bash
# Builds the stb / vurtun harnesses. Run from inside harness/stb/.
set -euo pipefail
cd "$(dirname "$0")"
STB_SHA=6b5799bae8a1fe3792691ef4b72ae26434c3e799     # nothings/stb
VURTUN_SHA=5a3f3aba052e63ffae8eb0214c6bb8ffffedea3c  # vurtun/lib
mkdir -p vendor bin
fetch() { # url dest
  if [ ! -s "$2" ]; then curl -fsSL "$1" -o "$2.tmp" && mv "$2.tmp" "$2"; fi
}
fetch "https://raw.githubusercontent.com/nothings/stb/$STB_SHA/stb_image.h" vendor/stb_image.h
fetch "https://raw.githubusercontent.com/nothings/stb/$STB_SHA/stb_image_write.h" vendor/stb_image_write.h
fetch "https://raw.githubusercontent.com/vurtun/lib/$VURTUN_SHA/sinfl.h" vendor/sinfl.h
fetch "https://raw.githubusercontent.com/vurtun/lib/$VURTUN_SHA/sdefl.h" vendor/sdefl.h
# content pins (sha256 of the files at the commits above)
sha256sum -c --quiet - <<'SUMS'
dfc2aadda6295f67f677587773f25e5bf8c8ad427ed0db7c518525c91e72e020  vendor/stb_image.h
5d89edc8bffd848f3e138b2a1dbec67aadbed591894bde16ade7c83dc233af9b  vendor/stb_image_write.h
9b6df4cc1d9d21fd3ea4012be9d708d9d79153790d6f85408544ac0cc94d1a32  vendor/sinfl.h
3efed2f1a88987061aeb96dc9250fb140876de7955d7662c2f8fe668ef4152db  vendor/sdefl.h
SUMS
CC=${CC:-cc}
CFLAGS="-O2 -g -std=c99 -Ivendor -Wall -Wno-unused-function"
nice -n 19 taskset -c 0 $CC $CFLAGS -o bin/stb_harness stb_harness.c -lm
nice -n 19 taskset -c 0 $CC $CFLAGS -o bin/vurtun_harness vurtun_harness.c
