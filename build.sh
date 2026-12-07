#!/usr/bin/env bash
# Builds every harness. Needs: cc, cmake, cargo, go, node/npm; optional: dotnet 10, zig 0.15.1.
set -euo pipefail
cd "$(dirname "$0")"
TP=third_party
mkdir -p $TP
fetch() { # name url sha
  if [ ! -d "$TP/$1/.git" ]; then git clone -q "$2" "$TP/$1"; fi
  git -C "$TP/$1" fetch -q --depth 1 origin "$3" 2>/dev/null || true
  git -C "$TP/$1" checkout -q "$3"
}
fetch zlib       https://github.com/madler/zlib.git        a28e8d5acad59823917e4e556a87584a803ac15e
fetch zlib-ng    https://github.com/zlib-ng/zlib-ng.git    0f17ce75ce962703058faee49c8b46a740f0926c
fetch libdeflate https://github.com/ebiggers/libdeflate.git d168ceba9e89e6db03f463dfb0b05e1cf5dd2cf3
fetch miniz      https://github.com/richgel999/miniz.git   347653fb1b4dec254f71cebe3b6ca40fdaeab458

J=${JOBS:-2}
(cd $TP/zlib && { [ -f libz.a ] || { ./configure --static >/dev/null && make -j$J libz.a >/dev/null; }; })
(cd $TP/zlib-ng && cmake -S . -B build -DZLIB_COMPAT=OFF -DBUILD_SHARED_LIBS=OFF -DBUILD_TESTING=OFF -DCMAKE_BUILD_TYPE=Release >/dev/null && cmake --build build -j$J >/dev/null)
(cd $TP/libdeflate && cmake -S . -B build -DLIBDEFLATE_BUILD_SHARED_LIB=OFF -DCMAKE_BUILD_TYPE=Release >/dev/null && cmake --build build -j$J >/dev/null)

make -C harness/c c_harness >/dev/null
cc -O2 -g -I$TP/zlib -I$TP/zlib/contrib/puff -o harness/c/puff_harness harness/c/puff_harness.c $TP/zlib/contrib/puff/puff.c $TP/zlib/libz.a
(cd harness/rust && cargo build -q --release)
(cd harness/rust2 && cargo build -q --release)
(cd harness/go && go build -o go_harness .)
(cd harness/js && npm ci --silent)
(cd harness/js2 && npm ci --silent)
if command -v dotnet >/dev/null; then (cd harness/dotnet && dotnet publish -c Release -o out -v q >/dev/null); else echo "skip dotnet"; fi
if command -v zig >/dev/null; then (cd harness/zig && zig build-exe -O ReleaseSafe -mcpu=baseline main.zig -femit-bin=zig_harness); else echo "skip zig"; fi
for b in harness/*/build.sh; do [ -f "$b" ] || continue; if (cd "$(dirname "$b")" && bash ./build.sh); then echo "built $b"; else echo "::warning::plugin build failed: $b"; fi; done
echo "build ok"
