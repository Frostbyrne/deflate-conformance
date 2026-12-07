# Harness protocol

Every implementation under test is wrapped in a small program that reads
requests from stdin and writes one response per request to stdout,
until EOF. All integers are little-endian.

Request:

| field | size | meaning |
|-------|------|---------|
| op    | u8   | 0 = compress, 1 = decompress |
| fmt   | u8   | 0 = raw DEFLATE (RFC 1951), 1 = zlib (RFC 1950), 2 = gzip (RFC 1952) |
| level | u8   | compression level 0..9 (ignored for decompress) |
| len   | u32  | payload length |
| data  | len  | payload |

Response:

| field  | size | meaning |
|--------|------|---------|
| status | u8   | 0 = ok, 1 = error (data is a short message), 2 = unsupported op/format |
| len    | u32  | payload length |
| data   | len  | output bytes, or error message |

Decompression rules every harness follows:

* Output is capped at 64 MiB; exceeding the cap is reported as an error
  whose message starts with `limit`.
* The harness decodes **one** stream (one gzip member) using the library's
  normal, documented API and reports what the library returns. Bytes after
  the end of the stream are ignored by the harness. Multi-member gzip and
  trailing-data behaviour are probed separately by dedicated cases, and
  the driver compares implementations to each other and to zlib rather
  than asserting one policy.
* A stream that ends before its final block is complete must be reported
  as an error. A harness never "succeeds" with partial output.
