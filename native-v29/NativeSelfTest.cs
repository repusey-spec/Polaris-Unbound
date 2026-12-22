using System;
using System.IO;
using System.Runtime.InteropServices;
namespace TinyFtpDrive {
    internal static class NativeSelfTest {
        internal static void Run(string host, string path) {
            int attempts = 0;
            int value = LightweightFtpClient.RetryTransientRead(() => {
                if (++attempts == 1) throw new ReadGenerationChangedException();
                return 42;
            });
            if (value != 42 || attempts != 2) throw new IOException("Resume retry regression");
            attempts = 0;
            try {
                LightweightFtpClient.RetryTransientRead<int>(() => {
                    attempts++;
                    throw new FtpException(550, "Missing");
                });
                throw new IOException("Permanent FTP failure was swallowed");
            } catch (FtpException ex) {
                if (ex.Code != 550 || attempts != 1) throw;
            }
            const int size = 24 * 1024 * 1024;
            const int count = 65536;
            var cache = new VideoBlockCache(16);
            using (var ftp = new LightweightFtpClient(host, "fixture", "fixture", true))
            using (var reader = new VideoReadEngine(ftp, cache, path, size)) {
                IntPtr buffer = Marshal.AllocHGlobal(count);
                try {
                    for (int i = 0; i < 40; i++) {
                        if (i == 20) {
                            LightweightFtpClient.NotifyPowerTransition(true);
                            cache.Invalidate();
                            ftp.CancelVideoReads();
                        }
                        long offset = (i % 2 == 0 ? (i * 712321L) : (size - count - i * 291337L)) % (size-count);
                        int read = reader.Read(buffer, offset, count);
                        if (read != count) throw new IOException("Short read at " + offset);
                        byte[] result = new byte[read];
                        Marshal.Copy(buffer, result, 0, read);
                        for (int j = 0; j < read; j++)
                            if (result[j] != (byte)((offset + j) % 251)) throw new IOException("Wrong seek data at " + (offset+j));
                    }
                    if (reader.Read(buffer, size, count) != 0) throw new IOException("EOF mismatch");
                } finally { Marshal.FreeHGlobal(buffer); }
            }
        }
    }
}
