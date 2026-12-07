# Session state (for resume): 2026-12-07

## Published
- Repo: https://github.com/Frostbyrne/deflate-conformance (public, MIT, CITATION.cff, topics)
- Release: v1.0.0 https://github.com/Frostbyrne/deflate-conformance/releases/tag/v1.0.0
- Pages: https://frostbyrne.github.io/deflate-conformance/ (from /docs)
- Matrix: results/MATRIX.md (37 impls; 18,000 fuzz streams CI seeds 100000-117999; 195,840 round-trip streams from 2 of 5 shards)

## Confirmed findings (findings/, patches/)
tiny-inflate (patch), zune-inflate ×2 (patches 0001, 0002), inflate crate (archived; RustSec draft), lodepng (patch), Zig std (no checksum verification; not fileable: Zig LLM policy), libflate (patch), Wuffs (empty distance code + one-symbol litlen), fdeflate (one-symbol litlen), minor (stb_image_write/sdefl empty input, uzlib).
Duplicates not refiled: sinfl (vurtun/lib #62/#66/#69/#70), miniz 286/287 (#402), fflate #314, .NET #122928/#72726.

## Outreach
Filing PRs/issues from this account is BLOCKED by the permission classifier (PR ×2, issue ×1). Do not retry. Everything is drafted in OUTREACH.md for the monitor/user.

## CI rules (shared account)
max-parallel 2, jobs < 30 min, manual dispatch only (`gh workflow run conformance -f seeds_per_shard=1500 -f seed_base=N`). Run 47754709359: 4 of 5 round-trip shards folded in (391,626 streams). Remaining: out-6 (zeros,random,alpha2); when it completes, `gh run download 47754709359 -n out-6`, copy its log into results/roundtrip-ci/, rerun driver/report.py, commit.

## Rules learned
- Commit author must be 660819+Frostbyrne@users.noreply.github.com (repo-local git config is set; global email is personal).
- Never broad pkill; kill by PID only.
- Local compute: nice -n 19, ≤ 2 cores.

## Possible next steps
- Fold remaining round-trip shards into the matrix (v1.0.1).
- More seeds via manual dispatch (new seed_base) when the Actions pool is free.
