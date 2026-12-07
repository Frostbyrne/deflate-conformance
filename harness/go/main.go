// Go harness. Usage: go_harness <gostd|klauspost>
// Protocol: see ../PROTOCOL.md
package main

import (
	"bufio"
	"bytes"
	"encoding/binary"
	"fmt"
	"io"
	"os"

	stdflate "compress/flate"
	stdgzip "compress/gzip"
	stdzlib "compress/zlib"

	kflate "github.com/klauspost/compress/flate"
	kgzip "github.com/klauspost/compress/gzip"
	kzlib "github.com/klauspost/compress/zlib"
)

const limit = 64 << 20

type codec struct {
	newFlateW func(w io.Writer, level int) (io.WriteCloser, error)
	newZlibW  func(w io.Writer, level int) (io.WriteCloser, error)
	newGzipW  func(w io.Writer, level int) (io.WriteCloser, error)
	flateR    func(r io.Reader) io.ReadCloser
	zlibR     func(r io.Reader) (io.ReadCloser, error)
	gzipR     func(r io.Reader, multi bool) (io.ReadCloser, error)
}

var codecs = map[string]codec{
	"gostd": {
		newFlateW: func(w io.Writer, l int) (io.WriteCloser, error) { return stdflate.NewWriter(w, l) },
		newZlibW:  func(w io.Writer, l int) (io.WriteCloser, error) { return stdzlib.NewWriterLevel(w, l) },
		newGzipW:  func(w io.Writer, l int) (io.WriteCloser, error) { return stdgzip.NewWriterLevel(w, l) },
		flateR:    stdflate.NewReader,
		zlibR:     stdzlib.NewReader,
		gzipR: func(r io.Reader, multi bool) (io.ReadCloser, error) {
			z, err := stdgzip.NewReader(r)
			if err != nil {
				return nil, err
			}
			z.Multistream(multi)
			return z, nil
		},
	},
	"klauspost": {
		newFlateW: func(w io.Writer, l int) (io.WriteCloser, error) { return kflate.NewWriter(w, l) },
		newZlibW:  func(w io.Writer, l int) (io.WriteCloser, error) { return kzlib.NewWriterLevel(w, l) },
		newGzipW:  func(w io.Writer, l int) (io.WriteCloser, error) { return kgzip.NewWriterLevel(w, l) },
		flateR:    kflate.NewReader,
		zlibR:     kzlib.NewReader,
		gzipR: func(r io.Reader, multi bool) (io.ReadCloser, error) {
			z, err := kgzip.NewReader(r)
			if err != nil {
				return nil, err
			}
			z.Multistream(multi)
			return z, nil
		},
	},
}

func compress(c codec, fmtc, level byte, d []byte) (byte, []byte) {
	var buf bytes.Buffer
	var w io.WriteCloser
	var err error
	switch fmtc {
	case 0:
		w, err = c.newFlateW(&buf, int(level))
	case 1:
		w, err = c.newZlibW(&buf, int(level))
	default:
		w, err = c.newGzipW(&buf, int(level))
	}
	if err != nil {
		return 1, []byte("error: " + err.Error())
	}
	if _, err = w.Write(d); err != nil {
		return 1, []byte("error: " + err.Error())
	}
	if err = w.Close(); err != nil {
		return 1, []byte("error: " + err.Error())
	}
	return 0, buf.Bytes()
}

func decompress(c codec, fmtc byte, d []byte) (byte, []byte) {
	var r io.Reader
	var err error
	br := bytes.NewReader(d)
	switch fmtc {
	case 0:
		r = c.flateR(br)
	case 1:
		r, err = c.zlibR(br)
	default:
		// One member, matching the protocol; multi-member is probed separately.
		r, err = c.gzipR(br, false)
	}
	if err != nil {
		return 1, []byte("error: " + err.Error())
	}
	out, err := io.ReadAll(io.LimitReader(r, limit+1))
	if err != nil {
		if err == io.ErrUnexpectedEOF {
			return 1, []byte("truncated: " + err.Error())
		}
		return 1, []byte("error: " + err.Error())
	}
	if len(out) > limit {
		return 1, []byte("limit")
	}
	return 0, out
}

func main() {
	c, ok := codecs[os.Args[1]]
	if !ok {
		fmt.Fprintln(os.Stderr, "unknown impl")
		os.Exit(2)
	}
	in := bufio.NewReaderSize(os.Stdin, 1<<20)
	out := bufio.NewWriterSize(os.Stdout, 1<<20)
	hdr := make([]byte, 7)
	for {
		if _, err := io.ReadFull(in, hdr); err != nil {
			return
		}
		n := binary.LittleEndian.Uint32(hdr[3:])
		d := make([]byte, n)
		if _, err := io.ReadFull(in, d); err != nil {
			return
		}
		st, payload := func() (st byte, p []byte) {
			defer func() {
				if r := recover(); r != nil {
					st, p = 1, []byte(fmt.Sprintf("panic: %v", r))
				}
			}()
			if hdr[1] > 2 {
				return 2, []byte("unsupported")
			}
			if hdr[0] == 0 {
				return compress(c, hdr[1], hdr[2], d)
			}
			return decompress(c, hdr[1], d)
		}()
		var h [5]byte
		h[0] = st
		binary.LittleEndian.PutUint32(h[1:], uint32(len(payload)))
		out.Write(h[:])
		out.Write(payload)
		out.Flush()
	}
}
