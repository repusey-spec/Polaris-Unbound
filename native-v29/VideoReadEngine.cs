using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;

namespace TinyFtpDrive
{
    // One bounded, process-local cache. No whole-file staging and no external process.
    internal sealed class VideoBlockCache
    {
        internal const int BlockSize = 512 * 1024;
        private sealed class Entry { internal string Key; internal Guid Owner; internal byte[] Bytes; }
        private readonly object sync = new object();
        private readonly Dictionary<string, LinkedListNode<Entry>> index = new Dictionary<string, LinkedListNode<Entry>>();
        private readonly LinkedList<Entry> lru = new LinkedList<Entry>();
        private readonly long limit;
        private long bytes, generation;
        internal readonly SemaphoreSlim PrefetchSlot = new SemaphoreSlim(1, 1);
        internal readonly SemaphoreSlim DemandSlots = new SemaphoreSlim(3, 3);
        internal VideoBlockCache(int mib) { limit = (long)Math.Max(2, Math.Min(64, mib)) * 1024 * 1024; }
        internal bool CanPrefetch { get { lock (sync) return bytes + BlockSize <= limit; } }
        internal long Generation { get { lock (sync) return generation; } }
        private static string Key(Guid owner, long offset) { return owner.ToString("N") + ":" + offset; }
        internal bool TryGet(Guid owner, long offset, long epoch, out byte[] data)
        {
            lock (sync) {
                LinkedListNode<Entry> n;
                if (epoch != generation || !index.TryGetValue(Key(owner, offset), out n)) { data = null; return false; }
                lru.Remove(n); lru.AddFirst(n); data = n.Value.Bytes; return true;
            }
        }
        internal void Put(Guid owner, long offset, long epoch, byte[] data, bool speculative)
        {
            if (data == null || data.Length == 0 || data.Length > limit) return;
            lock (sync) {
                if (epoch != generation) return;
                string k = Key(owner, offset);
                if (index.ContainsKey(k)) return;
                // Speculative reads must not evict useful foreground cache blocks.
                if (speculative && bytes + data.Length > limit) return;
                while (bytes + data.Length > limit && lru.Last != null) Remove(lru.Last);
                var n = lru.AddFirst(new Entry { Key = k, Owner = owner, Bytes = data });
                index[k] = n; bytes += data.Length;
            }
        }
        private void Remove(LinkedListNode<Entry> n) { bytes -= n.Value.Bytes.Length; index.Remove(n.Value.Key); lru.Remove(n); }
        internal void Forget(Guid owner)
        {
            lock (sync) {
                for (var n = lru.First; n != null;) { var next = n.Next; if (n.Value.Owner == owner) Remove(n); n = next; }
            }
        }
        internal void Invalidate()
        {
            lock (sync) { generation++; bytes = 0; index.Clear(); lru.Clear(); }
        }
    }

    internal sealed class VideoReadEngine : IDisposable
    {
        private readonly LightweightFtpClient ftp;
        private readonly VideoBlockCache cache;
        private readonly string path;
        private readonly long size;
        private readonly Guid id = Guid.NewGuid();
        private readonly object demand = new object(), state = new object();
        private LightweightFtpClient.ReadSession foreground;
        private CancellationTokenSource prefetch;
        private long lastEnd = -1, foregroundEpoch = -1;
        private volatile bool disposed;
        internal VideoReadEngine(LightweightFtpClient client, VideoBlockCache shared, string remotePath, long fileSize)
        { ftp = client; cache = shared; path = remotePath; size = fileSize; }

        // Every real WinFsp Read retains its own offset. Only speculative work is cancelled on a seek.
        internal int Read(IntPtr destination, long offset, int count)
        {
            if (disposed) throw new ObjectDisposedException(nameof(VideoReadEngine));
            if (offset < 0 || count < 0) throw new ArgumentOutOfRangeException();
            if (offset >= size || count == 0) return 0;
            int wanted = (int)Math.Min((long)count, size - offset);
            long epoch = cache.Generation;
            lock (state) {
                if (lastEnd >= 0 && offset != lastEnd) CancelPrefetchLocked();
                lastEnd = offset + wanted;
            }
            int copied = 0;
            while (copied < wanted) {
                if (disposed) throw new ObjectDisposedException(nameof(VideoReadEngine));
                if (epoch != cache.Generation) throw new ReadGenerationChangedException();
                long pos = offset + copied;
                long start = pos / VideoBlockCache.BlockSize * VideoBlockCache.BlockSize;
                byte[] block;
                if (!cache.TryGet(id, start, epoch, out block)) block = ReadDemand(start, epoch);
                int from = checked((int)(pos - start));
                int take = Math.Min(wanted - copied, block.Length - from);
                if (take <= 0) throw new EndOfStreamException("NAS 영상 길이가 변경되었습니다.");
                Marshal.Copy(block, from, IntPtr.Add(destination, copied), take);
                copied += take;
            }
            if (disposed) throw new ObjectDisposedException(nameof(VideoReadEngine));
                if (epoch != cache.Generation) throw new ReadGenerationChangedException();
            QueuePrefetch(offset + copied, epoch);
            return copied;
        }
        private byte[] ReadDemand(long start, long epoch)
        {
            // Lock only the per-handle foreground reader; cache hits and metadata bypass it.
            if (!Monitor.TryEnter(demand, 5000)) throw new TimeoutException("영상 읽기 대기 시간 초과");
            try {
                byte[] block;
                if (cache.TryGet(id, start, epoch, out block)) return block;
                if (disposed) throw new ObjectDisposedException(nameof(VideoReadEngine));
                if (epoch != cache.Generation) throw new ReadGenerationChangedException();
                if (!cache.DemandSlots.Wait(3500)) throw new TimeoutException("영상 읽기 연결 대기 시간 초과");
                try {
                    if (foreground == null || !foreground.IsUsable || foreground.Position != start || foregroundEpoch != epoch) {
                        CloseForeground();
                        foreground = ftp.TryOpenVideoReadSession(path, start);
                        foregroundEpoch = epoch;
                    }
                    int len = (int)Math.Min((long)VideoBlockCache.BlockSize, size - start);
                    block = foreground.ReadUpTo(len);
                    if (block.Length != len) throw new EndOfStreamException("NAS 영상 읽기 길이 불일치");
                    if (disposed) throw new ObjectDisposedException(nameof(VideoReadEngine));
                if (epoch != cache.Generation) throw new ReadGenerationChangedException();
                    cache.Put(id, start, epoch, block, false);
                    if (start + len >= size) CloseForeground();
                    return block;
                }
                catch { CloseForeground(); throw; }
                finally { cache.DemandSlots.Release(); }
            }
            finally { Monitor.Exit(demand); }
        }
        private void QueuePrefetch(long after, long epoch)
        {
            long start = (after + VideoBlockCache.BlockSize - 1) / VideoBlockCache.BlockSize * VideoBlockCache.BlockSize;
            if (start >= size) return;
            lock (state) {
                if (disposed || epoch != cache.Generation || prefetch != null || !cache.CanPrefetch || !cache.PrefetchSlot.Wait(0)) return;
                var cts = new CancellationTokenSource();
                prefetch = cts;
                Task.Run(() => {
                    try {
                        var ct = cts.Token;
                        long end = Math.Min(size, start + 4L * 1024 * 1024);
                        using (var session = ftp.TryOpenVideoReadSession(path, start))
                        using (ct.Register(() => session.CancelVideoRead())) {
                            for (long pos = start; pos < end; pos += VideoBlockCache.BlockSize) {
                                if (ct.IsCancellationRequested || disposed || epoch != cache.Generation || !cache.CanPrefetch) break;
                                int len = (int)Math.Min((long)VideoBlockCache.BlockSize, size - pos);
                                byte[] existing;
                                if (cache.TryGet(id, pos, epoch, out existing)) break;
                                byte[] data = session.ReadUpTo(len);
                                if (data.Length != len || ct.IsCancellationRequested || disposed || epoch != cache.Generation) break;
                                cache.Put(id, pos, epoch, data, true);
                            }
                        }
                    }
                    catch (Exception) { /* speculative read failure never becomes foreground success or failure */ }
                    finally {
                        lock (state) {
                            if (ReferenceEquals(prefetch, cts)) prefetch = null;
                            cts.Dispose();
                        }
                        cache.PrefetchSlot.Release();
                    }
                });
            }
        }
        private void CancelPrefetchLocked() { if (prefetch != null) prefetch.Cancel(); }
        private void CloseForeground()
        {
            if (foreground != null) { try { foreground.Dispose(); } catch { } foreground = null; }
            foregroundEpoch = -1;
        }
        public void Dispose()
        {
            lock (state) { if (disposed) return; disposed = true; CancelPrefetchLocked(); }
            // Do not wait holding the file-system handle lock. Cancellation closes only a read socket.
            var active = foreground;
            if (active != null) active.CancelVideoRead();
            if (Monitor.TryEnter(demand, 0)) {
                try { CloseForeground(); }
                finally { Monitor.Exit(demand); }
            }
            cache.Forget(id);
        }
    }
}
