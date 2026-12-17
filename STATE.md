# Session state (for resume): 2026-12-10

## Published
- Repo: https://github.com/Frostbyrne/deflate-conformance (public, MIT, CITATION.cff, topics)
- Release: v1.0.0 https://github.com/Frostbyrne/deflate-conformance/releases/tag/v1.0.0
- Pages: https://frostbyrne.github.io/deflate-conformance/ (from /docs)
- Matrix: results/MATRIX.md (37 impls; 18,000 fuzz streams CI seeds 100000-117999; 195,840 round-trip streams from 2 of 5 shards)

## Confirmed findings (findings/, patches/)
tiny-inflate (patch), zune-inflate ×2 (patches 0001, 0002), inflate crate (archived; RustSec draft), lodepng (patch), Zig std (no checksum verification; not fileable: Zig LLM policy), libflate (patch), Wuffs (empty distance code + one-symbol litlen), fdeflate (one-symbol litlen), minor (stb_image_write/sdefl empty input, uzlib).
Duplicates not refiled: sinfl (vurtun/lib #62/#66/#69/#70), miniz 286/287 (#402), fflate #314, .NET #122928/#72726.

## Outreach
Standing approval later relayed; filings done (see OUTREACH.md Log). Outcomes as of 2026-12-10: lodepng#238 FIXED, zune-image#566 MERGED, wuffs#306 FIXED, libflate#95 maintainer considering, fdeflate#92 closed (image-rs org LLM policy). Zig and stb not fileable (AI policy).

## CI rules (shared account)
max-parallel 2, jobs < 30 min, manual dispatch only (`gh workflow run conformance -f seeds_per_shard=1500 -f seed_base=N`). Run 47754709359 complete: all 5 round-trip shards folded in (489,432 streams, 15 kinds). Fuzz: 22,000 streams (CI 18,000 + local 4,000). Released as v1.0.1.

## Rules learned
- Commit author must be 660819+Frostbyrne@users.noreply.github.com (repo-local git config is set; global email is personal).
- Never broad pkill; kill by PID only.
- Local compute: nice -n 19, ≤ 2 cores.

## Possible next steps
- Fold remaining round-trip shards into the matrix (v1.0.1).
- More seeds via manual dispatch (new seed_base) when the Actions pool is free.

- 2026-12-10: orphan round-trip suite (pid 3031351) no longer running; all 5 shards already folded via CI run 47754709359 (v1.0.1). No smoke-test rerun needed.
- 2026-12-11: round-trip smoke rerun (the one killed during the Paseo move): `driver/roundtrip.py --mode random --seed 424242 --count 20 --levels 1,6,9 --max-size 70000`, on the 20 decoders and 14 compressors whose harness binaries are still built (the Rust/flate2-family binaries were cleaned and are regenerable with build.sh). 2,160 streams, 98 decoder disagreements, all in known classes:
  - lodepng: 36, Go's empty final stored block (fixed upstream 95678a9; the harness pins the old release)
  - sinfl: 54, known vurtun/lib #62/#66/#69/#70
  - wuffs: 8, "no Huffman codes", #306 (fixed upstream after alpha.9; pinned)
  No new failure classes.
- 2026-12-17: round-trip smoke rerun on the FULL implementation set. The two Rust harnesses (rust, rust2; 8 implementations) were rebuilt from their pinned Cargo.lock. Same command, seed 424242: 4,080 streams, 160 decoder disagreements, all in documented classes:
  - lodepng: 36 (fixed upstream, harness pinned)
  - sinfl: 83 (vurtun/lib #62/#66/#69/#70)
  - Wuffs: 30 (#305/#306, fixed in v0.4.0-alpha.13, harness pinned at alpha.9)
  - tiny-inflate: 4 (stored block on a byte boundary, #4/#8, PR #15)
  - rs-inflate: 7 (archived inflate crate returns empty output)
  No new failure classes.
