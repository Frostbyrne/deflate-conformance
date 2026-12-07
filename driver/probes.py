"""Hand-written zlib/gzip/raw edge cases -> a behaviour matrix across implementations.

Each probe has an RFC-derived expectation:
  "ok"     : must decode to the expected bytes
  "error"  : must be rejected (a decoder that returns data is accepting corrupt input)
  "either" : the RFCs leave it open (documented variance; we still show the matrix)
"""
import json
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(__file__))
from impls import IMPLS, OK, UNSUP, FMT_NAMES, all_runners, ROOT  # noqa: E402

PAYLOAD = b"The quick brown fox jumps over the lazy dog. " * 20


_REF = None


def raw(data=PAYLOAD, level=6):
    """Raw DEFLATE from the pinned madler/zlib harness, so probe bytes are identical everywhere
    (Python's zlib module may be zlib-ng or another build and produce different streams)."""
    global _REF
    from impls import Runner
    if _REF is None:
        _REF = Runner("zlib")
    st, out = _REF.compress(0, level, data)
    assert st == "ok", out
    return out


def zwrap(body, data=PAYLOAD, cmf=0x78, flg=None, adler=None):
    if flg is None:
        flg = 0x9C if cmf == 0x78 else 0
        # make FCHECK valid
        flg &= 0xE0
        flg += (31 - ((cmf * 256 + flg) % 31)) % 31
    a = zlib.adler32(data) if adler is None else adler
    return bytes([cmf, flg]) + body + struct.pack(">I", a)


def gwrap(body, data=PAYLOAD, flg=0, extra=b"", name=b"", comment=b"", hcrc=None, crc=None, isize=None,
          cm=8, mtime=0):
    h = bytes([0x1F, 0x8B, cm, flg]) + struct.pack("<I", mtime) + b"\x00\x03"
    if flg & 4:
        h += struct.pack("<H", len(extra)) + extra
    if flg & 8:
        h += name + b"\x00"
    if flg & 16:
        h += comment + b"\x00"
    if flg & 2:
        hc = (zlib.crc32(h) & 0xFFFF) if hcrc is None else hcrc
        h += struct.pack("<H", hc)
    c = zlib.crc32(data) if crc is None else crc
    s = (len(data) & 0xFFFFFFFF) if isize is None else isize
    return h + body + struct.pack("<II", c, s)


def probes():
    R = raw()
    P = PAYLOAD
    out = []

    def add(name, fmt, data, expect, expected_out=P, note=""):
        out.append({"name": name, "fmt": fmt, "data": data, "expect": expect, "out": expected_out, "note": note})

    # ---------------- raw DEFLATE ----------------
    add("raw/valid", 0, R, "ok")
    add("raw/empty-input", 0, b"", "error", note="no blocks at all")
    add("raw/truncated-1", 0, R[:-1], "error")
    add("raw/truncated-half", 0, R[: len(R) // 2], "error")
    add("raw/trailing-garbage", 0, R + b"garbage", "either",
        note="RFC 1951 says nothing about bytes after the final block")
    add("raw/non-final-only", 0, raw(P)[:0] + bytes([0x00, 0x00, 0x00, 0xFF, 0xFF]), "error",
        expected_out=b"", note="one non-final empty stored block, then EOF")
    add("raw/empty-stored-final", 0, bytes([0x01, 0x00, 0x00, 0xFF, 0xFF]), "ok", expected_out=b"")
    add("raw/stored-bad-nlen", 0, bytes([0x01, 0x05, 0x00, 0xFA, 0xFE]) + b"hello", "error", expected_out=b"hello")
    add("raw/btype-3", 0, bytes([0x07, 0x00]), "error", expected_out=b"")
    add("raw/fixed-empty", 0, bytes([0x03, 0x00]), "ok", expected_out=b"")
    add("raw/dist-too-far", 0, bytes.fromhex("030200"), "error", expected_out=b"")
    add("raw/fixed-dist-30", 0, bytes.fromhex("4b043e00"), "error", expected_out=b"")
    add("raw/fixed-lit-286", 0, bytes.fromhex("4b1c0300"), "error", expected_out=b"")
    add("raw/single-code-litlen", 0, bytes.fromhex("05c081000000000090ff6b00"), "ok", expected_out=b"",
        note="dynamic block whose only lit/len code is EOB (length 1); accepted by zlib and puff")

    # ---------------- zlib (RFC 1950) ----------------
    add("zlib/valid", 1, zwrap(R), "ok")
    add("zlib/empty-payload", 1, zwrap(raw(b""), b""), "ok", expected_out=b"")
    add("zlib/bad-adler", 1, zwrap(R, adler=zlib.adler32(P) ^ 1), "error")
    add("zlib/missing-adler", 1, zwrap(R)[:-4], "error", note="trailer absent")
    add("zlib/partial-adler", 1, zwrap(R)[:-2], "error")
    add("zlib/bad-fcheck", 1, bytes([0x78, 0x9D]) + R + struct.pack(">I", zlib.adler32(P)), "error")
    add("zlib/cm-not-8", 1, zwrap(R, cmf=0x77), "error")
    add("zlib/cinfo-8", 1, zwrap(R, cmf=0x88), "error", note="window > 32K is invalid in RFC 1950")
    add("zlib/cinfo-0", 1, zwrap(R, cmf=0x08), "either",
        note="256-byte window declared; stream uses farther distances -> invalid if enforced")
    fd_flg = 0x20
    fd_flg += (31 - ((0x78 * 256 + fd_flg) % 31)) % 31
    add("zlib/fdict-set", 1, bytes([0x78, fd_flg]) + struct.pack(">I", 0x12345678) + R + struct.pack(">I", zlib.adler32(P)),
        "error", note="preset dictionary required but none supplied")
    add("zlib/trailing-garbage", 1, zwrap(R) + b"xyz", "either")

    # ---------------- gzip (RFC 1952) ----------------
    G = gwrap(R)
    add("gzip/valid", 2, G, "ok")
    add("gzip/bad-crc", 2, gwrap(R, crc=zlib.crc32(P) ^ 1), "error")
    add("gzip/bad-isize", 2, gwrap(R, isize=len(P) + 1), "error")
    add("gzip/missing-trailer", 2, G[:-8], "error")
    add("gzip/partial-trailer", 2, G[:-3], "error")
    add("gzip/fextra", 2, gwrap(R, flg=4, extra=b"AB\x02\x00hi"), "ok")
    add("gzip/fname-fcomment", 2, gwrap(R, flg=8 | 16, name=b"file.txt", comment=b"hi"), "ok")
    add("gzip/fhcrc-good", 2, gwrap(R, flg=2), "ok")
    add("gzip/fhcrc-bad", 2, gwrap(R, flg=2, hcrc=0x1234), "error")
    add("gzip/reserved-flag", 2, gwrap(R, flg=0x20), "error", note="RFC 1952: reserved FLG bits must be zero")
    add("gzip/cm-not-8", 2, gwrap(R, cm=7), "error")
    add("gzip/bad-magic", 2, b"\x1f\x8c" + G[2:], "error")
    add("gzip/truncated-header", 2, G[:5], "error", expected_out=b"")
    add("gzip/empty-input", 2, b"", "error", expected_out=b"")
    G2 = gwrap(raw(b"second member"), b"second member")
    add("gzip/multi-member", 2, G + G2, "either", expected_out=P + b"second member",
        note="RFC 1952 allows a series of members; one-member decoders return only the first")
    add("gzip/trailing-zeros", 2, G + bytes(16), "either")
    add("gzip/trailing-garbage", 2, G + b"garbage!", "either")
    return out


def main():
    runners = all_runners()
    rows = []
    for p in probes():
        row = {"probe": p["name"], "expect": p["expect"], "note": p["note"], "results": {}}
        for name, r in runners.items():
            st, data = r.decompress(p["fmt"], p["data"])
            if st == UNSUP:
                cell = "n/a"
            elif st == OK:
                if data == p["out"]:
                    cell = "ok"
                elif p["out"].startswith(data) and len(data) < len(p["out"]):
                    cell = f"ok-partial({len(data)})"
                elif data.startswith(p["out"]):
                    cell = f"ok-extra({len(data)})"
                else:
                    cell = f"ok-WRONG({len(data)})"
            else:
                cell = st if st != "err" else "error"
            row["results"][name] = cell
        rows.append(row)
    for r in runners.values():
        r.close()
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    with open(os.path.join(ROOT, "results", "probes.json"), "w") as f:
        json.dump(rows, f, indent=1)
    names = list(runners)
    w = max(len(r["probe"]) for r in rows)
    print(" " * (w + 8) + " ".join(n[:6].ljust(6) for n in names))
    for r in rows:
        cells = []
        for n in names:
            c = r["results"][n]
            bad = (r["expect"] == "ok" and c != "ok" and c != "n/a") or \
                  (r["expect"] == "error" and c.startswith("ok"))
            cells.append(("*" if bad else " ") + c[:5].ljust(5))
        print(f"{r['probe']:<{w}} {r['expect']:<6}  " + " ".join(cells))


if __name__ == "__main__":
    main()
