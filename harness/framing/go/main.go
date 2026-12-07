// Framing-layer harness for Go: github.com/klauspost/pgzip (gzip only).
// Usage: pgzip_harness pgzip
// Protocol: see ../../PROTOCOL.md
// pgzip parses the gzip header/trailer itself (inflate comes from klauspost/compress/flate).
// raw DEFLATE and zlib are not offered by pgzip -> status 2 (unsupported).
package main

import (
	"bufio"
	"bytes"
	"encoding/binary"
	"fmt"
	"io"
	"os"

	"github.com/klauspost/pgzip"
)

const limit = 64 << 20

func decompress(d []byte) (byte, []byte) {
	r, err := pgzip.NewReader(bytes.NewReader(d))
	if err != nil {
		return 1, []byte("error: NewReader: " + err.Error())
	}
	defer r.Close()
	r.Multistream(false) // one member, per PROTOCOL.md
	out, err := io.ReadAll(io.LimitReader(r, limit+1))
	if err != nil {
		return 1, []byte("error: " + err.Error())
	}
	if len(out) > limit {
		return 1, []byte("limit")
	}
	return 0, out
}

func compress(level int, d []byte) (byte, []byte) {
	var buf bytes.Buffer
	w, err := pgzip.NewWriterLevel(&buf, level)
	if err != nil {
		return 1, []byte("error: NewWriterLevel: " + err.Error())
	}
	if _, err := w.Write(d); err != nil {
		return 1, []byte("error: write: " + err.Error())
	}
	if err := w.Close(); err != nil {
		return 1, []byte("error: close: " + err.Error())
	}
	return 0, buf.Bytes()
}

func main() {
	if len(os.Args) != 2 || os.Args[1] != "pgzip" {
		fmt.Fprintln(os.Stderr, "usage: pgzip_harness pgzip")
		os.Exit(2)
	}
	in := bufio.NewReaderSize(os.Stdin, 1<<16)
	out := bufio.NewWriter(os.Stdout)
	for {
		var hdr [7]byte
		if _, err := io.ReadFull(in, hdr[:]); err != nil {
			return
		}
		op, fmtb, level := hdr[0], hdr[1], int(hdr[2])
		n := binary.LittleEndian.Uint32(hdr[3:])
		data := make([]byte, n)
		if _, err := io.ReadFull(in, data); err != nil {
			return
		}
		var st byte
		var payload []byte
		switch {
		case fmtb != 2 || op > 1:
			st, payload = 2, []byte("unsupported")
		case op == 0:
			st, payload = compress(level, data)
		default:
			st, payload = decompress(data)
		}
		var h [5]byte
		h[0] = st
		binary.LittleEndian.PutUint32(h[1:], uint32(len(payload)))
		out.Write(h[:])
		out.Write(payload)
		if err := out.Flush(); err != nil {
			return
		}
	}
}
