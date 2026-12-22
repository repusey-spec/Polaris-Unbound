using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;

namespace TinyFtpDrive
{
    internal sealed class RemoteEntry
    {
        public string Name;
        public string FullPath;
        public bool IsDirectory;
        public long Size;
        public DateTime ModifiedUtc;
    }

    internal sealed class FtpException : IOException
    {
        public int Code { get; }
        public FtpException(int code, string message) : base(message) { Code = code; }
    }

    // Distinguish a transient power-generation change from a closed file handle.
    internal sealed class ReadGenerationChangedException : IOException
    {
        internal ReadGenerationChangedException() : base("FTP read generation changed.") { }
    }

    internal sealed class LightweightFtpClient : IDisposable
    {
        private sealed class FtpResponse
        {
            public int Code;
            public string Text;
        }

        private sealed class CacheItem
        {
            public DateTime LoadedUtc;
            public DateTime ExpiresUtc;
            public List<RemoteEntry> Entries;
            public Dictionary<string, RemoteEntry> Index;
            public long EstimatedBytes;
        }

        internal sealed class ReadSession : IDisposable
        {
            private readonly LightweightFtpClient _owner;
            private LightweightFtpClient _client;
            private TcpClient _data;
            private NetworkStream _stream;
            private volatile bool _disposed;
            private bool _reusable;
            private volatile bool _cancelled;
            private readonly bool _video;
            private readonly int _generation;
            private readonly object _lifecycle = new object();

            public long Position { get; private set; }

            internal ReadSession(LightweightFtpClient owner, string remotePath, long offset, bool video = false)
            {
                _owner = owner;
                _video = video;
                _generation = Volatile.Read(ref PowerGeneration);
                // Video sessions have their own bounded timeouts and are never pooled for metadata or writes.
                _client = video ? new LightweightFtpClient(owner._server, owner._username, owner._password, false) : owner.BorrowOperationWorker();
                _client._videoRead = video;
                try
                {
                    lock (_client._sync)
                    {
                        _client.EnsureConnectedNoLock();
                        _data = _client.OpenPassiveNoLock();
                        if (offset > 0)
                        {
                            FtpResponse rest = _client.CommandRaw("REST " + offset.ToString(CultureInfo.InvariantCulture));
                            if (rest.Code != 350)
                                throw new FtpException(rest.Code, "FTP 서버가 REST 부분 읽기를 지원하지 않습니다. " + rest.Text);
                        }

                        FtpResponse start = _client.CommandRaw("RETR " + remotePath);
                        if (start.Code != 125 && start.Code != 150)
                            throw new FtpException(start.Code, start.Text);

                        _stream = _data.GetStream();
                        _stream.ReadTimeout = _video ? VideoIoTimeoutMs : StreamingReadTimeoutMs;
                        Position = offset;
                    }
                }
                catch
                {
                    Dispose();
                    throw;
                }
            }

            public byte[] ReadUpTo(int count)
            {
                if (_disposed) throw new ObjectDisposedException(nameof(ReadSession));
                if (_cancelled || _generation != Volatile.Read(ref PowerGeneration))
                    throw new ReadGenerationChangedException();
                if (count <= 0) return new byte[0];

                byte[] buffer = new byte[count];
                int total = 0;
                try
                {
                    while (total < count)
                    {
                        int n = _stream.Read(buffer, total, count - total);
                        if (n <= 0)
                        {
                            lock (_client._sync)
                                Require(_client.ReadResponse(), 226, 250);
                            _reusable = true;
                            break;
                        }
                        total += n;
                        Position += n;
                    }
                }
                catch
                {
                    Dispose();
                    throw;
                }

                if (_cancelled || _generation != Volatile.Read(ref PowerGeneration))
                    throw new ReadGenerationChangedException();
                if (total == buffer.Length) return buffer;
                byte[] trimmed = new byte[total];
                if (total > 0) System.Buffer.BlockCopy(buffer, 0, trimmed, 0, total);
                return trimmed;
            }

            internal bool IsUsable { get { return !_disposed && !_cancelled && _generation == Volatile.Read(ref PowerGeneration); } }

            public void CancelVideoRead()
            {
                lock (_lifecycle)
                {
                    if (_disposed) return;
                    _cancelled = true;
                    _reusable = false;
                    // Close only the dedicated read sockets; never touch an upload.
                    try { _data?.Close(); } catch { }
                    try { _client?._control?.Close(); } catch { }
                }
            }

            public void Dispose()
            {
                LightweightFtpClient worker;
                bool discard;
                lock (_lifecycle)
                {
                    if (_disposed) return;
                    _disposed = true;
                    try { _stream?.Dispose(); } catch { }
                    try { _data?.Close(); } catch { }
                    _stream = null;
                    _data = null;
                    worker = _client;
                    _client = null;
                    discard = _video || _cancelled || !_reusable;
                }
                _owner.UnregisterReadSession(this);
                _owner.ReturnOperationWorker(worker, discard);
            }
        }

        internal sealed class UploadSession : IDisposable
        {
            private readonly LightweightFtpClient _owner;
            private LightweightFtpClient _client;
            private TcpClient _data;
            private NetworkStream _stream;
            private string _finalPath;
            private readonly string _uploadPath;
            private readonly bool _directFinalPath;
            private bool _finished;
            private bool _disposed;

            public long Position { get; private set; }

            internal UploadSession(LightweightFtpClient owner, string remotePath, bool directFinalPath)
            {
                _owner = owner;
                _finalPath = NormalizePath(remotePath);
                _directFinalPath = directFinalPath;
                string parent = ParentPath(_finalPath);
                _uploadPath = directFinalPath
                    ? _finalPath
                    : CombinePath(parent, ".yongbonge-stream-" + Guid.NewGuid().ToString("N") + ".tmp");
                _client = owner.BorrowOperationWorker();

                try
                {
                    lock (_client._sync)
                    {
                        _client.EnsureConnectedNoLock();
                        _data = _client.OpenPassiveNoLock();
                        FtpResponse start = _client.CommandRaw("STOR " + _uploadPath);
                        if (start.Code != 125 && start.Code != 150)
                            throw new FtpException(start.Code, start.Text);
                        _stream = _data.GetStream();
                        _stream.WriteTimeout = StreamingWriteTimeoutMs;
                    }
                }
                catch
                {
                    Dispose();
                    throw;
                }
            }

            public void SetFinalPath(string remotePath)
            {
                if (_finished || _disposed) return;
                _finalPath = NormalizePath(remotePath);
            }

            public void Write(byte[] buffer, int offset, int count)
            {
                if (_disposed) throw new ObjectDisposedException(nameof(UploadSession));
                if (_finished) throw new InvalidOperationException("업로드 세션이 이미 완료되었습니다.");
                if (count <= 0) return;
                try
                {
                    _stream.Write(buffer, offset, count);
                    Position += count;
                }
                catch
                {
                    Dispose();
                    throw;
                }
            }

            public void Flush()
            {
                if (_disposed || _finished) return;
                _stream.Flush();
            }

            public void Finish()
            {
                if (_finished) return;
                if (_disposed) throw new ObjectDisposedException(nameof(UploadSession));

                try
                {
                    try { _stream?.Flush(); } catch { }
                    try { _stream?.Dispose(); } catch { }
                    try { _data?.Close(); } catch { }
                    _stream = null;
                    _data = null;

                    lock (_client._sync)
                    {
                        Require(_client.ReadResponse(), 226, 250);

                        // New files use RaiDrive-style direct STOR to the final path.
                        // The rename/backup path is only needed for atomic overwrite mode
                        // or if Windows renames an in-flight new file.
                        if (!string.Equals(_uploadPath, _finalPath, StringComparison.Ordinal))
                        {
                            string parent = ParentPath(_finalPath);
                            string token = Guid.NewGuid().ToString("N");
                            string backupPath = CombinePath(parent, ".yongbonge-stream-" + token + ".bak");
                            bool backupMade = false;
                            try
                            {
                                FtpResponse exists = _client.CommandRaw("RNFR " + _finalPath);
                                if (exists.Code == 350)
                                {
                                    Require(_client.CommandRaw("RNTO " + backupPath), 250);
                                    backupMade = true;
                                }
                                else if (exists.Code != 550)
                                    throw new FtpException(exists.Code, exists.Text);

                                Require(_client.CommandRaw("RNFR " + _uploadPath), 350);
                                Require(_client.CommandRaw("RNTO " + _finalPath), 250);

                                if (backupMade)
                                {
                                    try { Require(_client.CommandRaw("DELE " + backupPath), 250); }
                                    catch { }
                                }
                            }
                            catch
                            {
                                if (backupMade)
                                {
                                    try
                                    {
                                        _client.CommandRaw("RNFR " + backupPath);
                                        _client.CommandRaw("RNTO " + _finalPath);
                                    }
                                    catch { }
                                }
                                throw;
                            }
                        }
                    }

                    _finished = true;
                    _owner.InvalidateCache(_finalPath);
                    DisposeCore(false);
                }
                catch
                {
                    Dispose();
                    throw;
                }
            }

            public void Dispose()
            {
                if (_disposed) return;
                DisposeCore(!_finished);
            }

            private void DisposeCore(bool deleteUploadArtifact)
            {
                if (_disposed) return;
                _disposed = true;
                try { _stream?.Dispose(); } catch { }
                try { _data?.Close(); } catch { }
                _stream = null;
                _data = null;

                LightweightFtpClient worker = _client;
                _client = null;

                // A failed data connection can leave unread 426/226 replies on its control
                // channel. Cleanup through another pooled worker instead of trusting that
                // possibly desynchronized control connection.
                if (deleteUploadArtifact && !_owner._disposed)
                    _owner.TryDeleteFileNoThrow(_uploadPath);

                _owner.UnregisterUploadSession(this);
                _owner.ReturnOperationWorker(worker, deleteUploadArtifact);
            }
        }

        // RaiDrive-mode clean-room policy: preserve the observed Rebex timings and
        // retained-idle connection pool behavior before attempting any optimization.
        private const int VideoIoTimeoutMs = 3500;
        private bool _videoRead;
        private const int ConnectTimeoutMs = 100000;
        private const int ControlTimeoutMs = 100000;
        private const int DirectoryFirstDataTimeoutMs = 100000;
        private const int DirectoryTotalTimeoutMs = 100000;
        private const int MetadataReadTimeoutMs = 15000;
        private const int StreamingReadTimeoutMs = 100000;
        private const int StreamingWriteTimeoutMs = 100000;

        private const long MaxDirectoryCacheBytes = 4L * 1024 * 1024;
        private const int MaxRetainedOperationSessions = 6;

        private readonly object _sync = new object();
        private readonly object _dirCacheSync = new object();
        private readonly SemaphoreSlim _metadataReadSlots = new SemaphoreSlim(2, 2);
        private readonly string _server;
        private readonly string _username;
        private readonly string _password;
        private readonly Dictionary<string, CacheItem> _dirCache = new Dictionary<string, CacheItem>(StringComparer.OrdinalIgnoreCase);
        private readonly ConcurrentQueue<LightweightFtpClient> _operationWorkers = new ConcurrentQueue<LightweightFtpClient>();
        private long _dirCacheBytes;
        private long _directoryGeneration;
        private readonly Encoding _commandEncoding = new UTF8Encoding(false, false);
        private readonly Encoding _strictUtf8 = new UTF8Encoding(false, true);
        private readonly bool _enableReadPool;
        private readonly object _readSessionSync = new object();
        private readonly HashSet<ReadSession> _activeReadSessions = new HashSet<ReadSession>();
        private readonly object _writeSessionSync = new object();
        private readonly HashSet<UploadSession> _activeUploadSessions = new HashSet<UploadSession>();
        private bool _disposed;
        // A power transition invalidates idle sessions without touching active file handles.
        private static int PowerGeneration;
        private static long WakeDeadlineUtcTicks;
        private readonly int _powerGeneration = Volatile.Read(ref PowerGeneration);
        private bool _wakeMetadataConnect;

        internal static void NotifyPowerTransition(bool resumed)
        {
            Interlocked.Increment(ref PowerGeneration);
            Interlocked.Exchange(ref WakeDeadlineUtcTicks,
                resumed ? DateTime.UtcNow.AddSeconds(30).Ticks : 0L);
        }

        private static bool InWakeWindow
        {
            get { return DateTime.UtcNow.Ticks < Interlocked.Read(ref WakeDeadlineUtcTicks); }
        }

        // Read-only retries also cover requests that precede the Resume notification.
        // The budget limits scheduling of further attempts, not the duration of an
        // already-running synchronous FTP socket operation.
        private const int ReadRetryBudgetMs = 8000;
        private static readonly int[] ReadRetryDelaysMs = { 250, 750, 1500, 2500 };

        internal static bool IsRetryableReadFailure(Exception ex)
        {
            var ftp = ex as FtpException;
            if (ftp != null) return ftp.Code == 421 || ftp.Code == 425 || ftp.Code == 426;
            if (ex is ReadGenerationChangedException || ex is SocketException ||
                ex is TimeoutException || ex is EndOfStreamException) return true;
            return ex is IOException && ex.InnerException != null &&
                IsRetryableReadFailure(ex.InnerException);
        }

        private static bool WaitForReadRetry(Stopwatch clock, int failedAttempt)
        {
            if (failedAttempt >= ReadRetryDelaysMs.Length) return false;
            int delay = ReadRetryDelaysMs[failedAttempt];
            if (clock.ElapsedMilliseconds + delay >= ReadRetryBudgetMs) return false;
            Thread.Sleep(delay);
            return clock.ElapsedMilliseconds < ReadRetryBudgetMs;
        }

        internal static T RetryTransientRead<T>(Func<T> read)
        {
            Stopwatch clock = null;
            for (int attempt = 0; ; attempt++)
            {
                try { return read(); }
                catch (Exception ex) when (IsRetryableReadFailure(ex))
                {
                    if (clock == null) clock = Stopwatch.StartNew();
                    if (!WaitForReadRetry(clock, attempt)) throw;
                    TraceLog.Write("WAKE", "READ_RETRY attempt=" + (attempt + 2) +
                        " cause=" + ex.GetType().Name);
                }
            }
        }

        private static int NextTraceSessionId;
        private readonly int _traceId;

        private TcpClient _control;
        private NetworkStream _controlStream;
        private StreamReader _reader;
        private StreamWriter _writer;
        private string _host;
        private int _port;

        public LightweightFtpClient(AppConfig cfg)
            : this(cfg.Server, cfg.Username, cfg.Password ?? "", true)
        {
        }

        internal LightweightFtpClient(string server, string username, string password, bool enableReadPool)
        {
            _traceId = Interlocked.Increment(ref NextTraceSessionId);
            _server = server;
            _username = username;
            _password = password ?? "";
            _enableReadPool = enableReadPool;
            ParseServer(_server, out _host, out _port);
            TraceLog.Write("FTP", "S#" + _traceId + " NEW host=" + _host + ":" + _port + " root=" + _enableReadPool);

            // RaiDrive retained-idle pool is not an active-session semaphore.
            // Active FTP operations may create additional sessions when the queue is empty.
        }

        public void Dispose()
        {
            if (_disposed) return;
            TraceLog.Write("FTP", "S#" + _traceId + " DISPOSE");
            _disposed = true;
            lock (_sync) DisconnectNoLock();
            DisposeOperationWorkers();

            lock (_dirCacheSync)
            {
                _dirCache.Clear();
                _dirCacheBytes = 0;
            }

            if (_enableReadPool)
            {
                ReadSession[] sessions;
                lock (_readSessionSync) sessions = new List<ReadSession>(_activeReadSessions).ToArray();
                foreach (ReadSession session in sessions)
                {
                    try { session.Dispose(); } catch { }
                }
                UploadSession[] uploads;
                lock (_writeSessionSync) uploads = new List<UploadSession>(_activeUploadSessions).ToArray();
                foreach (UploadSession session in uploads)
                {
                    try { session.Dispose(); } catch { }
                }
            }
        }

        public void ResetConnection()
        {
            lock (_sync) DisconnectNoLock();
            DisposeOperationWorkers();

            lock (_dirCacheSync)
            {
                _dirCache.Clear();
                _dirCacheBytes = 0;
            }

            if (_enableReadPool)
            {
                ReadSession[] sessions;
                lock (_readSessionSync) sessions = new List<ReadSession>(_activeReadSessions).ToArray();
                foreach (ReadSession session in sessions)
                {
                    try { session.Dispose(); } catch { }
                }
                UploadSession[] uploads;
                lock (_writeSessionSync) uploads = new List<UploadSession>(_activeUploadSessions).ToArray();
                foreach (UploadSession session in uploads)
                {
                    try { session.Dispose(); } catch { }
                }
            }
        }

        public RemoteEntry Stat(string path)
        {
            path = NormalizePath(path);
            TraceLog.Write("STAT", "BEGIN path=" + path);
            if (path == "/")
            {
                TraceLog.Write("STAT", "ROOT path=/");
                return new RemoteEntry { Name = "", FullPath = "/", IsDirectory = true, Size = 0, ModifiedUtc = DateTime.UtcNow };
            }

            string parent = ParentPath(path);
            string leaf = LeafName(path);
            lock (_dirCacheSync)
            {
                CacheItem cached;
                RemoteEntry cachedEntry;
                if (_dirCache.TryGetValue(parent, out cached) &&
                    cached.ExpiresUtc > DateTime.UtcNow &&
                    cached.Index.TryGetValue(leaf, out cachedEntry))
                {
                    TraceLog.Write("STAT", "CACHE_HIT path=" + path + " dir=" + cachedEntry.IsDirectory + " size=" + cachedEntry.Size);
                    return CloneEntry(cachedEntry);
                }
            }

            Stopwatch sw = Stopwatch.StartNew();
            RemoteEntry fetched = FetchInfo(path);
            TraceLog.Write("STAT", "REMOTE_END path=" + path + " ms=" + sw.Elapsed.TotalMilliseconds.ToString("0.0", CultureInfo.InvariantCulture) +
                " result=" + (fetched == null ? "null" : (fetched.IsDirectory ? "DIR" : "FILE") + " size=" + fetched.Size));
            return fetched;
        }

        public RemoteEntry StatFresh(string path)
        {
            path = NormalizePath(path);
            if (path == "/") return Stat(path);
            return FetchInfo(path);
        }

        public List<RemoteEntry> List(string path)
        {
            path = NormalizePath(path);
            Stopwatch sw = Stopwatch.StartNew();
            TraceLog.Write("LIST", "BEGIN path=" + path);
            long epoch;
            lock (_dirCacheSync) epoch = _directoryGeneration;
            List<RemoteEntry> result = FetchDirectorySnapshot(path);
            TraceLog.Write("LIST", "FETCH_END path=" + path + " entries=" + result.Count +
                " ms=" + sw.Elapsed.TotalMilliseconds.ToString("0.0", CultureInfo.InvariantCulture));
            if (!StoreDirectorySnapshot(path, result, epoch))
            {
                lock (_dirCacheSync) epoch = _directoryGeneration;
                result = FetchDirectorySnapshot(path);
                if (!StoreDirectorySnapshot(path, result, epoch)) throw new IOException("Directory changed during enumeration; refresh again.");
            }
            return CloneEntries(result);
        }

        private bool StoreDirectorySnapshot(string path, List<RemoteEntry> result, long epoch)
        {
            var index = new Dictionary<string, RemoteEntry>(StringComparer.OrdinalIgnoreCase);
            long estimated = 256;
            foreach (RemoteEntry entry in result)
            {
                if (!index.ContainsKey(entry.Name))
                    index.Add(entry.Name, entry);
                estimated += 128L
                    + ((entry.Name == null ? 0 : entry.Name.Length) * 2L)
                    + ((entry.FullPath == null ? 0 : entry.FullPath.Length) * 2L);
            }

            CacheItem fresh = new CacheItem
            {
                LoadedUtc = DateTime.UtcNow,
                ExpiresUtc = DateTime.UtcNow.AddSeconds(3),
                Entries = CloneEntries(result),
                Index = index,
                EstimatedBytes = estimated
            };

            lock (_dirCacheSync)
            {
                if (epoch != _directoryGeneration) return false;
                CacheItem old;
                if (_dirCache.TryGetValue(path, out old))
                    _dirCacheBytes -= old.EstimatedBytes;
                _dirCache[path] = fresh;
                _dirCacheBytes += fresh.EstimatedBytes;
                TrimDirectoryCacheNoLock(path);
                return true;
            }
        }

        private RemoteEntry FetchInfo(string path)
        {
            return WithOperationWorker(worker => worker.GetInfoNoLock(path), true, true);
        }

        private List<RemoteEntry> FetchDirectorySnapshot(string path)
        {
            return WithOperationWorker(worker => worker.ListNoLock(path), true, true);
        }

        private T WithOperationWorker<T>(Func<LightweightFtpClient, T> operation, bool retryTransport, bool wakeMetadata = false)
        {
            Exception first = null;
            int attempts = retryTransport ? (wakeMetadata ? 5 : 2) : 1;
            Stopwatch readRetryClock = null;
            for (int attempt = 0; attempt < attempts; attempt++)
            {
                LightweightFtpClient worker = BorrowOperationWorker();
                try
                {
                    T result;
                    lock (worker._sync)
                    {
                        worker._wakeMetadataConnect = wakeMetadata && (InWakeWindow || readRetryClock != null);
                        try
                        {
                            worker.EnsureConnectedNoLock();
                            if (worker._wakeMetadataConnect && worker._control != null) {
                                worker._control.ReceiveTimeout = VideoIoTimeoutMs; worker._control.SendTimeout = VideoIoTimeoutMs;
                            }
                            result = operation(worker);
                        }
                        finally {
                            worker._wakeMetadataConnect = false;
                            if (worker._control != null) {
                                try { worker._control.ReceiveTimeout = ControlTimeoutMs; worker._control.SendTimeout = ControlTimeoutMs; } catch { }
                            }
                        }
                    }
                    ReturnOperationWorker(worker, false);
                    return result;
                }
                catch (Exception ex)
                {
                    ReturnOperationWorker(worker, true);
                    if (retryTransport && IsTransportFailure(ex))
                    {
                        if (wakeMetadata)
                        {
                            if (!IsRetryableReadFailure(ex)) throw;
                            if (readRetryClock == null) readRetryClock = Stopwatch.StartNew();
                            if (!WaitForReadRetry(readRetryClock, attempt)) throw;
                            TraceLog.Write("WAKE", "METADATA_RETRY attempt=" + (attempt + 2) +
                                " cause=" + ex.GetType().Name);
                            continue;
                        }
                        if (attempt + 1 < attempts)
                        {
                            if (first == null) first = ex;
                            continue;
                        }
                    }
                    throw;
                }
            }
            throw first ?? new IOException("FTP operation failed.");
        }

        private LightweightFtpClient BorrowOperationWorker()
        {
            LightweightFtpClient worker;
            while (_operationWorkers.TryDequeue(out worker))
            {
                if (worker != null && !worker._disposed && worker.IsReady)
                {
                    TraceLog.Write("POOL", "BORROW existing S#" + worker._traceId + " idle_after=" + _operationWorkers.Count);
                    return worker;
                }
                try { worker?.Dispose(); } catch { }
            }
            worker = new LightweightFtpClient(_server, _username, _password, false);
            TraceLog.Write("POOL", "BORROW new S#" + worker._traceId);
            return worker;
        }

        private bool IsReady
        {
            get
            {
                if (_disposed || _powerGeneration != Volatile.Read(ref PowerGeneration) ||
                    _control == null || !_control.Connected || _reader == null || _writer == null)
                    return false;
                // An idle FTP control socket must not have pending data or a FIN.
                // TcpClient.Connected alone reports the last observed state.
                try { return !_control.Client.Poll(0, SelectMode.SelectRead); }
                catch (SocketException) { return false; }
                catch (ObjectDisposedException) { return false; }
            }
        }

        private void ReturnOperationWorker(LightweightFtpClient worker, bool discard)
        {
            if (worker == null) return;
            if (!discard && !_disposed && worker.IsReady && _operationWorkers.Count < MaxRetainedOperationSessions)
            {
                _operationWorkers.Enqueue(worker);
                TraceLog.Write("POOL", "RETURN S#" + worker._traceId + " idle_now=" + _operationWorkers.Count);
                return;
            }
            TraceLog.Write("POOL", "DROP S#" + worker._traceId + " discard=" + discard + " ready=" + worker.IsReady);
            try { worker.Dispose(); } catch { }
        }

        private void DisposeOperationWorkers()
        {
            LightweightFtpClient worker;
            while (_operationWorkers.TryDequeue(out worker))
            {
                try { worker.Dispose(); } catch { }
            }
        }

        private static bool IsTransportFailure(Exception ex)
        {
            FtpException ftp = ex as FtpException;
            if (ftp != null)
                return ftp.Code == 421 || ftp.Code == 425 || ftp.Code == 426;
            return ex is SocketException || ex is TimeoutException ||
                   ex is EndOfStreamException || ex is IOException;
        }

        private void TrimDirectoryCacheNoLock(string keepPath)
        {
            while (_dirCacheBytes > MaxDirectoryCacheBytes)
            {
                string oldestKey = null;
                CacheItem oldest = null;
                foreach (KeyValuePair<string, CacheItem> pair in _dirCache)
                {
                    if (string.Equals(pair.Key, keepPath, StringComparison.OrdinalIgnoreCase)) continue;
                    if (oldest == null || pair.Value.LoadedUtc < oldest.LoadedUtc)
                    {
                        oldestKey = pair.Key;
                        oldest = pair.Value;
                    }
                }
                if (oldestKey == null) break;
                RemoveDirectoryCacheItemNoLock(oldestKey);
            }
        }

        private void RemoveDirectoryCacheItemNoLock(string path)
        {
            CacheItem item;
            if (_dirCache.TryGetValue(path, out item))
            {
                _dirCacheBytes -= item.EstimatedBytes;
                if (_dirCacheBytes < 0) _dirCacheBytes = 0;
                _dirCache.Remove(path);
            }
        }

        public void Download(string remotePath, string localPath)
        {
            remotePath = NormalizePath(remotePath);
            WithOperationWorker(worker =>
            {
                worker.TransferDownloadNoLock(remotePath, localPath);
                return 0;
            }, true);
        }

        public byte[] ReadRange(string remotePath, long offset, int maxLength)
        {
            remotePath = NormalizePath(remotePath);
            if (offset < 0) throw new ArgumentOutOfRangeException(nameof(offset));
            if (maxLength <= 0) return new byte[0];

            Stopwatch sw = Stopwatch.StartNew();
            TraceLog.Write("READRANGE", "BEGIN path=" + remotePath + " off=" + offset + " max=" + maxLength);
            byte[] result;
            bool metadata = maxLength <= 256 * 1024;
            if (metadata) _metadataReadSlots.Wait();
            try
            {
                result = WithOperationWorker(worker =>
                {
                    return worker.TransferReadRangeReusableNoLock(remotePath, offset, maxLength);
                }, metadata, metadata);
            }
            finally { if (metadata) _metadataReadSlots.Release(); }
            TraceLog.Write("READRANGE", "END path=" + remotePath + " off=" + offset + " got=" + result.Length +
                " ms=" + sw.Elapsed.TotalMilliseconds.ToString("0.0", CultureInfo.InvariantCulture));
            return result;
        }

        public ReadSession TryOpenReadSession(string remotePath, long offset)
        {
            remotePath = NormalizePath(remotePath);
            if (offset < 0) throw new ArgumentOutOfRangeException(nameof(offset));
            if (!_enableReadPool) throw new InvalidOperationException("읽기 세션은 루트 FTP 클라이언트에서만 열 수 있습니다.");

            ReadSession session = new ReadSession(this, remotePath, offset);
            lock (_readSessionSync) _activeReadSessions.Add(session);
            return session;
        }

        public ReadSession TryOpenVideoReadSession(string remotePath, long offset)
        {
            if (_disposed) throw new ObjectDisposedException(nameof(LightweightFtpClient));
            var session = new ReadSession(this, NormalizePath(remotePath), offset, true);
            lock (_readSessionSync)
            {
                if (_disposed) { session.Dispose(); throw new ObjectDisposedException(nameof(LightweightFtpClient)); }
                _activeReadSessions.Add(session);
            }
            return session;
        }

        internal void CancelVideoReads()
        {
            ReadSession[] sessions;
            lock (_readSessionSync) sessions = new List<ReadSession>(_activeReadSessions).ToArray();
            foreach (var session in sessions) session.CancelVideoRead();
            lock (_dirCacheSync) { _directoryGeneration++; _dirCache.Clear(); _dirCacheBytes = 0; }
        }

        private void UnregisterReadSession(ReadSession session)
        {
            if (!_enableReadPool) return;
            lock (_readSessionSync) _activeReadSessions.Remove(session);
        }

        public UploadSession TryOpenUploadSession(string remotePath, bool directFinalPath = false)
        {
            remotePath = NormalizePath(remotePath);
            if (!_enableReadPool) throw new InvalidOperationException("쓰기 세션은 루트 FTP 클라이언트에서만 열 수 있습니다.");

            UploadSession session = new UploadSession(this, remotePath, directFinalPath);
            lock (_writeSessionSync) _activeUploadSessions.Add(session);
            return session;
        }

        private void UnregisterUploadSession(UploadSession session)
        {
            if (!_enableReadPool) return;
            lock (_writeSessionSync) _activeUploadSessions.Remove(session);
        }

        private byte[] ReadRangeReusableDirect(string remotePath, long offset, int maxLength)
        {
            lock (_sync)
            {
                try
                {
                    EnsureConnectedNoLock();
                    return TransferReadRangeReusableNoLock(remotePath, offset, maxLength);
                }
                catch
                {
                    DisconnectNoLock();
                    throw;
                }
            }
        }

        public void Upload(string localPath, string remotePath)
        {
            remotePath = NormalizePath(remotePath);
            WithOperationWorker(worker =>
            {
                worker.TransferUploadNoLock(localPath, remotePath);
                return 0;
            }, true);
            InvalidateCache(remotePath);
        }

        public void UploadAtomic(string localPath, string remotePath)
        {
            remotePath = NormalizePath(remotePath);
            string parent = ParentPath(remotePath);
            string token = Guid.NewGuid().ToString("N");
            string tempPath = CombinePath(parent, ".yongbonge-" + token + ".tmp");
            string backupPath = CombinePath(parent, ".yongbonge-" + token + ".bak");

            WithOperationWorker(worker =>
            {
                worker.TransferUploadNoLock(localPath, tempPath);
                bool backupMade = false;
                try
                {
                    FtpResponse exists = worker.CommandRaw("RNFR " + remotePath);
                    if (exists.Code == 350)
                    {
                        Require(worker.CommandRaw("RNTO " + backupPath), 250);
                        backupMade = true;
                    }
                    else if (exists.Code != 550)
                        throw new FtpException(exists.Code, exists.Text);

                    Require(worker.CommandRaw("RNFR " + tempPath), 350);
                    Require(worker.CommandRaw("RNTO " + remotePath), 250);

                    if (backupMade)
                    {
                        try { Require(worker.CommandRaw("DELE " + backupPath), 250); }
                        catch { }
                    }
                    return 0;
                }
                catch
                {
                    try { worker.CommandRaw("DELE " + tempPath); } catch { }
                    if (backupMade)
                    {
                        try
                        {
                            worker.CommandRaw("RNFR " + backupPath);
                            worker.CommandRaw("RNTO " + remotePath);
                        }
                        catch { }
                    }
                    throw;
                }
            }, true);

            InvalidateCache(tempPath);
            InvalidateCache(remotePath);
        }

        public void MakeDirectory(string path)
        {
            path = NormalizePath(path);
            WithOperationWorker(worker =>
            {
                FtpResponse r = worker.CommandRaw("MKD " + path);
                Require(r, 257, 250);
                return 0;
            }, true);
            InvalidateCache(path);
        }

        internal void TryDeleteFileNoThrow(string path)
        {
            if (_disposed || string.IsNullOrEmpty(path)) return;
            path = NormalizePath(path);
            try
            {
                WithOperationWorker(worker =>
                {
                    FtpResponse r = worker.CommandRaw("DELE " + path);
                    Require(r, 250, 550);
                    return 0;
                }, true);
                InvalidateCache(path);
            }
            catch { }
        }

        public void DeleteFile(string path)
        {
            path = NormalizePath(path);
            WithOperationWorker(worker =>
            {
                FtpResponse r = worker.CommandRaw("DELE " + path);
                Require(r, 250);
                return 0;
            }, true);
            InvalidateCache(path);
        }

        public void RemoveDirectory(string path)
        {
            path = NormalizePath(path);
            WithOperationWorker(worker =>
            {
                FtpResponse r = worker.CommandRaw("RMD " + path);
                Require(r, 250);
                return 0;
            }, true);
            InvalidateCache(path);
        }

        public void Rename(string oldPath, string newPath)
        {
            oldPath = NormalizePath(oldPath);
            newPath = NormalizePath(newPath);
            WithOperationWorker(worker =>
            {
                FtpResponse a = worker.CommandRaw("RNFR " + oldPath);
                Require(a, 350);
                FtpResponse b = worker.CommandRaw("RNTO " + newPath);
                Require(b, 250);
                return 0;
            }, false);
            InvalidateCache(oldPath);
            InvalidateCache(newPath);
        }

        private T RunWithReconnectNoLock<T>(Func<T> operation)
        {
            EnsureConnectedNoLock();
            try
            {
                return operation();
            }
            catch (Exception ex) when (IsConnectionFailure(ex))
            {
                DisconnectNoLock();
                EnsureConnectedNoLock();
                return operation();
            }
        }

        private static bool IsConnectionFailure(Exception ex)
        {
            var ftp = ex as FtpException;
            if (ftp != null)
                return ftp.Code == 421 || ftp.Code == 425 || ftp.Code == 426;
            if (ex is SocketException || ex is TimeoutException || ex is EndOfStreamException)
                return true;
            if (ex is IOException && ex.InnerException != null)
                return IsConnectionFailure(ex.InnerException);
            return false;
        }

        private void EnsureConnectedNoLock()
        {
            if (_control != null && _control.Connected && _reader != null && _writer != null)
                return;

            TraceLog.Write("FTP", "S#" + _traceId + " CONNECT_BEGIN " + _host + ":" + _port);
            Stopwatch connectSw = Stopwatch.StartNew();
            ValidateCommandPart(_username);
            ValidateCommandPart(_password);

            // Only fresh, read-only metadata connections use short wake-up timeouts.
            int connectTimeout = (_videoRead || _wakeMetadataConnect) ? VideoIoTimeoutMs : ConnectTimeoutMs;
            int loginTimeout = (_videoRead || _wakeMetadataConnect) ? VideoIoTimeoutMs : ControlTimeoutMs;
            _control = ConnectTcp(_host, _port, connectTimeout);
            _control.ReceiveTimeout = loginTimeout;
            _control.SendTimeout = loginTimeout;
            _controlStream = _control.GetStream();
            _reader = new StreamReader(_controlStream, _commandEncoding, false, 1024, true);
            _writer = new StreamWriter(_controlStream, _commandEncoding, 1024, true) { NewLine = "\r\n", AutoFlush = true };

            FtpResponse welcome = ReadResponse();
            Require(welcome, 220);

            FtpResponse user = CommandRaw("USER " + _username);
            if (user.Code == 331 || user.Code == 332)
            {
                FtpResponse pass = CommandRaw("PASS " + _password);
                Require(pass, 230, 202);
            }
            else
                Require(user, 230);

            Require(CommandRaw("TYPE I"), 200);

            // FEAT/OPTS 실패 여부와 무관하게 이 앱은 경로/목록을 UTF-8로 처리한다.
            try { CommandRaw("FEAT"); } catch { }
            try { CommandRaw("OPTS UTF8 ON"); } catch { }
            _control.ReceiveTimeout = (_videoRead || _wakeMetadataConnect) ? VideoIoTimeoutMs : ControlTimeoutMs;
            _control.SendTimeout = (_videoRead || _wakeMetadataConnect) ? VideoIoTimeoutMs : ControlTimeoutMs;
            TraceLog.Write("FTP", "S#" + _traceId + " CONNECT_OK ms=" + connectSw.Elapsed.TotalMilliseconds.ToString("0.0", CultureInfo.InvariantCulture));
        }

        private void DisconnectNoLock()
        {
            if (_control != null || _reader != null || _writer != null)
                TraceLog.Write("FTP", "S#" + _traceId + " DISCONNECT");
            try { _writer?.Dispose(); } catch { }
            try { _reader?.Dispose(); } catch { }
            try { _controlStream?.Dispose(); } catch { }
            try { _control?.Close(); } catch { }
            _writer = null;
            _reader = null;
            _controlStream = null;
            _control = null;
        }

        private RemoteEntry GetInfoNoLock(string path)
        {
            TraceLog.Write("GETINFO", "S#" + _traceId + " BEGIN path=" + path);
            FtpResponse mlst = CommandRaw("MLST " + path);
            if (mlst.Code == 250)
            {
                RemoteEntry parsed = ParseMlstResponse(mlst.Text, path);
                if (parsed != null) return parsed;
            }
            else if (mlst.Code != 500 && mlst.Code != 501 && mlst.Code != 502 &&
                     mlst.Code != 504 && mlst.Code != 550)
                throw new FtpException(mlst.Code, mlst.Text);

            // Fallback for servers without MLST: SIZE identifies ordinary files.
            FtpResponse size = CommandRaw("SIZE " + path);
            if (size.Code == 213)
            {
                long len = 0;
                string[] parts = size.Text.Split(new[] { ' ', '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries);
                if (parts.Length > 1) long.TryParse(parts[1], NumberStyles.Integer, CultureInfo.InvariantCulture, out len);

                DateTime modified = DateTime.UtcNow;
                try
                {
                    FtpResponse mdtm = CommandRaw("MDTM " + path);
                    if (mdtm.Code == 213)
                    {
                        string[] mp = mdtm.Text.Split(new[] { ' ', '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries);
                        if (mp.Length > 1)
                        {
                            DateTime dt;
                            if (DateTime.TryParseExact(mp[1].Substring(0, Math.Min(14, mp[1].Length)),
                                "yyyyMMddHHmmss", CultureInfo.InvariantCulture,
                                DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal, out dt))
                                modified = dt;
                        }
                    }
                }
                catch { }

                return new RemoteEntry
                {
                    Name = LeafName(path),
                    FullPath = path,
                    IsDirectory = false,
                    Size = len,
                    ModifiedUtc = modified
                };
            }

            // Directory fallback: test CWD and restore the prior working directory.
            string previous = null;
            try
            {
                previous = GetCurrentDirectoryNoLock();
                FtpResponse cwd = CommandRaw("CWD " + path);
                if (cwd.Code == 250)
                {
                    return new RemoteEntry
                    {
                        Name = LeafName(path),
                        FullPath = path,
                        IsDirectory = true,
                        Size = 0,
                        ModifiedUtc = DateTime.UtcNow
                    };
                }
                if (cwd.Code == 550) return null;
                throw new FtpException(cwd.Code, cwd.Text);
            }
            finally
            {
                if (!string.IsNullOrEmpty(previous))
                {
                    try { CommandRaw("CWD " + previous); } catch { DisconnectNoLock(); }
                }
            }
        }

        private List<RemoteEntry> ListNoLock(string path)
        {
            string previous = null;
            TraceLog.Write("LIST", "S#" + _traceId + " ENTER path=" + path);
            try
            {
                previous = GetCurrentDirectoryNoLock();
                TraceLog.Write("LIST", "S#" + _traceId + " PWD=" + previous + " target=" + path);
                Require(CommandRaw("CWD " + path), 250);

                try
                {
                    byte[] payload = ReceiveDataCommandNoLock("MLSD", true);
                    string text;
                    try { text = _strictUtf8.GetString(payload); }
                    catch (DecoderFallbackException)
                    {
                        throw new FtpException(0, "FTP 서버의 디렉터리 목록이 UTF-8이 아닙니다. 파일명 깨짐 방지를 위해 표시를 중단했습니다.");
                    }
                    List<RemoteEntry> parsed = ParseMlsd(text, path);
                    TraceLog.Write("LIST", "S#" + _traceId + " MLSD_PARSED path=" + path + " bytes=" + payload.Length + " entries=" + parsed.Count);
                    return parsed;
                }
                catch (FtpException ex) when (ex.Code == 500 || ex.Code == 501 || ex.Code == 502 || ex.Code == 504)
                {
                    TraceLog.Write("LIST", "S#" + _traceId + " MLSD_UNSUPPORTED code=" + ex.Code + " -> LIST");
                    byte[] payload;
                    try { payload = ReceiveDataCommandNoLock("LIST -a", true); }
                    catch (FtpException listAEx)
                    {
                        TraceLog.Write("LIST", "S#" + _traceId + " LIST_A_FAIL code=" + listAEx.Code + " -> LIST");
                        payload = ReceiveDataCommandNoLock("LIST", true);
                    }

                    string text;
                    try { text = _strictUtf8.GetString(payload); }
                    catch (DecoderFallbackException)
                    {
                        throw new FtpException(0, "FTP 서버의 LIST 결과가 UTF-8이 아닙니다. 파일명 깨짐 방지를 위해 표시를 중단했습니다.");
                    }
                    List<RemoteEntry> parsed = ParseListFallback(text, path);
                    TraceLog.Write("LIST", "S#" + _traceId + " LIST_PARSED path=" + path + " bytes=" + payload.Length + " entries=" + parsed.Count);
                    return parsed;
                }
            }
            finally
            {
                if (!string.IsNullOrEmpty(previous))
                {
                    try
                    {
                        CommandRaw("CWD " + previous);
                        TraceLog.Write("LIST", "S#" + _traceId + " RESTORE_CWD=" + previous);
                    }
                    catch
                    {
                        TraceLog.Write("LIST", "S#" + _traceId + " RESTORE_CWD_FAIL");
                        DisconnectNoLock();
                    }
                }
            }
        }

        private string GetCurrentDirectoryNoLock()
        {
            FtpResponse r = CommandRaw("PWD");
            Require(r, 257);
            Match m = Regex.Match(r.Text, "\"((?:[^\"]|\"\")*)\"");
            if (!m.Success) return "/";
            return m.Groups[1].Value.Replace("\"\"", "\"");
        }

        private static RemoteEntry ParseMlstResponse(string text, string fullPath)
        {
            string[] lines = text.Replace("\r\n", "\n").Split(new[] { '\n' }, StringSplitOptions.RemoveEmptyEntries);
            foreach (string raw in lines)
            {
                string line = raw.Trim();
                if (line.StartsWith("250", StringComparison.Ordinal)) continue;
                int sp = line.IndexOf(' ');
                if (sp <= 0) continue;
                string facts = line.Substring(0, sp);
                string name = line.Substring(sp + 1).Trim();
                if (name.Length == 0) name = LeafName(fullPath);

                bool isDir = false;
                bool typeSeen = false;
                long size = 0;
                DateTime modified = DateTime.UtcNow;
                foreach (string part in facts.Split(new[] { ';' }, StringSplitOptions.RemoveEmptyEntries))
                {
                    int eq = part.IndexOf('=');
                    if (eq <= 0) continue;
                    string k = part.Substring(0, eq).ToLowerInvariant();
                    string v = part.Substring(eq + 1);
                    if (k == "type")
                    {
                        typeSeen = true;
                        isDir = v.StartsWith("dir", StringComparison.OrdinalIgnoreCase) ||
                                v.Equals("cdir", StringComparison.OrdinalIgnoreCase) ||
                                v.Equals("pdir", StringComparison.OrdinalIgnoreCase);
                    }
                    else if (k == "size")
                        long.TryParse(v, NumberStyles.Integer, CultureInfo.InvariantCulture, out size);
                    else if (k == "modify")
                    {
                        DateTime dt;
                        if (DateTime.TryParseExact(v.Substring(0, Math.Min(14, v.Length)),
                            "yyyyMMddHHmmss", CultureInfo.InvariantCulture,
                            DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal, out dt))
                            modified = dt;
                    }
                }
                if (!typeSeen) continue;
                return new RemoteEntry
                {
                    Name = LeafName(fullPath),
                    FullPath = fullPath,
                    IsDirectory = isDir,
                    Size = isDir ? 0 : size,
                    ModifiedUtc = modified
                };
            }
            return null;
        }

        private byte[] ReceiveDataCommandNoLock(string command, bool listing)
        {
            Stopwatch dataSw = Stopwatch.StartNew();
            TraceLog.Write("DATA", "S#" + _traceId + " BEGIN cmd=" + command + " listing=" + listing);
            using (TcpClient data = OpenPassiveNoLock())
            {
                FtpResponse start = CommandRaw(command);
                if (start.Code != 125 && start.Code != 150)
                    throw new FtpException(start.Code, start.Text);

                using (var ms = new MemoryStream())
                using (NetworkStream ns = data.GetStream())
                {
                    if (!listing)
                    {
                        ns.ReadTimeout = 10000;
                        ns.CopyTo(ms);
                    }
                    else
                    {
                        ns.ReadTimeout = _wakeMetadataConnect ? VideoIoTimeoutMs : DirectoryTotalTimeoutMs;
                        byte[] buffer = new byte[64 * 1024];
                        while (true)
                        {
                            int read = ns.Read(buffer, 0, buffer.Length);
                            if (read <= 0) break;
                            ms.Write(buffer, 0, read);
                        }
                    }

                    byte[] result = ms.ToArray();
                    FtpResponse done = ReadResponse();
                    TraceLog.Write("FTP", "S#" + _traceId + " << DATA_DONE " + done.Code + " " + done.Text);
                    Require(done, 226, 250);
                    TraceLog.Write("DATA", "S#" + _traceId + " END cmd=" + command + " bytes=" + result.Length +
                        " ms=" + dataSw.Elapsed.TotalMilliseconds.ToString("0.0", CultureInfo.InvariantCulture));
                    return result;
                }
            }
        }

        private void TransferDownloadNoLock(string remotePath, string localPath)
        {
            using (TcpClient data = OpenPassiveNoLock())
            {
                FtpResponse start = CommandRaw("RETR " + remotePath);
                if (start.Code != 125 && start.Code != 150)
                    throw new FtpException(start.Code, start.Text);

                using (NetworkStream ns = data.GetStream())
                using (FileStream fs = new FileStream(localPath, FileMode.Create, FileAccess.Write, FileShare.Read))
                {
                    ns.ReadTimeout = StreamingReadTimeoutMs;
                    ns.CopyTo(fs);
                }

                Require(ReadResponse(), 226, 250);
            }
        }

        private byte[] TransferReadRangeReusableNoLock(string remotePath, long offset, int maxLength)
        {
            TcpClient data = null;
            try
            {
                data = OpenPassiveNoLock();

                if (offset > 0)
                {
                    FtpResponse rest = CommandRaw("REST " + offset.ToString(CultureInfo.InvariantCulture));
                    if (rest.Code != 350)
                        throw new FtpException(rest.Code,
                            "FTP 서버가 REST 부분 읽기를 지원하지 않습니다. 대용량 파일 시킹에 REST 지원이 필요합니다. " + rest.Text);
                }

                FtpResponse start = CommandRaw("RETR " + remotePath);
                if (start.Code != 125 && start.Code != 150)
                    throw new FtpException(start.Code, start.Text);

                // 요청 길이보다 1바이트 더 읽어서 실제 EOF인지 부분 전송인지 구분한다.
                byte[] buffer = new byte[maxLength + 1];
                int total = 0;
                bool eof = false;
                using (NetworkStream ns = data.GetStream())
                {
                    ns.ReadTimeout = _wakeMetadataConnect ? VideoIoTimeoutMs : MetadataReadTimeoutMs;
                    while (total < buffer.Length)
                    {
                        int n = ns.Read(buffer, total, buffer.Length - total);
                        if (n <= 0)
                        {
                            eof = true;
                            break;
                        }
                        total += n;
                    }
                }
                data = null;

                if (eof)
                {
                    Require(ReadResponse(), 226, 250);
                }
                else
                {
                    // Explorer MP3 metadata probes stop RETR before EOF. Do not wait up to 3 seconds
                    // trying to resynchronize that control channel; discard it immediately.
                    DisconnectNoLock();
                }

                int resultLength = Math.Min(total, maxLength);
                if (resultLength == buffer.Length) return buffer;
                byte[] trimmed = new byte[resultLength];
                if (resultLength > 0) System.Buffer.BlockCopy(buffer, 0, trimmed, 0, resultLength);
                return trimmed;
            }
            finally
            {
                try { data?.Close(); } catch { }
            }
        }

        private bool ResyncAfterPartialReadNoLock()
        {
            if (_control == null || _writer == null || _reader == null) return false;

            int oldTimeout = _control.ReceiveTimeout;
            try
            {
                _control.ReceiveTimeout = 3000;

                // 데이터 소켓을 닫은 뒤 NOOP을 marker로 보내고, 전송 종료 응답(426/226 등)을
                // 모두 소모해서 NOOP의 200 응답까지 도달한 경우에만 이 제어 세션을 재사용한다.
                _writer.WriteLine("NOOP");
                for (int i = 0; i < 8; i++)
                {
                    FtpResponse r = ReadResponse();
                    if (r.Code == 200) return true;
                    if (r.Code == 225 || r.Code == 226 || r.Code == 250 ||
                        r.Code == 425 || r.Code == 426 || r.Code == 450 || r.Code == 451)
                        continue;
                    return false;
                }
                return false;
            }
            catch
            {
                return false;
            }
            finally
            {
                if (_control != null) _control.ReceiveTimeout = oldTimeout;
            }
        }

        private void TransferUploadNoLock(string localPath, string remotePath)
        {
            using (TcpClient data = OpenPassiveNoLock())
            {
                FtpResponse start = CommandRaw("STOR " + remotePath);
                if (start.Code != 125 && start.Code != 150)
                    throw new FtpException(start.Code, start.Text);

                using (FileStream fs = new FileStream(localPath, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
                using (NetworkStream ns = data.GetStream())
                {
                    ns.WriteTimeout = StreamingWriteTimeoutMs;
                    fs.CopyTo(ns);
                    ns.Flush();
                }

                Require(ReadResponse(), 226, 250);
            }
        }

        private TcpClient OpenPassiveNoLock()
        {
            FtpResponse epsv = CommandRaw("EPSV");
            if (epsv.Code == 229)
            {
                Match m = Regex.Match(epsv.Text, @"\(\|\|\|(\d+)\|\)");
                if (!m.Success) throw new FtpException(epsv.Code, "EPSV 응답을 해석할 수 없습니다: " + epsv.Text);
                return ConnectTcp(_host, int.Parse(m.Groups[1].Value, CultureInfo.InvariantCulture), (_videoRead || _wakeMetadataConnect) ? VideoIoTimeoutMs : ConnectTimeoutMs);
            }

            FtpResponse pasv = CommandRaw("PASV");
            Require(pasv, 227);
            Match p = Regex.Match(pasv.Text, @"(\d+),(\d+),(\d+),(\d+),(\d+),(\d+)");
            if (!p.Success) throw new FtpException(pasv.Code, "PASV 응답을 해석할 수 없습니다: " + pasv.Text);

            string ip = string.Join(".", p.Groups[1].Value, p.Groups[2].Value, p.Groups[3].Value, p.Groups[4].Value);
            int port = int.Parse(p.Groups[5].Value, CultureInfo.InvariantCulture) * 256 + int.Parse(p.Groups[6].Value, CultureInfo.InvariantCulture);
            if (ip == "0.0.0.0" || ip == "127.0.0.1") ip = _host;
            return ConnectTcp(ip, port, (_videoRead || _wakeMetadataConnect) ? VideoIoTimeoutMs : ConnectTimeoutMs);
        }

        private FtpResponse CommandRaw(string command)
        {
            ValidateCommandPart(command);
            string shown = command;
            if (shown.StartsWith("PASS ", StringComparison.OrdinalIgnoreCase)) shown = "PASS ******";
            else if (shown.StartsWith("USER ", StringComparison.OrdinalIgnoreCase)) shown = "USER <redacted>";
            TraceLog.Write("FTP", "S#" + _traceId + " >> " + shown);
            Stopwatch sw = Stopwatch.StartNew();
            _writer.WriteLine(command);
            FtpResponse r = ReadResponse();
            TraceLog.Write("FTP", "S#" + _traceId + " << " + r.Code + " " + r.Text +
                " ms=" + sw.Elapsed.TotalMilliseconds.ToString("0.0", CultureInfo.InvariantCulture));
            return r;
        }

        private FtpResponse ReadResponse()
        {
            string first = _reader.ReadLine();
            if (first == null) throw new EndOfStreamException("FTP 연결이 종료되었습니다.");
            if (first.Length < 3 || !char.IsDigit(first[0]) || !char.IsDigit(first[1]) || !char.IsDigit(first[2]))
                throw new IOException("잘못된 FTP 응답: " + first);

            int code = int.Parse(first.Substring(0, 3), CultureInfo.InvariantCulture);
            var sb = new StringBuilder(first);
            if (first.Length >= 4 && first[3] == '-')
            {
                string terminator = code.ToString("000", CultureInfo.InvariantCulture) + " ";
                while (true)
                {
                    string line = _reader.ReadLine();
                    if (line == null) throw new EndOfStreamException("FTP 다중행 응답 중 연결이 종료되었습니다.");
                    sb.Append('\n').Append(line);
                    if (line.StartsWith(terminator, StringComparison.Ordinal)) break;
                }
            }
            return new FtpResponse { Code = code, Text = sb.ToString() };
        }

        private static void Require(FtpResponse r, params int[] allowed)
        {
            foreach (int a in allowed) if (r.Code == a) return;
            throw new FtpException(r.Code, r.Text);
        }

        private static TcpClient ConnectTcp(string host, int port, int timeoutMs)
        {
            var c = new TcpClient();
            IAsyncResult ar = c.BeginConnect(host, port, null, null);
            try
            {
                if (!ar.AsyncWaitHandle.WaitOne(timeoutMs))
                {
                    c.Close();
                    throw new TimeoutException("FTP 연결 시간이 초과되었습니다.");
                }
                c.EndConnect(ar);
                return c;
            }
            catch
            {
                try { c.Close(); } catch { }
                throw;
            }
            finally
            {
                ar.AsyncWaitHandle.Close();
            }
        }

        private static void ParseServer(string input, out string host, out int port)
        {
            string s = (input ?? "").Trim();
            if (s.StartsWith("ftp://", StringComparison.OrdinalIgnoreCase)) s = s.Substring(6);
            int slash = s.IndexOf('/');
            if (slash >= 0) s = s.Substring(0, slash);
            port = 21;

            int colon = s.LastIndexOf(':');
            if (colon > 0 && colon < s.Length - 1)
            {
                int p;
                if (int.TryParse(s.Substring(colon + 1), NumberStyles.None, CultureInfo.InvariantCulture, out p) && p > 0 && p <= 65535)
                {
                    port = p;
                    s = s.Substring(0, colon);
                }
            }
            if (string.IsNullOrWhiteSpace(s)) throw new ArgumentException("FTP 주소가 비어 있습니다.");
            host = s;
        }

        private static void ValidateCommandPart(string value)
        {
            if (value != null && (value.IndexOf('\r') >= 0 || value.IndexOf('\n') >= 0))
                throw new ArgumentException("FTP 명령에는 줄바꿈 문자를 사용할 수 없습니다.");
        }

        public static string NormalizePath(string path)
        {
            if (string.IsNullOrEmpty(path) || path == "\\" || path == "/") return "/";
            string p = path.Replace('\\', '/');
            if (!p.StartsWith("/", StringComparison.Ordinal)) p = "/" + p;
            while (p.Contains("//")) p = p.Replace("//", "/");
            if (p.Length > 1 && p.EndsWith("/", StringComparison.Ordinal)) p = p.TrimEnd('/');
            ValidateCommandPart(p);
            return p;
        }

        public static string ParentPath(string path)
        {
            path = NormalizePath(path);
            if (path == "/") return "/";
            int i = path.LastIndexOf('/');
            return i <= 0 ? "/" : path.Substring(0, i);
        }

        public static string LeafName(string path)
        {
            path = NormalizePath(path);
            if (path == "/") return "";
            int i = path.LastIndexOf('/');
            return path.Substring(i + 1);
        }

        private static string CombinePath(string parent, string leaf)
        {
            parent = NormalizePath(parent);
            return parent == "/" ? "/" + leaf : parent + "/" + leaf;
        }

        private void InvalidateNoLock(string path)
        {
            InvalidateCache(path);
        }

        private void InvalidateCache(string path)
        {
            path = NormalizePath(path);
            string parent = ParentPath(path);
            lock (_dirCacheSync)
            {
                _directoryGeneration++;
                foreach (string key in new List<string>(_dirCache.Keys))
                    if (string.Equals(key, path, StringComparison.OrdinalIgnoreCase) || key.StartsWith(path.TrimEnd('/') + "/", StringComparison.OrdinalIgnoreCase))
                        RemoveDirectoryCacheItemNoLock(key);
                RemoveDirectoryCacheItemNoLock(parent);
            }
        }

        private static RemoteEntry CloneEntry(RemoteEntry e)
        {
            return new RemoteEntry
            {
                Name = e.Name,
                FullPath = e.FullPath,
                IsDirectory = e.IsDirectory,
                Size = e.Size,
                ModifiedUtc = e.ModifiedUtc
            };
        }

        private static List<RemoteEntry> CloneEntries(List<RemoteEntry> src)
        {
            var dst = new List<RemoteEntry>(src.Count);
            foreach (RemoteEntry e in src)
                dst.Add(new RemoteEntry { Name = e.Name, FullPath = e.FullPath, IsDirectory = e.IsDirectory, Size = e.Size, ModifiedUtc = e.ModifiedUtc });
            return dst;
        }

        private static List<RemoteEntry> ParseMlsd(string text, string parent)
        {
            var result = new List<RemoteEntry>();
            string[] lines = text.Replace("\r\n", "\n").Split(new[] { '\n' }, StringSplitOptions.RemoveEmptyEntries);
            foreach (string raw in lines)
            {
                int sp = raw.IndexOf(' ');
                if (sp <= 0 || sp >= raw.Length - 1) continue;
                string facts = raw.Substring(0, sp);
                string name = raw.Substring(sp + 1);
                if (name == "." || name == ".." || name.Length == 0) continue;

                bool isDir = false;
                long size = 0;
                DateTime modified = DateTime.UtcNow;
                string[] parts = facts.Split(new[] { ';' }, StringSplitOptions.RemoveEmptyEntries);
                foreach (string part in parts)
                {
                    int eq = part.IndexOf('=');
                    if (eq <= 0) continue;
                    string k = part.Substring(0, eq).ToLowerInvariant();
                    string v = part.Substring(eq + 1);
                    if (k == "type")
                    {
                        if (v == "cdir" || v == "pdir") { isDir = true; name = ""; break; }
                        isDir = v.StartsWith("dir", StringComparison.OrdinalIgnoreCase);
                    }
                    else if (k == "size") long.TryParse(v, NumberStyles.Integer, CultureInfo.InvariantCulture, out size);
                    else if (k == "modify")
                    {
                        DateTime dt;
                        if (DateTime.TryParseExact(v.Substring(0, Math.Min(14, v.Length)), "yyyyMMddHHmmss", CultureInfo.InvariantCulture,
                            DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal, out dt)) modified = dt;
                    }
                }
                if (name.Length == 0) continue;
                result.Add(new RemoteEntry
                {
                    Name = name,
                    FullPath = CombineRemote(parent, name),
                    IsDirectory = isDir,
                    Size = isDir ? 0 : size,
                    ModifiedUtc = modified
                });
            }
            result.Sort((a, b) => StringComparer.OrdinalIgnoreCase.Compare(a.Name, b.Name));
            return result;
        }

        private static List<RemoteEntry> ParseListFallback(string text, string parent)
        {
            var result = new List<RemoteEntry>();
            string[] lines = text.Replace("\r\n", "\n").Split(new[] { '\n' }, StringSplitOptions.RemoveEmptyEntries);
            Regex unix = new Regex(@"^(?<mode>[d-])\S*\s+\d+\s+\S+\s+\S+\s+(?<size>\d+)\s+\S+\s+\d{1,2}\s+(?:\d{2}:\d{2}|\d{4})\s+(?<name>.+)$");
            Regex win = new Regex(@"^\d{2}-\d{2}-\d{2,4}\s+\d{1,2}:\d{2}(?:AM|PM)?\s+(?<kind><DIR>|\d+)\s+(?<name>.+)$", RegexOptions.IgnoreCase);
            foreach (string line0 in lines)
            {
                string line = line0.TrimEnd('\r');
                string name = null;
                bool isDir = false;
                long size = 0;
                Match m = unix.Match(line);
                if (m.Success)
                {
                    isDir = m.Groups["mode"].Value == "d";
                    long.TryParse(m.Groups["size"].Value, out size);
                    name = m.Groups["name"].Value;
                }
                else
                {
                    m = win.Match(line);
                    if (m.Success)
                    {
                        string kind = m.Groups["kind"].Value;
                        isDir = kind.Equals("<DIR>", StringComparison.OrdinalIgnoreCase);
                        if (!isDir) long.TryParse(kind, out size);
                        name = m.Groups["name"].Value;
                    }
                }
                if (string.IsNullOrEmpty(name) || name == "." || name == "..") continue;
                result.Add(new RemoteEntry { Name = name, FullPath = CombineRemote(parent, name), IsDirectory = isDir, Size = isDir ? 0 : size, ModifiedUtc = DateTime.UtcNow });
            }
            result.Sort((a, b) => StringComparer.OrdinalIgnoreCase.Compare(a.Name, b.Name));
            return result;
        }

        private static string CombineRemote(string parent, string name)
        {
            parent = NormalizePath(parent);
            return parent == "/" ? "/" + name : parent + "/" + name;
        }
    }
}
