#!/usr/bin/env bash
# Builds the wuffs / isal / zopfli harnesses. Run from inside harness/wuffs/.
# All dependencies are fetched at pinned commit SHAs into vendor/.
set -euo pipefail
cd "$(dirname "$0")"
NICE="nice -n 19"

WUFFS_SHA=3387e19512ba52957f29fa3a357f11360b415b08   # tag v0.4.0-alpha.9
ISAL_SHA=7c3479e0a9dac17f448603ec1ad64c7c625f530c    # tag v2.32.1
ZOPFLI_SHA=bd64b2f0553d4f1ef4e6627647c5d9fc8c71ffc0  # tag zopfli-1.0.3

mkdir -p vendor bin

fetch() { # name url sha
  local d="vendor/$1"
  if [ ! -d "$d/.git" ]; then
    git init -q "$d"
    git -C "$d" remote add origin "$2"
  fi
  if [ "$(git -C "$d" rev-parse -q --verify HEAD 2>/dev/null || true)" != "$3" ]; then
    git -C "$d" fetch -q --depth 1 origin "$3"
    git -C "$d" checkout -q --detach "$3"
  fi
  test "$(git -C "$d" rev-parse HEAD)" = "$3"
}

fetch wuffs  https://github.com/google/wuffs  "$WUFFS_SHA"
fetch isa-l  https://github.com/intel/isa-l   "$ISAL_SHA"
fetch zopfli https://github.com/google/zopfli "$ZOPFLI_SHA"

# ---- ISA-L (static lib via its plain Makefile, 1 job) ----
if [ ! -f vendor/isa-l/bin/isa-l.a ]; then
  (cd vendor/isa-l && $NICE make -j${JOBS:-1} -f Makefile.unx lib)
fi

CFLAGS="-O2 -g -Wall"

# ---- wuffs harness (single-file release library, decode only) ----
$NICE cc $CFLAGS -Ivendor/wuffs/release/c -o bin/wuffs_harness wuffs_harness.c

# ---- isal harness ----
$NICE cc $CFLAGS -Ivendor/isa-l/include -o bin/isal_harness isal_harness.c vendor/isa-l/bin/isa-l.a

# ---- zopfli harness (compile library sources directly; no main) ----
ZSRC="blocksplitter cache deflate gzip_container hash katajainen lz77 squeeze tree util zlib_container zopfli_lib"
$NICE cc $CFLAGS -Ivendor/zopfli/src/zopfli -o bin/zopfli_harness zopfli_harness.c \
  $(for f in $ZSRC; do echo vendor/zopfli/src/zopfli/$f.c; done) -lm

echo "built: $(ls bin)"
