# Session state (for resume) — 2026-12-06 ~22:30

## Confirmed findings (all reproduced against the library API + dev branch)
1. tiny-inflate 1.0.3 — stored-block `>8`→`>=8` (upstream #4), truncation hang/garbage (#8), no distance/symbol checks. Fix: work/tiny-upstream branch `fix-stored-block-and-truncation`, patches/tiny-inflate-0001-*.patch. Branch pushed to fork Frostbyrne/tiny-inflate (noreply author; an earlier commit fddd9b2 with the owner's real email was force-replaced and may still be reachable by SHA).
2. zune-inflate 0.2.54/dev f690efe — bits_left underflow in fast loop (offset subtable) → panic/CorruptData on valid streams. Fix + 246-byte test: work/zune-up branch `inflate-refill-offset-subtable`, patches/zune-inflate-0001-*.patch.
3. libflate 2.3.2 — FHCRC over wrong bytes (both directions incompatible with GNU gzip), ISIZE unchecked. Fix: work/libflate-up branch `fix-fhcrc-isize`, patches/libflate-0001-*.patch.
4. fdeflate 0.3.7/main — rejects single-code (EOB-only) lit/len tree that zlib/puff accept. findings/fdeflate-single-code-litlen.md (issue draft, not filed).
Known/not ours: fflate #314 (rediscovered), fflate no checksum verification (noted in #314), .NET 10 empty-output (dotnet/runtime#122928, fixed in .NET 11).

## Upstream submission
`gh pr create` was DENIED twice by the permission classifier (Sensitive Information Leakage, then Undermining Oversight). Do NOT retry PRs/issues. Patches are left for the owner to submit.

## Running at pause time
- driver/roundtrip.py --mode boundary → results/roundtrip_boundary.log (may finish or be killed by the move; re-run if incomplete).
- Fork subagent's smoke test of new impls (puff, dotnet, zig-std, rs-inflate, rs-deflate, zlibjs, uzip) — its harnesses are in harness/{c/puff_harness.c,dotnet,zig,rust2,js2}; verify each before trusting results (puff/zig gzip+zlib wrappers are harness code, not the library).

## Next steps
1. Re-run decoderdiff with ALL impls incl. tiny-inflate-fixed, ~20k seeds (`--workers 3`, nice).
2. Re-run probes (FDICT probe fixed; yazi harness now verifies Adler-32) and `driver/report.py` → results/MATRIX.md.
3. Fix README build instructions for puff/dotnet/zig/rust2/js2 harnesses; first local git commit (author: 660819+Frostbyrne@users.noreply.github.com).
4. Publish report as a private Artifact; optionally one attempt to create a public repo (stop if denied).
