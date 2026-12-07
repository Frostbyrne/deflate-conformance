"""Deterministic generators of uncompressed inputs that stress compressor edge cases."""
import random

# Sizes around DEFLATE structural boundaries: max match (258), window (32 KiB),
# stored-block max (65535), typical internal buffer sizes, and odd sizes.
BOUNDARY_SIZES = [0, 1, 2, 3, 4, 5, 7, 8, 15, 16, 17, 255, 256, 257, 258, 259, 260, 261, 262, 263,
                  1023, 1024, 1025, 4095, 4096, 4097, 16383, 16384, 16385,
                  32767, 32768, 32769, 32770, 65279, 65535, 65536, 65537, 65538, 65539,
                  98304, 131071, 131072, 131073, 262143, 262144, 262145, 1 << 20, (1 << 20) + 1]


def _text(rng, n):
    words = [b"the", b"of", b"and", b"a", b"to", b"in", b"is", b"you", b"that", b"it", b"he",
             b"was", b"for", b"on", b"are", b"as", b"with", b"his", b"they", b"I", b"compression",
             b"deflate", b"\n", b"\t", b"<div>", b"</div>", b"{\"key\": ", b"12345"]
    out = bytearray()
    while len(out) < n:
        out += rng.choice(words) + b" "
    return bytes(out[:n])


def _periodic(rng, n, period):
    unit = bytes(rng.randrange(256) for _ in range(period))
    return (unit * (n // period + 1))[:n]


def _far_matches(rng, n, dist):
    """Random bytes where block k repeats block k-1 at exactly `dist` bytes back."""
    base = bytearray(rng.randbytes(min(dist, n)))
    out = bytearray(base)
    while len(out) < n:
        # mostly copies from exactly `dist` back, sometimes a fresh literal
        if rng.random() < 0.02:
            out.append(rng.randrange(256))
        else:
            out.append(out[len(out) - dist])
    return bytes(out[:n])


def _runs(rng, n):
    out = bytearray()
    while len(out) < n:
        out += bytes([rng.randrange(4)]) * rng.choice([1, 2, 3, 257, 258, 259, 300, 1000, 40000])
    return bytes(out[:n])


def _mixed(rng, n):
    out = bytearray()
    while len(out) < n:
        k = rng.randrange(6)
        m = rng.choice([1, 10, 100, 1000, 5000, 70000])
        if k == 0:
            out += rng.randbytes(m)
        elif k == 1:
            out += bytes(m)
        elif k == 2:
            out += _text(rng, m)
        elif k == 3 and len(out) > 0:
            start = rng.randrange(len(out))
            out += out[start:start + m]
        elif k == 4:
            out += bytes(rng.choice(b"AB") for _ in range(m))
        else:
            out += _periodic(rng, m, rng.randrange(1, 300))
    return bytes(out[:n])


KINDS = {
    "zeros": lambda rng, n: bytes(n),
    "random": lambda rng, n: rng.randbytes(n),
    "alpha2": lambda rng, n: bytes(rng.choice(b"ab") for _ in range(n)),
    "alpha16": lambda rng, n: bytes(rng.randrange(16) for _ in range(n)),
    "text": _text,
    "period1": lambda rng, n: _periodic(rng, n, 1),
    "period3": lambda rng, n: _periodic(rng, n, 3),
    "period258": lambda rng, n: _periodic(rng, n, 258),
    "period259": lambda rng, n: _periodic(rng, n, 259),
    "period32768": lambda rng, n: _periodic(rng, n, 32768),
    "period32769": lambda rng, n: _periodic(rng, n, 32769),
    "far32768": lambda rng, n: _far_matches(rng, n, 32768),
    "far32767": lambda rng, n: _far_matches(rng, n, 32767),
    "runs": _runs,
    "mixed": _mixed,
}


def corpus(seed=0, sizes=None, kinds=None):
    """Yields (label, data) for every kind x size."""
    for kind in kinds or KINDS:
        for size in sizes or BOUNDARY_SIZES:
            rng = random.Random(f"{seed}:{kind}:{size}")
            yield f"{kind}/{size}", KINDS[kind](rng, size)


def random_inputs(seed, count, max_size=300_000):
    """Yields (label, data) with random kind and log-uniform random size."""
    rng = random.Random(seed)
    kinds = list(KINDS)
    for i in range(count):
        kind = rng.choice(kinds)
        size = int(2 ** rng.uniform(0, max_size.bit_length()))
        size = min(size, max_size)
        r = random.Random(f"r{seed}:{i}")
        yield f"rand{seed}-{i}:{kind}/{size}", KINDS[kind](r, size)
