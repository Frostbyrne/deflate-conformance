#!/usr/bin/env bash
# Builds the framing-layer harnesses. Run from inside harness/framing/.
# Pinned: flate2 =1.1.11 (default miniz_oxide backend), async-compression =0.4.54 (tokio),
#         tokio =1.54.1, github.com/klauspost/pgzip v1.3.0 (03eeed3aa4a25277ac95b5198d174d1d2e6b155f).
# Transitive versions are pinned by rs/Cargo.lock and go/go.sum.
set -euo pipefail
cd "$(dirname "$0")"
HERE="$PWD"
mkdir -p bin vendor

# ---- Rust: vendor crates (per Cargo.lock) into vendor/cargo, build offline ----
cd "$HERE/rs"
nice -n 19 cargo vendor --locked --versioned-dirs "$HERE/vendor/cargo" > "$HERE/vendor/cargo-config.toml"
nice -n 19 cargo build --release --locked --offline -j${JOBS:-1} --config "$HERE/vendor/cargo-config.toml" \
  --target-dir "$HERE/vendor/target"
cp "$HERE/vendor/target/release/framing_harness" "$HERE/bin/framing_harness"

# ---- Go: module cache under vendor/gomod, verified against go.sum ----
cd "$HERE/go"
export GOMODCACHE="$HERE/vendor/gomod" GOFLAGS=-modcacherw GOTOOLCHAIN=local
nice -n 19 go mod download
nice -n 19 go build -p ${JOBS:-1} -mod=readonly -o "$HERE/bin/pgzip_harness" .
echo "built: $(ls "$HERE/bin")"
