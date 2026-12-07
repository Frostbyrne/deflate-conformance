"""Registry of implementations and a persistent-process runner for the harness protocol."""
import os
import select
import struct
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H = os.path.join(ROOT, "harness")

_C = os.path.join(H, "c", "c_harness")
_RS = os.path.join(H, "rust", "target", "release", "rust_harness")
_GO = os.path.join(H, "go", "go_harness")
_JS = ["node", os.path.join(H, "js", "harness.js")]

# name -> argv. The first entry ("zlib", madler/zlib) is the reference.
IMPLS = {
    "zlib": [_C, "zlib"],
    "zlib-ng": [_C, "zlibng"],
    "libdeflate": [_C, "libdeflate"],
    "miniz": [_C, "miniz"],
    "miniz_oxide": [_RS, "miniz_oxide"],
    "zlib-rs": [_RS, "zlib_rs"],
    "zune-inflate": [_RS, "zune_inflate"],
    "libflate": [_RS, "libflate"],
    "fdeflate": [_RS, "fdeflate"],
    "yazi": [_RS, "yazi"],
    "go-stdlib": [_GO, "gostd"],
    "klauspost": [_GO, "klauspost"],
    "node-zlib": _JS + ["nodezlib"],
    "pako": _JS + ["pako"],
    "fflate": _JS + ["fflate"],
    "tiny-inflate": _JS + ["tinyinflate"],
}

OK, ERR, UNSUP, CRASH, TIMEOUT = "ok", "err", "unsup", "crash", "timeout"
FMT_NAMES = ["raw", "zlib", "gzip"]


class Runner:
    """Keeps one harness process alive; restarts it after a crash or timeout."""

    def __init__(self, name, timeout=20.0):
        self.name = name
        self.argv = IMPLS[name]
        self.timeout = timeout
        self.p = None

    def _start(self):
        self.p = subprocess.Popen(self.argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, bufsize=0)

    def _read(self, n, deadline_s):
        buf = bytearray()
        fd = self.p.stdout.fileno()
        while len(buf) < n:
            r, _, _ = select.select([fd], [], [], deadline_s)
            if not r:
                raise TimeoutError
            chunk = os.read(fd, min(n - len(buf), 1 << 20))
            if not chunk:
                raise EOFError
            buf += chunk
        return bytes(buf)

    def call(self, op, fmt, level, data):
        """Returns (status, payload). status in OK/ERR/UNSUP/CRASH/TIMEOUT."""
        if self.p is None or self.p.poll() is not None:
            self._start()
        try:
            self.p.stdin.write(struct.pack("<BBBI", op, fmt, level, len(data)) + data)
            st, n = struct.unpack("<BI", self._read(5, self.timeout))
            payload = self._read(n, self.timeout)
        except TimeoutError:
            self.close()
            return TIMEOUT, b""
        except (EOFError, BrokenPipeError):
            rc = self.p.poll() if self.p else None
            self.close()
            return CRASH, f"exit {rc}".encode()
        return {0: OK, 1: ERR, 2: UNSUP}[st], payload

    def compress(self, fmt, level, data):
        return self.call(0, fmt, level, data)

    def decompress(self, fmt, data):
        return self.call(1, fmt, 0, data)

    def close(self):
        if self.p:
            try:
                self.p.kill()
            except Exception:
                pass
            self.p.wait()
            self.p = None


def all_runners(names=None, timeout=20.0):
    return {n: Runner(n, timeout) for n in (names or IMPLS)}

# ---- additional implementations (appended) ----
IMPLS.update({
    "puff": [os.path.join(H, "c", "puff_harness")],
    "dotnet": [os.path.join(H, "dotnet", "out", "dotnet_harness")],
    "zig-std": [os.path.join(H, "zig", "zig_harness")],
    "rs-inflate": [os.path.join(H, "rust2", "target", "release", "rust2_harness"), "inflate"],
    "rs-deflate": [os.path.join(H, "rust2", "target", "release", "rust2_harness"), "deflate"],
    "zlibjs": ["node", os.path.join(H, "js2", "harness.js"), "zlibjs"],
    "uzip": ["node", os.path.join(H, "js2", "harness.js"), "uzip"],
})

# patched tiny-inflate (patches/tiny-inflate-0001-*.patch), to show the fix under the same fuzzing
IMPLS["tiny-inflate-fixed"] = _JS + ["tinyinflatefixed"]

# ---- plug-in harnesses: harness/<dir>/impls.json = {"name": ["argv0 (relative to that dir)", "arg", ...]} ----
import glob as _glob
import json as _json
for _f in sorted(_glob.glob(os.path.join(H, "*", "impls.json"))):
    _d = os.path.dirname(_f)
    for _name, _argv in _json.load(open(_f)).items():
        _a0 = _argv[0]
        if not os.path.isabs(_a0) and ("/" in _a0 or os.path.exists(os.path.join(_d, _a0))):
            _a0 = os.path.join(_d, _a0)
        IMPLS[_name] = [_a0] + [(os.path.join(_d, x) if x.startswith("./") else x) for x in _argv[1:]]
