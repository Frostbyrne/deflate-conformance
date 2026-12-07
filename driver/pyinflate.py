"""Strict, tracing pure-Python DEFLATE (RFC 1951) decoder.

Used to explain *why* a stream is rejected or accepted: it records every block
header and notable structural properties (incomplete / over-subscribed codes,
single-code distance trees, unused HDIST entries, codes 286-287 / 30-31, ...).

This follows zlib's acceptance rules, which are the de-facto standard:
  * literal/length and code-length codes must be complete, except that a
    literal/length code may not be incomplete at all;
  * a distance code may be incomplete only if it has exactly one code of
    length 1 (or no codes, if the block uses no distances);
  * over-subscribed codes are always rejected.
"""

LEN_BASE = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59,
            67, 83, 99, 115, 131, 163, 195, 227, 258]
LEN_EXTRA = [0] * 8 + [1] * 4 + [2] * 4 + [3] * 4 + [4] * 4 + [5] * 4 + [0]
DIST_BASE = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769,
             1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577]
DIST_EXTRA = [0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10,
              11, 11, 12, 12, 13, 13]
CL_ORDER = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15]


class DeflateError(Exception):
    pass


class Bits:
    def __init__(self, data):
        self.data = data
        self.pos = 0  # bit position

    def bit(self):
        byte = self.pos >> 3
        if byte >= len(self.data):
            raise DeflateError("truncated")
        b = (self.data[byte] >> (self.pos & 7)) & 1
        self.pos += 1
        return b

    def bits(self, n):
        v = 0
        for i in range(n):
            v |= self.bit() << i
        return v

    def align(self):
        self.pos = (self.pos + 7) & ~7


def code_kraft(lengths):
    """Returns (sum of 2^-len scaled by 2^15, number of codes)."""
    k = 0
    n = 0
    for L in lengths:
        if L:
            k += 1 << (15 - L)
            n += 1
    return k, n


class Huffman:
    def __init__(self, lengths):
        self.lengths = lengths
        counts = [0] * 16
        for L in lengths:
            counts[L] += 1
        counts[0] = 0
        self.counts = counts
        offs = [0] * 16
        for i in range(1, 16):
            offs[i] = offs[i - 1] + counts[i - 1]
        self.symbols = [0] * len(lengths)
        for s, L in enumerate(lengths):
            if L:
                self.symbols[offs[L]] = s
                offs[L] += 1

    def decode(self, br):
        code = first = index = 0
        for L in range(1, 16):
            code |= br.bit()
            count = self.counts[L]
            if code - count < first:
                return self.symbols[index + (code - first)]
            index += count
            first += count
            first <<= 1
            code <<= 1
        raise DeflateError("invalid code (incomplete code hit)")


def inflate(data, trace=None, max_out=64 << 20, record=False):
    """Decode a raw DEFLATE stream. Returns (output, bytes_consumed)."""
    t = trace if trace is not None else []
    br = Bits(data)
    out = bytearray()
    while True:
        final = br.bit()
        btype = br.bits(2)
        info = {"final": final, "type": btype, "bitpos": br.pos - 3}
        if btype == 0:
            br.align()
            ln = br.bits(16)
            nln = br.bits(16)
            info.update(stored_len=ln)
            if ln != (~nln & 0xFFFF):
                t.append(info)
                raise DeflateError("stored length complement mismatch")
            start = br.pos >> 3
            if start + ln > len(data):
                t.append(info)
                raise DeflateError("truncated")
            out += data[start:start + ln]
            br.pos += ln * 8
        elif btype == 3:
            t.append(info)
            raise DeflateError("invalid block type 3")
        else:
            if btype == 1:
                ll = [8] * 144 + [9] * 112 + [7] * 24 + [8] * 8
                dl = [5] * 30
                lit, dist = Huffman(ll), Huffman(dl)
                lit_lengths, dist_lengths = ll, dl
            else:
                hlit = br.bits(5) + 257
                hdist = br.bits(5) + 1
                hclen = br.bits(4) + 4
                cl = [0] * 19
                for i in range(hclen):
                    cl[CL_ORDER[i]] = br.bits(3)
                info.update(hlit=hlit, hdist=hdist, hclen=hclen, cl_lengths=cl[:])
                k, n = code_kraft(cl)
                info["cl_kraft"] = k / (1 << 15)
                if k > 1 << 15:
                    t.append(info)
                    raise DeflateError("over-subscribed code-length code")
                if k < 1 << 15:
                    info["note_cl_incomplete"] = True
                    t.append(info)
                    raise DeflateError("incomplete code-length code")
                clh = Huffman(cl)
                lens = []
                while len(lens) < hlit + hdist:
                    sym = clh.decode(br)
                    if sym < 16:
                        lens.append(sym)
                    elif sym == 16:
                        if not lens:
                            t.append(info)
                            raise DeflateError("repeat with no previous length")
                        lens += [lens[-1]] * (3 + br.bits(2))
                    elif sym == 17:
                        lens += [0] * (3 + br.bits(3))
                    else:
                        lens += [0] * (11 + br.bits(7))
                if len(lens) > hlit + hdist:
                    info["note_repeat_overflows_into_next"] = True
                    t.append(info)
                    raise DeflateError("code length repeat exceeds HLIT+HDIST")
                lit_lengths, dist_lengths = lens[:hlit], lens[hlit:]
                if record:
                    info["rec_lit_lengths"], info["rec_dist_lengths"] = lit_lengths, dist_lengths
                    info["rec_cl"] = cl
                    info["rec_sym_bitpos"] = br.pos
                # repeat codes that span the lit/dist boundary are legal; record it
                info["lit_lengths_nz"] = sum(1 for x in lit_lengths if x)
                info["dist_lengths_nz"] = sum(1 for x in dist_lengths if x)
                if hlit > 286:
                    info["note_hlit_gt_286"] = hlit
                if hdist > 30:
                    info["note_hdist_gt_30"] = hdist
                if lit_lengths[256] == 0:
                    t.append(info)
                    raise DeflateError("no end-of-block code")
                k, n = code_kraft(lit_lengths)
                info["lit_kraft"] = k / (1 << 15)
                if k > 1 << 15:
                    t.append(info)
                    raise DeflateError("over-subscribed literal/length code")
                if k < 1 << 15 and not (n == 1 and max(lit_lengths) == 1):
                    t.append(info)
                    raise DeflateError("incomplete literal/length code")
                if k < 1 << 15:
                    info["note_lit_single_code"] = True
                k, n = code_kraft(dist_lengths)
                info["dist_kraft"] = k / (1 << 15)
                info["dist_codes"] = n
                if k > 1 << 15:
                    t.append(info)
                    raise DeflateError("over-subscribed distance code")
                if k < 1 << 15 and n > 1:
                    t.append(info)
                    raise DeflateError("incomplete distance code")
                if n == 0:
                    info["note_dist_empty"] = True
                elif n == 1:
                    info["note_dist_single_code"] = dist_lengths.index(max(dist_lengths))
                lit, dist = Huffman(lit_lengths), Huffman(dist_lengths)
            nsym = nmatch = 0
            maxdist = 0
            syms = info.setdefault("rec_syms", []) if record else None
            while True:
                sym = lit.decode(br)
                if sym < 256:
                    out.append(sym)
                    nsym += 1
                    if record:
                        syms.append(("lit", sym))
                elif sym == 256:
                    break
                else:
                    sym -= 257
                    if sym >= 29:
                        t.append(info)
                        raise DeflateError(f"invalid length symbol {sym + 257}")
                    length = LEN_BASE[sym] + br.bits(LEN_EXTRA[sym])
                    ds = dist.decode(br)
                    if ds >= 30:
                        t.append(info)
                        raise DeflateError(f"invalid distance symbol {ds}")
                    d = DIST_BASE[ds] + br.bits(DIST_EXTRA[ds])
                    if d > len(out):
                        t.append(info)
                        raise DeflateError(f"distance {d} too far back (have {len(out)})")
                    maxdist = max(maxdist, d)
                    if record:
                        syms.append(("match", length, d))
                    for _ in range(length):
                        out.append(out[-d])
                    nmatch += 1
                if len(out) > max_out:
                    raise DeflateError("limit")
            info.update(literals=nsym, matches=nmatch, maxdist=maxdist)
        info["out_len"] = len(out)
        t.append(info)
        if final:
            return bytes(out), (br.pos + 7) >> 3


def strip_wrapper(fmt, data):
    """Return the raw DEFLATE payload for fmt 0/1/2 (header only; trailer not checked)."""
    if fmt == 0:
        return data
    if fmt == 1:
        return data[2:]
    # gzip
    if len(data) < 10:
        raise DeflateError("truncated gzip header")
    flg = data[3]
    p = 10
    if flg & 4:
        xlen = data[p] | data[p + 1] << 8
        p += 2 + xlen
    if flg & 8:
        p = data.index(0, p) + 1
    if flg & 16:
        p = data.index(0, p) + 1
    if flg & 2:
        p += 2
    return data[p:]


if __name__ == "__main__":
    import json
    import sys
    fmt = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    raw = strip_wrapper(fmt, open(sys.argv[1], "rb").read())
    tr = []
    try:
        out, used = inflate(raw, tr)
        print(f"OK: {len(out)} bytes out, {used} of {len(raw)} raw bytes consumed")
    except DeflateError as e:
        print("ERROR:", e)
    for b in tr:
        b = dict(b)
        if "cl_lengths" in b:
            b["cl_lengths"] = "".join(str(x) for x in b["cl_lengths"])
        print(json.dumps(b))
