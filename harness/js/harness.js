// JS harness. Usage: node harness.js <nodezlib|pako|fflate|tinyinflate>
// Protocol: see ../PROTOCOL.md
'use strict';
const fs = require('fs');
const zlib = require('zlib');
const pako = require('pako');
const fflate = require('fflate');
const tinf = require('tiny-inflate');
const tinfFixed = require('./vendor/tiny-inflate-fixed.js');

const LIMIT = 64 << 20;
const impl = process.argv[2];
let tinyBuf = null;

class Unsupported extends Error {}

function compress(fmt, level, d) {
  switch (impl) {
    case 'nodezlib':
      return [zlib.deflateRawSync, zlib.deflateSync, zlib.gzipSync][fmt](d, { level });
    case 'pako':
      return [pako.deflateRaw, pako.deflate, pako.gzip][fmt](d, { level });
    case 'fflate':
      return [fflate.deflateSync, fflate.zlibSync, fflate.gzipSync][fmt](d, { level });
    default:
      throw new Unsupported();
  }
}

function decompress(fmt, d) {
  switch (impl) {
    case 'nodezlib':
      return [zlib.inflateRawSync, zlib.inflateSync, zlib.gunzipSync][fmt](d, { maxOutputLength: LIMIT });
    case 'pako': {
      const r = [pako.inflateRaw, pako.inflate, pako.ungzip][fmt](d);
      if (r === undefined) throw new Error('pako returned undefined');
      return r;
    }
    case 'fflate':
      return [fflate.inflateSync, fflate.unzlibSync, fflate.gunzipSync][fmt](d);
    case 'tinyinflate':
    case 'tinyinflatefixed': {
      if (fmt !== 0) throw new Unsupported();
      if (!tinyBuf) tinyBuf = Buffer.alloc(LIMIT);
      const out = (impl === 'tinyinflate' ? tinf : tinfFixed)(d, tinyBuf);
      return Buffer.from(out);
    }
  }
  throw new Unsupported();
}

// Synchronous framed IO over fds 0/1.
let inBuf = Buffer.alloc(0);
function readN(n) {
  while (inBuf.length < n) {
    const chunk = Buffer.alloc(Math.max(1 << 20, n - inBuf.length));
    let got;
    try {
      got = fs.readSync(0, chunk, 0, chunk.length, null);
    } catch (e) {
      if (e.code === 'EAGAIN') continue;
      if (e.code === 'EOF') return null;
      throw e;
    }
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
    try {
      off += fs.writeSync(1, buf, off, buf.length - off);
    } catch (e) {
      if (e.code !== 'EAGAIN') throw e;
    }
  }
}

for (;;) {
  const hdr = readN(7);
  if (!hdr) break;
  const n = hdr.readUInt32LE(3);
  const data = n ? Buffer.from(readN(n)) : Buffer.alloc(0);
  const op = hdr[0], fmt = hdr[1], level = hdr[2];
  let st, payload;
  try {
    if (fmt > 2) throw new Unsupported();
    const out = op === 0 ? compress(fmt, level, new Uint8Array(data)) : decompress(fmt, new Uint8Array(data));
    if (out.length > LIMIT) { st = 1; payload = Buffer.from('limit'); }
    else { st = 0; payload = Buffer.from(out.buffer, out.byteOffset, out.length); }
  } catch (e) {
    if (e instanceof Unsupported) { st = 2; payload = Buffer.from('unsupported'); }
    else {
      st = 1;
      const msg = String(e && e.message !== undefined ? e.message : e);
      payload = Buffer.from(/maxOutputLength|buffer/i.test(msg) && op === 1 && impl === 'nodezlib' && /length/.test(msg) ? 'limit' : 'error: ' + msg);
    }
  }
  const h = Buffer.alloc(5);
  h[0] = st;
  h.writeUInt32LE(payload.length, 1);
  writeAll(h);
  writeAll(payload);
}
