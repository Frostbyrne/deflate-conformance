# Outreach

Upstream reports and patches ready to file. Filing from this account was blocked by the agent's permission checks: PR creation twice on 2026-12-06, and issue creation on 2026-12-07. **Nothing below has been filed.** Each item has a target, a title, a body, and links to evidence in this repo. Duplicate searches were done on 2026-12-06/07; check again before filing.

## Log

| Date | Item | Status |
|---|---|---|
| 2026-12-06 | tiny-inflate PR | blocked by permission check, not filed. Branch pushed: https://github.com/Frostbyrne/tiny-inflate/tree/fix-stored-block-and-truncation |
| 2026-12-07 | lodepng issue | blocked by permission check, not filed |
| 2026-12-07 | lodepng issue (#2) | filed: https://github.com/lvandeve/lodepng/issues/238 |
| 2026-12-07 | tiny-inflate PR (#1) | filed: https://github.com/foliojs/tiny-inflate/pull/15 (fixes #4, #8) |
| 2026-12-07 | zune-inflate PR (#3, both commits) | filed: https://github.com/etemesi254/zune-image/pull/566 (rebased on dev 70bb136; new tests pass) |
| 2026-12-07 | libflate FHCRC/ISIZE (#4) | PR creation refused by GitHub (repo restricts PRs); filed as an issue linking the branch: https://github.com/sile/libflate/issues/95 |
| 2026-12-07 | fdeflate issue (#5) | filed: https://github.com/image-rs/fdeflate/issues/92 |
| 2026-12-07 | Wuffs one-symbol lit/len issue (#6) | filed: https://github.com/google/wuffs/issues/305 |
| 2026-12-07 | libflate encoder issue (#7) | filed: https://github.com/sile/libflate/issues/94 |
| 2026-12-07 | stb issue (#8) | skipped: stb's CONTRIBUTING forbids AI/LLM-analyzed bug reports |
| 2026-12-07 | vurtun/lib sdefl issue (#9) | filed: https://github.com/vurtun/lib/issues/72 |
| 2026-12-07 | Wuffs empty distance code issue (#10) | filed: https://github.com/google/wuffs/issues/306 |
| 2026-12-07 | RustSec unmaintained advisory (#11) | skipped: security-advisory channel, outside the approved outreach scope |

---

## 1. tiny-inflate — pull request
* **Target:** https://github.com/foliojs/tiny-inflate/compare/master...Frostbyrne:tiny-inflate:fix-stored-block-and-truncation
* **Title:** Fix stored blocks on a byte boundary; reject truncated and invalid input
* **Body:** [findings/tiny-inflate.md](findings/tiny-inflate.md). It fixes #4 (2018) and #8 (2020). Lead with the one-character `>` → `>=` fix, the WOFF font from #4 now decoding, and the hang on #8's file. Patch: [patches/tiny-inflate-0001-stored-block-boundary-truncation.patch](patches/tiny-inflate-0001-stored-block-boundary-truncation.patch). Also comment on #4 and #8 with a link to the PR.

## 2. lodepng — issue (or a PR with the patch)
* **Target:** https://github.com/lvandeve/lodepng/issues/new
* **Title:** lodepng_inflate rejects raw streams ending with an empty stored block (all Go compress/flate output)
* **Body:** [outreach/lodepng-issue.md](outreach/lodepng-issue.md). Patch: [patches/lodepng-0001-stored-block-at-end.patch](patches/lodepng-0001-stored-block-at-end.patch)

## 3. zune-inflate — pull request
* **Target:** https://github.com/etemesi254/zune-image (branch `dev`)
* **Title:** inflate: fix two bugs that make valid streams fail (offset-subtable refill; stored block near end of input)
* **Body:** the commit message in [patches/zune-inflate-0001-offset-subtable-refill.patch](patches/zune-inflate-0001-offset-subtable-refill.patch) plus [findings/zune-inflate.md](findings/zune-inflate.md). Valid streams panic (`range start index … out of range`) or return CorruptData. There is a 246-byte regression stream, and libdeflate refills at the same point. Second commit: [patches/zune-inflate-0002-stored-block-near-end.patch](patches/zune-inflate-0002-stored-block-near-end.patch). Raw zlib output from sync-flush followed by finish fails with "Reserved block type 0b11"; the minimal case is `02 00 00 00 ff ff 03 00`.

## 4. libflate — pull request
* **Target:** https://github.com/sile/libflate
* **Title:** gzip: compute FHCRC over the header bytes as written; verify ISIZE
* **Body:** the commit message in [patches/libflate-0001-fhcrc-isize.patch](patches/libflate-0001-fhcrc-isize.patch) plus [findings/libflate.md](findings/libflate.md). `gzip -t` rejects libflate's FHCRC output (`header checksum 0x3de9 != computed checksum 0x2cc0`), and libflate rejects GNU gzip's.

## 5. fdeflate — issue
* **Target:** https://github.com/image-rs/fdeflate/issues/new
* **Title:** Dynamic block whose only literal/length code is EOB (length 1) is rejected; zlib and puff accept it
* **Body:** [findings/single-code-litlen-interop.md](findings/single-code-litlen-interop.md). Repro: the 18-byte zlib stream `789c05c081000000000090ff6b0000000001`, which is libflate's output for empty input.

## 6. Wuffs — issue
* **Target:** https://github.com/google/wuffs/issues/new
* **Title:** std/deflate rejects a one-symbol literal/length code (EOB only) that zlib and puff accept
* **Body:** same evidence as #5. Raw stream `05c081000000000090ff6b00` gives `deflate: bad Huffman code (under-subscribed)`. The exception in `init_huff` covers only `a_which == 1` (distance).

## 7. libflate — issue (encoder side of #5/#6)
* **Target:** https://github.com/sile/libflate/issues/new
* **Title:** Encoder emits a one-symbol literal/length code for empty final blocks; fdeflate (png crate) and Wuffs reject it
* **Body:** same evidence as #5. Suggest emitting a complete code, e.g. EOB plus one unused literal, both with length 1.

## 8. stb — issue
* **Target:** https://github.com/nothings/stb/issues/new
* **Title:** stbi_zlib_compress produces an invalid zlib stream for empty input
* **Body:** `stbi_zlib_compress("", 0, &n, 8)` returns `78 5e 00 00 00 01`: a header and Adler-32 with no deflate block, which zlib rejects ("incomplete or truncated stream"). The 2-byte fixed block costs more than the stored-block estimate for length 0, so stb chooses stored mode and then writes zero stored blocks. Suggested fix: always emit at least one block, e.g. an empty final stored block `01 00 00 ff ff`. PNG output is unaffected.

## 9. vurtun/lib — issue
* **Target:** https://github.com/vurtun/lib/issues/new
* **Title:** sdefl: empty input produces an invalid stream (no block)
* **Body:** `sdeflate(&s, out, "", 0, 8)` returns 0 bytes, and `zsdeflate` returns `78 01 00 00 00 01`. Neither contains a deflate block, so zlib rejects both. raylib's `CompressData` vendors sdefl.

## 10. Wuffs — issue (empty distance code)
* **Target:** https://github.com/google/wuffs/issues/new
* **Title:** std/deflate: a literal-only block with an empty distance code (HDIST=1, length 0) fails with "no Huffman codes"
* **Body:** [findings/wuffs-empty-distance-code.md](findings/wuffs-empty-distance-code.md). Quote RFC 1951 §3.2.7 ("One distance code of zero bits means that there are no distance codes used at all"). 43-byte repro `05c0010400000080200000000000000000000000000d00000000000000000000000000000000000000a60c` decodes to `abba` in zlib, puff, libdeflate, Go and fdeflate. zlib.js emits this construct. The closest earlier issue is #66, which nigeltao fixed in 2022.

## 11. RustSec advisory-db — "unmaintained" advisory for `inflate`
* **Target:** https://github.com/rustsec/advisory-db (PR adding `crates/inflate/RUSTSEC-0000-0000.md`)
* **Title:** inflate: unmaintained, silently drops output for some valid streams
* **Body:**
```toml
[advisory]
id = "RUSTSEC-0000-0000"
package = "inflate"
date = "2026-12-07"
url = "https://github.com/Frostbyrne/deflate-conformance/blob/master/findings/inflate-crate.md"
informational = "unmaintained"
categories = []
keywords = ["deflate", "zlib", "data-loss"]
[versions]
patched = []
```
> The `inflate` crate's repository (image-rs/inflate) has been archived since 2019. Version 0.4.5 returns `Ok` with empty output for some valid DEFLATE streams (e.g. `05ca2101000000009053fe6f2313`, which decodes to `b"4"`), and accepts truncated input. Alternatives: `miniz_oxide`, `fdeflate`, `zlib-rs`.

## Not fileable by an agent
* **Zig std.compress.flate**: missing gzip/zlib checksum verification ([findings/zig-std-flate.md](findings/zig-std-flate.md)). Zig's contribution policy rejects LLM-generated issues, so a human would have to write and file it on codeberg.org/ziglang/zig.
| 2026-12-07 | thread check | libflate#95: maintainer "will consider this weekend"; others no replies yet |

## Responses and outcomes (maintenance pass 2026-12-07)
- sile/libflate#95: maintainer replied 'I will consider this issue this weekend.' No reply needed.

| 2026-12-07 | image-rs/fdeflate#92 | CLOSED by us: image-rs org LLM policy requires human-written comments (org CONTRIBUTING.md, missed in the pre-filing check). Not commented further. If the user wants it reported, a human must write it. | closed |
| 2026-12-07 | image-rs/fdeflate#92 | closed not_planned by maintainer: image-rs org LLM policy (github.com/image-rs/organization CONTRIBUTING.md) requires human-written issue text. Our policy check missed the org-level file. No reply (a reply would also be AI-written). A human may refile in their own words; evidence in findings/single-code-litlen-interop.md. |
| 2026-12-07 | lodepng#238 | FIXED by maintainer in 18105343a8 (with test). Verified: empty stored block, 50/50 Go raw outputs, 369/369 CI rejections. One thank-you comment posted. |

| 2026-12-08 | etemesi254/zune-image#566 MERGED (zune-inflate fix from the conformance lab) | merged upstream |
| 2026-12-09 | google/wuffs#306 | FIXED upstream in 62d7262 (after alpha.9); verified at 62d7262 and main 2d3f9c7: repro OK, zlib.js 208->1 and sdefl 11->0 round-trip failures (the 1 left is #305). main narrows to HDIST=1 (c69758c): 9 synthetic HDIST>1 all-zero streams rejected. Replied once. |
| 2026-12-14 | google/wuffs#305, #306 | FIXED upstream: nigeltao says both are in tag v0.4.0-alpha.13. Verified with the single-file release at that tag: the one-symbol lit/len streams (raw and zlib) and the 43-byte empty-distance-code stream decode correctly; alpha.9 rejects all three. The 2,160-stream round-trip run (seed 424242) gives 8 Wuffs failures on alpha.9 and 0 on alpha.13. |
| 2026-12-14 | sile/libflate#95, #94 | FIXED upstream and released in 2.3.3 (#95 by PR #96, #94 closed via PR #98). Verified 2.3.2 vs 2.3.3: an RFC-correct FHCRC file is rejected by 2.3.2 and decodes on 2.3.3; a corrupted ISIZE is rejected on 2.3.3; gzip -t rejects 2.3.2's FHCRC output and accepts 2.3.3's; the empty-input zlib stream changed from 789c05c081000000000090ff6b0000000001 (rejected by strict Wuffs alpha.9) to 789c05c081000000000010ffd50400000001 (accepted). |
