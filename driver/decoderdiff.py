"""Differential decoder fuzzing against madler zlib.

Every generated stream is decoded by every implementation; each result is
compared with zlib's verdict and output.

Categories (per implementation):
  CORRUPT      zlib ok, impl ok, output differs            (silent data corruption)
  REJECT       zlib ok, impl error                         (rejects a stream zlib accepts)
  ACCEPT       zlib error, impl ok                         (accepts a stream zlib rejects)
  CRASH/TIMEOUT/PANIC                                       (always a bug)
"""
import argparse
import hashlib
import json
import multiprocessing as mp
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from impls import IMPLS, OK, ERR, UNSUP, CRASH, TIMEOUT, FMT_NAMES, all_runners, ROOT  # noqa: E402
import streamgen  # noqa: E402
import pyinflate  # noqa: E402

OUT = os.path.join(ROOT, "results", "decoderdiff")


def classify(ref, res):
    rst, rout = ref
    st, out = res
    if st == UNSUP:
        return None
    if st == CRASH:
        return "CRASH"
    if st == TIMEOUT:
        return "TIMEOUT"
    if st == ERR and out.startswith(b"panic"):
        return "PANIC"
    if st == ERR and out.startswith(b"limit"):
        return None
    if rst == OK and st == OK:
        return None if out == rout else "CORRUPT"
    if rst == OK and st == ERR:
        return "REJECT"
    if rst == ERR and st == OK:
        return "ACCEPT"
    return None


def worker(args):
    wid, seeds, impls = args
    runners = all_runners(impls, timeout=3.0)
    findings = []
    gen_issues = 0
    for seed in seeds:
        case = streamgen.gen_case(seed)
        rng = random.Random(f"wrap{seed}")
        fmt = rng.choice([0, 0, 1, 2])
        tweaks = list(case["tweaks"])
        data = streamgen.wrap(fmt, case["raw"], case["expected"], rng, tweaks)
        ref = runners["zlib"].decompress(fmt, data)
        clean = not case["violations"] and not tweaks
        if clean and (ref[0] != OK or ref[1] != case["expected"]):
            gen_issues += 1
            continue  # generator produced something unexpected; skip
        if ref[0] == ERR and ref[1].startswith(b"limit"):
            continue
        for name in impls:
            if name == "zlib":
                continue
            res = runners[name].decompress(fmt, data)
            cat = classify(ref, res)
            if cat:
                findings.append({
                    "seed": seed, "fmt": FMT_NAMES[fmt], "impl": name, "cat": cat,
                    "violations": case["violations"], "tweaks": tweaks,
                    "zlib": ref[0] if ref[0] == OK else ref[1][:100].decode("latin1"),
                    "impl_result": res[0] if res[0] == OK else res[1][:100].decode("latin1"),
                    "len_zlib": len(ref[1]) if ref[0] == OK else None,
                    "len_impl": len(res[1]) if res[0] == OK else None,
                    "data": data.hex() if len(data) < 4096 else None,
                })
    for r in runners.values():
        r.close()
    return findings, gen_issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--count", type=int, default=2000)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--impls", default=",".join(IMPLS))
    ap.add_argument("--tag", default="run")
    a = ap.parse_args()
    impls = a.impls.split(",")
    if "zlib" not in impls:
        impls = ["zlib"] + impls
    seeds = list(range(a.start, a.start + a.count))
    chunk = 100
    jobs = [(i, seeds[k:k + chunk], impls) for i, k in enumerate(range(0, len(seeds), chunk))]
    t0 = time.time()
    allf = []
    gi = 0
    with mp.Pool(a.workers) as pool:
        for f, g in pool.imap_unordered(worker, jobs):
            allf += f
            gi += g
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"{a.tag}-{a.start}-{a.count}.jsonl")
    with open(path, "w") as fh:
        for f in allf:
            fh.write(json.dumps(f) + "\n")
    # summary by (impl, cat, violation/tweak kind)
    summary = {}
    for f in allf:
        tag = ",".join(sorted(set(v.split("-")[0] if v.startswith(("truncate", "bitflip")) else v
                                   for v in f["violations"] + f["tweaks"]))) or "clean"
        key = (f["impl"], f["cat"], tag)
        summary[key] = summary.get(key, 0) + 1
    for k in sorted(summary):
        print(f"{summary[k]:6d}  {k[0]:13s} {k[1]:8s} {k[2]}")
    print(f"generator-mismatches={gi} findings={len(allf)} time={time.time() - t0:.0f}s -> {path}")


if __name__ == "__main__":
    main()
