"""Round-trip suite.

For every compressor x format x level x input:
  1. compress with the implementation under test;
  2. the reference (madler zlib) must decompress it back to the exact input;
  3. every other decompressor must also return the exact input (the stream is valid).

Any failure is a finding:
  COMPRESSOR  - reference zlib cannot reproduce the input  -> data loss in that compressor
  DECOMPRESSOR - zlib reproduces it but another decoder fails or returns different bytes
"""
import argparse
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from impls import IMPLS, OK, UNSUP, FMT_NAMES, all_runners, ROOT  # noqa: E402
import inputs  # noqa: E402

FIND_DIR = os.path.join(ROOT, "results", "roundtrip")


def save_case(kind, impl, fmt, level, label, data, stream, detail):
    os.makedirs(FIND_DIR, exist_ok=True)
    h = hashlib.sha1(stream).hexdigest()[:12]
    base = os.path.join(FIND_DIR, f"{kind}-{impl}-{FMT_NAMES[fmt]}-L{level}-{h}")
    with open(base + ".in", "wb") as f:
        f.write(data)
    with open(base + ".stream", "wb") as f:
        f.write(stream)
    with open(base + ".json", "w") as f:
        json.dump({"kind": kind, "impl": impl, "fmt": FMT_NAMES[fmt], "level": level,
                   "input": label, "detail": detail}, f, indent=1)


def run(cases, compressors, decompressors, levels, fmts, log=print):
    runners = all_runners(sorted(set(compressors) | set(decompressors) | {"zlib"}))
    ref = runners["zlib"]
    stats = {"streams": 0, "findings": 0}
    seen = set()
    for label, data in cases:
        for c in compressors:
            for fmt in fmts:
                for level in levels:
                    st, stream = runners[c].compress(fmt, level, data)
                    if st == UNSUP:
                        break  # format unsupported: skip all levels
                    if st != OK:
                        stats["findings"] += 1
                        log(f"COMPRESS-FAIL {c} {FMT_NAMES[fmt]} L{level} {label}: {st} {stream[:80]!r}")
                        save_case("compressfail", c, fmt, level, label, data, stream, st)
                        continue
                    stats["streams"] += 1
                    rst, rout = ref.decompress(fmt, stream)
                    if rst != OK or rout != data:
                        stats["findings"] += 1
                        detail = f"zlib: {rst} {rout[:120]!r}" if rst != OK else f"zlib output differs (len {len(rout)} vs {len(data)})"
                        log(f"COMPRESSOR {c} {FMT_NAMES[fmt]} L{level} {label}: {detail}")
                        save_case("compressor", c, fmt, level, label, data, stream, detail)
                        continue
                    key = hashlib.sha1(stream).digest()
                    if key in seen:
                        continue
                    seen.add(key)
                    for d in decompressors:
                        if d == "zlib":
                            continue
                        dst, dout = runners[d].decompress(fmt, stream)
                        if dst == UNSUP:
                            continue
                        if dst != OK or dout != data:
                            stats["findings"] += 1
                            detail = (f"{d}: {dst} {dout[:160]!r}" if dst != OK
                                      else f"{d} output differs (len {len(dout)} vs {len(data)})")
                            log(f"DECOMPRESSOR {d} on {c} {FMT_NAMES[fmt]} L{level} {label}: {detail}")
                            save_case(f"decompressor_{d}", c, fmt, level, label, data, stream, detail)
    for r in runners.values():
        r.close()
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["boundary", "random"], default="boundary")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--count", type=int, default=200)
    ap.add_argument("--compressors", default=",".join(IMPLS))
    ap.add_argument("--decompressors", default=",".join(IMPLS))
    ap.add_argument("--levels", default="0,1,2,3,4,5,6,7,8,9")
    ap.add_argument("--fmts", default="0,1,2")
    ap.add_argument("--kinds", default=None)
    ap.add_argument("--max-size", type=int, default=300_000)
    a = ap.parse_args()
    if a.mode == "boundary":
        cases = inputs.corpus(a.seed, kinds=a.kinds.split(",") if a.kinds else None)
    else:
        cases = inputs.random_inputs(a.seed, a.count, a.max_size)
    stats = run(cases, a.compressors.split(","), a.decompressors.split(","),
                [int(x) for x in a.levels.split(",")], [int(x) for x in a.fmts.split(",")],
                log=lambda s: print(s, flush=True))
    print(json.dumps(stats))


if __name__ == "__main__":
    main()
