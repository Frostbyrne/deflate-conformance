// .NET harness: System.IO.Compression DeflateStream / ZLibStream / GZipStream.
// Protocol: see ../PROTOCOL.md
using System;
using System.IO;
using System.IO.Compression;

static class Program {
    const int LIMIT = 64 << 20;

    static Stream Wrap(int fmt, Stream s, CompressionMode mode) => fmt switch {
        0 => new DeflateStream(s, mode, leaveOpen: true),
        1 => new ZLibStream(s, mode, leaveOpen: true),
        _ => new GZipStream(s, mode, leaveOpen: true),
    };

    static Stream WrapLevel(int fmt, Stream s, int level) {
        var opts = new ZLibCompressionOptions { CompressionLevel = level };
        return fmt switch {
            0 => new DeflateStream(s, opts, leaveOpen: true),
            1 => new ZLibStream(s, opts, leaveOpen: true),
            _ => new GZipStream(s, opts, leaveOpen: true),
        };
    }

    static (byte, byte[]) Handle(int op, int fmt, int level, byte[] d) {
        if (fmt > 2 || op > 1) return (2, "unsupported"u8.ToArray());
        try {
            if (op == 0) {
                var ms = new MemoryStream();
                using (var z = WrapLevel(fmt, ms, level)) z.Write(d, 0, d.Length);
                return (0, ms.ToArray());
            }
            var outp = new MemoryStream();
            using (var z = Wrap(fmt, new MemoryStream(d), CompressionMode.Decompress)) {
                var buf = new byte[1 << 16];
                int n;
                while ((n = z.Read(buf, 0, buf.Length)) > 0) {
                    outp.Write(buf, 0, n);
                    if (outp.Length > LIMIT) return (1, "limit"u8.ToArray());
                }
            }
            return (0, outp.ToArray());
        } catch (Exception e) {
            string kind = e is InvalidDataException ? "error" : e.GetType().Name;
            return (1, System.Text.Encoding.UTF8.GetBytes(kind + ": " + e.Message));
        }
    }

    static bool ReadFull(Stream s, byte[] b) {
        int off = 0;
        while (off < b.Length) {
            int n = s.Read(b, off, b.Length - off);
            if (n <= 0) return false;
            off += n;
        }
        return true;
    }

    static void Main() {
        var stdin = Console.OpenStandardInput();
        var stdout = Console.OpenStandardOutput();
        var hdr = new byte[7];
        while (ReadFull(stdin, hdr)) {
            int n = BitConverter.ToInt32(hdr, 3);
            var d = new byte[n];
            if (n > 0 && !ReadFull(stdin, d)) break;
            var (st, payload) = Handle(hdr[0], hdr[1], hdr[2], d);
            var h = new byte[5];
            h[0] = st;
            BitConverter.GetBytes(payload.Length).CopyTo(h, 1);
            stdout.Write(h, 0, 5);
            stdout.Write(payload, 0, payload.Length);
            stdout.Flush();
        }
    }
}
