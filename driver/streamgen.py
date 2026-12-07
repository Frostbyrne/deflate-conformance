"""Structure-aware generator of DEFLATE streams (valid, edge-case and invalid).

Each generated stream is built symbol-by-symbol with a bit writer, so we can
emit constructs that ordinary compressors never produce: empty or single-code
trees, HLIT/HDIST beyond the usable alphabet, repeat codes spanning the
literal/distance boundary, maximum-length codes, distances of exactly the
window size, stored blocks at every bit alignment, and deliberate violations.
"""
import random
import struct
import zlib

from pyinflate import CL_ORDER, DIST_BASE, DIST_EXTRA, LEN_BASE, LEN_EXTRA


class BitWriter:
    def __init__(self):
        self.out = bytearray()
        self.acc = 0
        self.n = 0

    def bits(self, value, count):
        self.acc |= (value & ((1 << count) - 1)) << self.n
        self.n += count
        while self.n >= 8:
            self.out.append(self.acc & 255)
            self.acc >>= 8
            self.n -= 8

    def huff(self, code, length):
        # Huffman codes are written MSB-first
        rev = 0
        for i in range(length):
            rev |= ((code >> i) & 1) << (length - 1 - i)
        self.bits(rev, length)

    def align(self):
        if self.n:
            self.bits(0, 8 - self.n)

    def getvalue(self):
        b = bytes(self.out)
        if self.n:
            b += bytes([self.acc & 255])
        return b


def canonical_codes(lengths):
    max_len = max(lengths) if lengths else 0
    bl_count = [0] * (max_len + 2)
    for L in lengths:
        if L:
            bl_count[L] += 1
    code = 0
    next_code = [0] * (max_len + 2)
    for bits in range(1, max_len + 1):
        code = (code + bl_count[bits - 1]) << 1
        next_code[bits] = code
    codes = [0] * len(lengths)
    for s, L in enumerate(lengths):
        if L:
            codes[s] = next_code[L]
            next_code[L] += 1
    return codes


def limited_lengths(freqs, max_len, rng):
    """Huffman code lengths for symbols with freq>0, limited to max_len (heuristic)."""
    syms = [i for i, f in enumerate(freqs) if f > 0]
    lengths = [0] * len(freqs)
    if not syms:
        return lengths
    if len(syms) == 1:
        lengths[syms[0]] = 1
        return lengths
    import heapq
    heap = [(freqs[s], i, [s]) for i, s in enumerate(syms)]
    heapq.heapify(heap)
    cnt = len(heap)
    while len(heap) > 1:
        f1, _, a = heapq.heappop(heap)
        f2, _, b = heapq.heappop(heap)
        for s in a + b:
            lengths[s] += 1
        cnt += 1
        heapq.heappush(heap, (f1 + f2, cnt, a + b))
    # length-limit by repeatedly flattening: reassign with Kraft fix-up
    while max(lengths) > max_len:
        for s in syms:
            if lengths[s] > max_len:
                lengths[s] = max_len
        # Kraft sum must be <= 1: lengthen the shortest codes until it holds
        while sum(2.0 ** -lengths[s] for s in syms) > 1.0:
            s = min((x for x in syms if lengths[x] < max_len), key=lambda x: lengths[x])
            lengths[s] += 1
    # make complete: shorten codes while kraft < 1
    def kraft():
        return sum(1 << (max_len - lengths[s]) for s in syms)
    target = 1 << max_len
    progress = True
    while kraft() < target and progress:
        progress = False
        for s in sorted(syms, key=lambda x: -lengths[x]):
            if lengths[s] > 1 and kraft() + (1 << (max_len - lengths[s])) <= target:
                lengths[s] -= 1
                progress = True
                if kraft() == target:
                    break
    return lengths


def random_complete_lengths(rng, nsyms, used, max_len):
    """Random complete prefix code over `used` symbols (len(used) >= 2)."""
    freqs = [0] * nsyms
    skew = rng.choice([0.0, 1.0, 3.0])
    for s in used:
        freqs[s] = int(1 + rng.random() ** (1 + skew) * rng.choice([1, 10, 1000, 100000]))
    return limited_lengths(freqs, max_len, rng)


def kraft_ok(lengths, allow_single=True):
    k = sum(1 << (15 - L) for L in lengths if L)
    n = sum(1 for L in lengths if L)
    if k == 1 << 15:
        return True
    return allow_single and n == 1 and max(lengths) == 1


class StreamGen:
    def __init__(self, rng):
        self.rng = rng
        self.out = bytearray()  # expected output so far (valid parts)
        self.violations = []

    # ---- symbol plans -----------------------------------------------------
    def plan_symbols(self, max_syms):
        """List of ('lit', b) / ('match', length, dist) honoring current output."""
        rng = self.rng
        plan = []
        produced = len(self.out)
        n = rng.choice([0, 1, 2, 5, 20, 100, 1000, rng.randrange(1, max_syms + 1)])
        for _ in range(n):
            if produced > 0 and rng.random() < 0.4:
                maxd = min(produced, 32768)
                d = min(maxd, rng.choice([1, 2, 3, maxd, maxd, rng.randrange(1, maxd + 1)]))
                L = rng.choice([3, 4, 10, 257, 258, rng.randrange(3, 259)])
                plan.append(("match", L, d))
                produced += L
            else:
                plan.append(("lit", rng.randrange(256) if rng.random() < 0.5 else rng.choice(b"aeiou ")))
                produced += 1
        return plan

    def apply_plan(self, plan):
        for p in plan:
            if p[0] == "lit":
                self.out.append(p[1])
            else:
                _, L, d = p
                for _ in range(L):
                    self.out.append(self.out[-d])

    @staticmethod
    def len_sym(L):
        for i in range(28, -1, -1):
            if L >= LEN_BASE[i]:
                if i == 28 and L != 258:
                    continue
                return i, L - LEN_BASE[i]
        raise ValueError

    @staticmethod
    def dist_sym(d):
        for i in range(29, -1, -1):
            if d >= DIST_BASE[i]:
                return i, d - DIST_BASE[i]
        raise ValueError

    def emit_symbols(self, bw, plan, lit_codes, lit_lens, dist_codes, dist_lens):
        for p in plan:
            if p[0] == "lit":
                bw.huff(lit_codes[p[1]], lit_lens[p[1]])
            else:
                _, L, d = p
                ls, le = self.len_sym(L)
                bw.huff(lit_codes[257 + ls], lit_lens[257 + ls])
                bw.bits(le, LEN_EXTRA[ls])
                ds, de = self.dist_sym(d)
                bw.huff(dist_codes[ds], dist_lens[ds])
                bw.bits(de, DIST_EXTRA[ds])
        bw.huff(lit_codes[256], lit_lens[256])

    # ---- blocks -------------------------------------------------------------
    def stored_block(self, bw, final):
        rng = self.rng
        n = rng.choice([0, 0, 1, 5, 65535, rng.randrange(0, 70000)])
        n = min(n, 65535)
        data = rng.randbytes(n)
        bw.bits(final, 1)
        bw.bits(0, 2)
        bw.align()
        nlen = (~n) & 0xFFFF
        if rng.random() < 0.03:
            nlen ^= 1 << rng.randrange(16)
            self.violations.append("stored-nlen")
        bw.bits(n, 16)
        bw.bits(nlen, 16)
        for b in data:
            bw.bits(b, 8)
        self.out += data

    def fixed_block(self, bw, final):
        ll = [8] * 144 + [9] * 112 + [7] * 24 + [8] * 8
        dl = [5] * 32
        plan = self.plan_symbols(3000)
        bw.bits(final, 1)
        bw.bits(1, 2)
        lc, dc = canonical_codes(ll), canonical_codes(dl)
        rng = self.rng
        if rng.random() < 0.03 and plan:
            # inject a reserved symbol (286/287 or distance 30/31)
            i = rng.randrange(len(plan))
            self.emit_symbols_partial(bw, plan[:i], lc, ll, dc, dl)
            if rng.random() < 0.5:
                bw.huff(lc[rng.choice([286, 287])], 8)
                self.violations.append("fixed-litlen-286-287")
            else:
                bw.huff(lc[257], 7)
                bw.huff(dc[rng.choice([30, 31])], 5)
                self.violations.append("fixed-dist-30-31")
            bw.huff(lc[256], ll[256])
            return
        self.emit_symbols(bw, plan, lc, ll, dc, dl)
        self.apply_plan(plan)

    def emit_symbols_partial(self, bw, plan, lc, ll, dc, dl):
        for p in plan:
            if p[0] == "lit":
                bw.huff(lc[p[1]], ll[p[1]])
            else:
                _, L, d = p
                ls, le = self.len_sym(L)
                bw.huff(lc[257 + ls], ll[257 + ls])
                bw.bits(le, LEN_EXTRA[ls])
                ds, de = self.dist_sym(d)
                bw.huff(dc[ds], dl[ds])
                bw.bits(de, DIST_EXTRA[ds])
        self.apply_plan(plan)

    def dynamic_block(self, bw, final):
        rng = self.rng
        plan = self.plan_symbols(3000)
        lit_used = {256}
        dist_used = set()
        for p in plan:
            if p[0] == "lit":
                lit_used.add(p[1])
            else:
                lit_used.add(257 + self.len_sym(p[1])[0])
                dist_used.add(self.dist_sym(p[2])[0])
        # optionally add unused symbols to make trees bigger
        for _ in range(rng.choice([0, 0, 5, 50, 300])):
            lit_used.add(rng.randrange(286))
        if rng.random() < 0.3:
            for _ in range(rng.choice([1, 5, 29])):
                dist_used.add(rng.randrange(30))
        max_len = rng.choice([15, 15, 15, 7, 9, 12])
        max_len = max(max_len, (len(lit_used) - 1).bit_length(), 1)
        # literal/length lengths
        if len(lit_used) == 1:
            lit_lens = [0] * 286
            lit_lens[256] = 1  # single code: EOB only (zlib/puff accept)
        else:
            lit_lens = random_complete_lengths(rng, 286, sorted(lit_used), max_len)
        # distance lengths
        dmax = max(max_len, (max(len(dist_used), 1) - 1).bit_length(), 1)
        if not dist_used:
            mode = rng.choice(["empty", "single", "two"])
            if mode == "empty":
                dist_lens = [0] * 30
            elif mode == "single":
                dist_lens = [0] * 30
                dist_lens[rng.randrange(30)] = 1
            else:
                dist_lens = [0] * 30
                a, b = rng.sample(range(30), 2)
                dist_lens[a] = dist_lens[b] = 1
        elif len(dist_used) == 1:
            dist_lens = [0] * 30
            dist_lens[next(iter(dist_used))] = 1
            if rng.random() < 0.3:  # make it a complete 2-code tree instead
                other = rng.choice([x for x in range(30) if x not in dist_used])
                dist_lens[other] = 1
        else:
            dist_lens = random_complete_lengths(rng, 30, sorted(dist_used), dmax)
        # HLIT / HDIST: minimal, or padded with zeros up to the maximum encodable
        hlit = max(257, max(i for i, L in enumerate(lit_lens) if L) + 1)
        nz = [i for i, L in enumerate(dist_lens) if L]
        hdist = max(1, (max(nz) + 1) if nz else 1)
        if rng.random() < 0.3:
            hlit = rng.randrange(hlit, 287)
        if rng.random() < 0.3:
            hdist = rng.randrange(hdist, 31)
        if rng.random() < 0.08:
            hlit = rng.choice([287, 288])
            self.violations.append(f"hlit-{hlit}")
        if rng.random() < 0.08:
            hdist = rng.choice([31, 32])
            self.violations.append(f"hdist-{hdist}")
        lit_lens = (lit_lens + [0] * 288)[:hlit]
        dist_lens = (dist_lens + [0] * 32)[:hdist]

        # ---- violations in the trees themselves
        if rng.random() < 0.05:
            kind = rng.choice(["over-lit", "under-lit", "over-dist", "under-dist", "no-eob"])
            if kind == "over-lit":
                i = rng.choice([i for i, L in enumerate(lit_lens) if L])
                if lit_lens[i] > 1:
                    lit_lens[i] -= 1
                    self.violations.append(kind)
            elif kind == "under-lit":
                i = rng.choice([i for i, L in enumerate(lit_lens) if L])
                if lit_lens[i] < 15:
                    lit_lens[i] += 1
                    self.violations.append(kind)
            elif kind == "over-dist" and any(dist_lens):
                i = rng.choice([i for i, L in enumerate(dist_lens) if L])
                if dist_lens[i] > 1:
                    dist_lens[i] -= 1
                    self.violations.append(kind)
                else:
                    j = rng.randrange(len(dist_lens))
                    if dist_lens[j] == 0:
                        dist_lens[j] = 1
                        if sum(1 for L in dist_lens if L) > 2:
                            self.violations.append(kind)
            elif kind == "under-dist" and sum(1 for L in dist_lens if L) >= 2:
                i = rng.choice([i for i, L in enumerate(dist_lens) if L])
                if dist_lens[i] < 15:
                    dist_lens[i] += 1
                    self.violations.append(kind)
            elif kind == "no-eob":
                pass

        all_lens = lit_lens + dist_lens
        # ---- encode code lengths with RLE (16/17/18), sometimes deliberately odd
        rle = []
        i = 0
        cross_boundary = rng.random() < 0.5
        while i < len(all_lens):
            L = all_lens[i]
            run = 1
            limit = len(all_lens) if cross_boundary else (hlit if i < hlit else len(all_lens))
            while i + run < limit and all_lens[i + run] == L:
                run += 1
            if L == 0 and run >= 3 and rng.random() < 0.9:
                r = min(run, 138)
                if r >= 11:
                    rle.append((18, r - 11, 7))
                else:
                    rle.append((17, r - 3, 3))
                i += r
            elif L != 0 and run >= 4 and rng.random() < 0.9:
                rle.append((L, None, 0))
                r = min(run - 1, 6)
                if r >= 3:
                    rle.append((16, r - 3, 2))
                    i += 1 + r
                else:
                    i += 1
            else:
                rle.append((L, None, 0))
                i += 1
        if rng.random() < 0.02:
            rle.insert(0, (16, rng.randrange(4), 2))
            self.violations.append("repeat-first")
        if rng.random() < 0.02:
            rle.append((18, rng.randrange(128), 7))
            self.violations.append("lengths-overflow")
        cl_freq = [0] * 19
        for s, _, _ in rle:
            cl_freq[s] += 1
        used_cl = [s for s in range(19) if cl_freq[s]]
        if len(used_cl) == 1:
            # code-length code must be complete: add a dummy second symbol
            other = 0 if used_cl[0] != 0 else 1
            cl_freq[other] = 1
            used_cl.append(other)
        cl_lens = random_complete_lengths(rng, 19, used_cl, 7)
        if rng.random() < 0.03:
            i = rng.choice(used_cl)
            if cl_lens[i] < 7:
                cl_lens[i] += 1  # incomplete code-length code
                self.violations.append("cl-incomplete")
        hclen = max(4, max(k + 1 for k in range(19) if cl_lens[CL_ORDER[k]]))
        if rng.random() < 0.3:
            hclen = rng.randrange(hclen, 20)
        cl_codes = canonical_codes(cl_lens)
        lit_codes = canonical_codes(lit_lens)
        dist_codes = canonical_codes(dist_lens) if any(dist_lens) else [0] * len(dist_lens)

        bw.bits(final, 1)
        bw.bits(2, 2)
        bw.bits(hlit - 257, 5)
        bw.bits(hdist - 1, 5)
        bw.bits(hclen - 4, 4)
        for k in range(hclen):
            bw.bits(cl_lens[CL_ORDER[k]], 3)
        for s, extra, nbits in rle:
            bw.huff(cl_codes[s], cl_lens[s])
            if nbits:
                bw.bits(extra, nbits)
        if self.violations and any(v in self.violations for v in ("repeat-first", "lengths-overflow", "cl-incomplete")):
            # stream is already invalid; finish with garbage-ish EOB attempt
            bw.bits(rng.getrandbits(16), 16)
            return
        # pad lengths so codes exist for every planned symbol (violations may break this)
        if lit_lens[256] == 0 or any((p[0] == "lit" and p[1] >= len(lit_lens)) for p in plan):
            bw.bits(rng.getrandbits(16), 16)
            self.violations.append("unencodable")
            return
        ok_plan = []
        for p in plan:
            if p[0] == "lit":
                if lit_lens[p[1]] == 0:
                    break
            else:
                ls = 257 + self.len_sym(p[1])[0]
                ds = self.dist_sym(p[2])[0]
                if ls >= len(lit_lens) or lit_lens[ls] == 0 or ds >= len(dist_lens) or dist_lens[ds] == 0:
                    break
            ok_plan.append(p)
        plan = ok_plan
        # occasional far-distance violation: one match farther back than produced output
        bad_dist = None
        if rng.random() < 0.03 and dist_lens and any(dist_lens):
            produced = len(self.out) + sum(1 if p[0] == "lit" else p[1] for p in plan)
            ds_avail = [d for d in range(len(dist_lens)) if dist_lens[d]]
            ls_avail = [s for s in range(257, len(lit_lens)) if lit_lens[s] and s < 286]
            cands = [d for d in ds_avail if DIST_BASE[d] + (1 << DIST_EXTRA[d]) - 1 > produced]
            if cands and ls_avail:
                bad_dist = (rng.choice(ls_avail), rng.choice(cands), produced)
        for p in plan:
            if p[0] == "lit":
                bw.huff(lit_codes[p[1]], lit_lens[p[1]])
            else:
                _, L, d = p
                ls, le = self.len_sym(L)
                bw.huff(lit_codes[257 + ls], lit_lens[257 + ls])
                bw.bits(le, LEN_EXTRA[ls])
                ds, de = self.dist_sym(d)
                bw.huff(dist_codes[ds], dist_lens[ds])
                bw.bits(de, DIST_EXTRA[ds])
        self.apply_plan(plan)
        if bad_dist:
            ls, ds, produced = bad_dist
            bw.huff(lit_codes[ls], lit_lens[ls])
            bw.bits(0, LEN_EXTRA[ls - 257] if ls - 257 < 29 else 0)
            bw.huff(dist_codes[ds], dist_lens[ds])
            extra = DIST_EXTRA[ds]
            need = produced + 1 - DIST_BASE[ds]
            bw.bits(max(need, (1 << extra) - 1 if extra else 0), extra)
            self.violations.append("dist-too-far")
        bw.huff(lit_codes[256], lit_lens[256])

    def stream(self):
        rng = self.rng
        bw = BitWriter()
        nblocks = rng.choice([1, 1, 2, 3, 5, 10])
        for i in range(nblocks):
            final = int(i == nblocks - 1)
            kind = rng.choice(["stored", "fixed", "dynamic", "dynamic", "dynamic"])
            getattr(self, f"{kind}_block")(bw, final)
            if self.violations:
                break
        raw = bw.getvalue()
        return raw


def gen_case(seed):
    """Returns dict(raw, expected, violations, tweaks)."""
    rng = random.Random(seed)
    g = StreamGen(rng)
    raw = g.stream()
    tweaks = []
    if not g.violations:
        r = rng.random()
        if r < 0.05:
            cut = rng.randrange(0, max(1, len(raw)))
            raw = raw[:cut]
            tweaks.append(f"truncate-{cut}")
        elif r < 0.10:
            raw = raw + rng.randbytes(rng.choice([1, 4, 100]))
            tweaks.append("trailing")
        elif r < 0.13 and raw:
            i = rng.randrange(len(raw))
            raw = raw[:i] + bytes([raw[i] ^ (1 << rng.randrange(8))]) + raw[i + 1:]
            tweaks.append(f"bitflip-{i}")
    return {"raw": raw, "expected": bytes(g.out), "violations": g.violations, "tweaks": tweaks}


def wrap(fmt, raw, expected, rng, tweaks):
    if fmt == 0:
        return raw
    if fmt == 1:
        hdr = bytes([0x78, 0x9C])
        ad = zlib.adler32(expected)
        if rng.random() < 0.05:
            ad ^= 1
            tweaks.append("bad-adler")
        return hdr + raw + struct.pack(">I", ad)
    crc = zlib.crc32(expected)
    isize = len(expected) & 0xFFFFFFFF
    if rng.random() < 0.05:
        crc ^= 1
        tweaks.append("bad-crc")
    elif rng.random() < 0.05:
        isize ^= 1
        tweaks.append("bad-isize")
    hdr = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x03"
    return hdr + raw + struct.pack("<II", crc, isize)
