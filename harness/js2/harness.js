// JS harness #2. Usage: node harness.js <zlibjs|uzip>
// zlibjs = imaya/zlib.js (npm "zlibjs"), loaded from its published min builds with default options.
// uzip   = photopea/UZIP.js (npm "uzip"); no gzip support.
// Protocol: see ../PROTOCOL.md
'use strict';
const fs = require('fs');
const vm = require('vm');
const path = require('path');

const LIMIT = 64 << 20;
const impl = process.argv[2];
class Unsupported extends Error {}

function loadZlibjs(file) {
  const ctx = {};
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(__dirname, 'node_modules/zlibjs/bin', file), 'utf8'), ctx);
  return ctx.Zlib;
}
let ZA, ZRD, ZRI, U;
if (impl === 'zlibjs') {
  ZA = loadZlibjs('zlib_and_gzip.min.js');
  ZRD = loadZlibjs('rawdeflate.min.js');
  ZRI = loadZlibjs('rawinflate.min.js');
} else if (impl === 'uzip') {
  U = require('uzip');
} else {
  throw new Error('unknown impl ' + impl);
}

function zjsType(level) { return level === 0 ? 0 : level === 1 ? 1 : 2; } // NONE / FIXED / DYNAMIC

function compress(fmt, level, d) {
  if (impl === 'zlibjs') {
    const o = { compressionType: zjsType(level) };
    if (fmt === 0) return new ZRD.RawDeflate(d, o).compress();
    if (fmt === 1) return new ZA.Deflate(d, o).compress();
    return new ZA.Gzip(d, { deflateOptions: o }).compress();
  }
  if (fmt === 0) return U.deflateRaw(d, { level });
  if (fmt === 1) return U.deflate(d, { level });
  throw new Unsupported();
}

function decompress(fmt, d) {
  if (impl === 'zlibjs') {
    if (fmt === 0) return new ZRI.RawInflate(d).decompress();
    if (fmt === 1) return new ZA.Inflate(d).decompress();
    return new ZA.Gunzip(d).decompress();
  }
  if (fmt === 0) return U.inflateRaw(d);
  if (fmt === 1) return U.inflate(d);
  throw new Unsupported();
}

let inBuf = Buffer.alloc(0);
function readN(n) {
  while (inBuf.length < n) {
    const chunk = Buffer.alloc(Math.max(1 << 20, n - inBuf.length));
    let got;
    try { got = fs.readSync(0, chunk, 0, chunk.length, null); }
    catch (e) { if (e.code === 'EAGAIN') continue; if (e.code === 'EOF') return null; throw e; }
    if (got === 0) return null;
    inBuf = Buffer.concat([inBuf, chunk.subarray(0, got)]);
  }
  const r = inBuf.subarray(0, n);
  inBuf = inBuf.subarray(n);
  return r;
}
function writeAll(buf) {
  let off = 0;
  while (off < buf.length) {
    try { off += fs.writeSync(1, buf, off, buf.length - off); }
    catch (e) { if (e.code !== 'EAGAIN') throw e; }
  }
}

for (;;) {
  const hdr = readN(7);
  if (!hdr) break;
  const n = hdr.readUInt32LE(3);
  const data = n ? new Uint8Array(Buffer.from(readN(n))) : new Uint8Array(0);
  const op = hdr[0], fmt = hdr[1], level = hdr[2];
  let st, payload;
  try {
    if (fmt > 2 || op > 1) throw new Unsupported();
    const out = op === 0 ? compress(fmt, level, data) : decompress(fmt, data);
    if (out.length > LIMIT) { st = 1; payload = Buffer.from('limit'); }
    else { st = 0; payload = Buffer.from(out.buffer, out.byteOffset, out.length); }
  } catch (e) {
    if (e instanceof Unsupported) { st = 2; payload = Buffer.from('unsupported'); }
    else { st = 1; payload = Buffer.from('error: ' + String(e && e.message !== undefined ? e.message : e)); }
  }
  const h = Buffer.alloc(5);
  h[0] = st;
  h.writeUInt32LE(payload.length, 1);
  writeAll(h);
  writeAll(payload);
}
