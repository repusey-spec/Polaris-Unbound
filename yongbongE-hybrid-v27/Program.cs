using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;

namespace TinyFtpDrive
{
    internal static class Program
    {
        [STAThread]
        private static void Main()
        {
            bool created;
            using (var mutex = new Mutex(true, "Local\\yongbongE.SingleInstance", out created))
            {
                if (!created) { MessageBox.Show("용봉이가 이미 실행 중입니다. 기존 버전을 종료해 주세요."); return; }
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                AppConfig cfg = AppConfig.Load();
                if (!cfg.IsComplete)
                {
                    using (var form = new SettingsForm(cfg))
                    {
                        if (form.ShowDialog() != DialogResult.OK) return;
                        cfg = form.ResultConfig;
                        cfg.Save(Application.ExecutablePath);
                    }
                }
                using (var app = new HybridContext(cfg)) Application.Run(app);
            }
        }
    }

    internal sealed class HybridContext : ApplicationContext
    {
        private AppConfig config;
        private readonly NotifyIcon tray;
        private readonly Control ui;
        private readonly System.Windows.Forms.Timer delayed;
        private const string PreferenceKey = @"Software\yongbongE\Hybrid";
        private int startupDelaySeconds;
        private int readAheadMiB;
        private int ramBufferMiB;
        private readonly string exe = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "rclone.exe");
        private Process engine;
        private string endpoint, token;
        private bool busy, closing, sleeping;
        private int retries;
        private TransferNotice receipt;

        internal HybridContext(AppConfig cfg)
        {
            config = cfg;
            startupDelaySeconds = ReadPreference("StartupDelaySeconds", 0, 0, 60);
            readAheadMiB = ReadPreference("ReadAheadMiB", 16, 16, 128);
            ramBufferMiB = ReadPreference("RamBufferMiB", 16, 2, 64);
            ui = new Control();
            var handle = ui.Handle;
            var menu = new ContextMenuStrip();
            menu.Items.Add("설정", null, async (s,e) => await Settings());
            menu.Items.Add("시작 지연 / 영상 캐시 설정", null, (s,e) => ShowPerformanceSettings());
            menu.Items.Add("연결 확인 / 새로고침", null, async (s,e) => await Recover());
            menu.Items.Add("종료", null, async (s,e) => await Quit());
            tray = new NotifyIcon { Icon = SystemIcons.Application, ContextMenuStrip = menu,
                Text = "yongbongE Hybrid 0.28", Visible = true };
            tray.DoubleClick += async (s,e) => await Settings();
            delayed = new System.Windows.Forms.Timer { Interval = 1000 };
            delayed.Tick += async (s,e) => { delayed.Stop(); await Start(); };
            SystemEvents.PowerModeChanged += PowerChanged;
            if (startupDelaySeconds == 0) Post(async () => await Start());
            else
            {
                delayed.Interval = startupDelaySeconds * 1000;
                delayed.Start();
            }
        }

        private static int ReadPreference(string name, int fallback, int min, int max)
        {
            try
            {
                using (var key = Registry.CurrentUser.OpenSubKey(PreferenceKey))
                {
                    if (key == null) return fallback;
                    object raw = key.GetValue(name);
                    if (!(raw is int)) return fallback;
                    int n = (int)raw;
                    return n >= min && n <= max ? n : fallback;
                }
            }
            catch { return fallback; }
        }

        private void ShowPerformanceSettings()
        {
            if (closing) return;
            using (var form = new Form { Text = "용봉E 성능 설정", Width = 445, Height = 325,
                FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false, MinimizeBox = false,
                StartPosition = FormStartPosition.CenterScreen, ShowInTaskbar = false })
            {
                var delayLabel = new Label { Text = "프로그램 시작 후 마운트 지연 (초)", Left = 16, Top = 20, Width = 260 };
                var delay = new NumericUpDown { Left = 295, Top = 17, Width = 108, Minimum = 0, Maximum = 60, Value = startupDelaySeconds };
                var delayHelp = new Label { Text = "0초 = 즉시 비동기 마운트, 5초 등 직접 설정 가능", Left = 16, Top = 48, Width = 395 };
                var ramLabel = new Label { Text = "파일별 메모리 읽기 버퍼 (MiB)", Left = 16, Top = 84, Width = 260 };
                var ram = new NumericUpDown { Left = 295, Top = 81, Width = 108, Minimum = 2, Maximum = 64, Increment = 2, Value = ramBufferMiB };
                var ramHelp = new Label { Text = "기본 16 MiB. 열린 파일 수에 따라 RAM 사용량 증가", Left = 16, Top = 112, Width = 395 };
                var cacheLabel = new Label { Text = "영상 SSD 미리 읽기 (MiB)", Left = 16, Top = 145, Width = 260 };
                var cache = new NumericUpDown { Left = 295, Top = 142, Width = 108, Minimum = 16, Maximum = 128, Increment = 16, Value = readAheadMiB };
                var cacheHelp = new Label { Text = "SSD 미리 읽기 16 MiB = 기존 설정, 64 MiB 비교 시험 권장.\r\n저장값은 다음 프로그램 실행 또는 마운트부터 적용됩니다.", Left = 16, Top = 174, Width = 395, Height = 58 };
                var ok = new Button { Text = "저장", Left = 232, Top = 239, Width = 82, DialogResult = DialogResult.OK };
                var cancel = new Button { Text = "취소", Left = 320, Top = 239, Width = 82, DialogResult = DialogResult.Cancel };
                form.Controls.AddRange(new Control[] { delayLabel, delay, delayHelp, ramLabel, ram, ramHelp, cacheLabel, cache, cacheHelp, ok, cancel });
                form.AcceptButton = ok;
                form.CancelButton = cancel;
                if (form.ShowDialog() != DialogResult.OK) return;
                try
                {
                    using (var key = Registry.CurrentUser.CreateSubKey(PreferenceKey))
                    {
                        key.SetValue("StartupDelaySeconds", (int)delay.Value, RegistryValueKind.DWord);
                        key.SetValue("ReadAheadMiB", (int)cache.Value, RegistryValueKind.DWord);
                        key.SetValue("RamBufferMiB", (int)ram.Value, RegistryValueKind.DWord);
                    }
                    startupDelaySeconds = (int)delay.Value;
                    readAheadMiB = (int)cache.Value;
                    ramBufferMiB = (int)ram.Value;
                    Notify("설정 저장 완료. 마운트를 강제로 중단하지 않습니다. 다음 실행 시 적용됩니다.");
                }
                catch (Exception ex) { Notify("성능 설정 저장 실패: " + ex.Message, ToolTipIcon.Error); }
            }
        }

        private void Post(Action a)
        {
            try { if (!closing && !ui.IsDisposed) ui.BeginInvoke(a); }
            catch (InvalidOperationException) { }
        }

        private void Notify(string message, ToolTipIcon icon = ToolTipIcon.Info)
        {
            if (!closing) tray.ShowBalloonTip(1800, "yongbongE Hybrid", message, icon);
        }

        private static string Quote(string s) {
            // Windows command-line quoting, including trailing backslashes.
            return "\"" + Regex.Replace(s, @"(\\*)(""|$)", m =>
                m.Groups[1].Value + m.Groups[1].Value + (m.Groups[2].Value == "\"" ? "\\\"" : "")) + "\"";
        }

        private static string RandomToken()
        {
            var b = new byte[32];
            using (var rng = RandomNumberGenerator.Create()) rng.GetBytes(b);
            return Convert.ToBase64String(b);
        }

        private static string CacheKey(string identity)
        {
            using (var sha = SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(identity))).Replace("-", "").Substring(0,24);
        }

        private static string Obscure(string path, string password)
        {
            if (password.IndexOfAny(new[] { '\r', '\n' }) >= 0)
                throw new InvalidOperationException("FTP 암호에 줄바꿈을 사용할 수 없습니다.");
            using (var p = new Process())
            {
                p.StartInfo = new ProcessStartInfo(path, "obscure -") {
                    UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true,
                    RedirectStandardOutput = true, RedirectStandardError = true
                };
                p.Start();
                p.StandardInput.WriteLine(password);
                p.StandardInput.Close();
                if (!p.WaitForExit(5000)) { p.Kill(); throw new TimeoutException("Rclone 암호 처리 시간 초과"); }
                string value = p.StandardOutput.ReadToEnd().Trim();
                if (p.ExitCode != 0 || value.Length == 0) throw new InvalidOperationException("Rclone 암호 처리 실패");
                return value;
            }
        }

        private static string LocalEndpoint()
        {
            var listener = new TcpListener(IPAddress.Loopback, 0);
            listener.Start();
            try { return "127.0.0.1:" + ((IPEndPoint)listener.LocalEndpoint).Port; }
            finally { listener.Stop(); }
        }

        private Process Launch(AppConfig cfg, string address, string secret, int selectedReadAheadMiB, int selectedRamBufferMiB)
        {
            if (!File.Exists(exe)) throw new FileNotFoundException("공식 Rclone 실행 파일이 없습니다.", exe);
            string raw = cfg.Server.Trim();
            if (!raw.StartsWith("ftp://", StringComparison.OrdinalIgnoreCase)) raw = "ftp://" + raw;
            Uri server;
            if (!Uri.TryCreate(raw, UriKind.Absolute, out server) || server.Scheme != "ftp" ||
                String.IsNullOrWhiteSpace(server.Host) || server.UserInfo.Length != 0)
                throw new InvalidOperationException("FTP 서버 주소를 확인해 주세요.");
            string drive = AppConfig.NormalizeDriveLetter(cfg.DriveLetter);
            if (!Regex.IsMatch(drive, @"^[A-Za-z]:$")) throw new InvalidOperationException("드라이브 문자 오류");
            string key = CacheKey(server.Host.ToLowerInvariant() + ":" + server.Port + ":" + cfg.Username);
            string remote = "yb" + key.ToLowerInvariant();
            string cache = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "yongbongE", "HybridCache", key);
            Directory.CreateDirectory(cache);
            string args = "mount " + remote + ": " + drive +
                " --network-mode --volname yongbongE --config NUL --vfs-cache-mode full" +
                " --cache-dir " + Quote(cache) +
                " --buffer-size " + selectedRamBufferMiB + "M --vfs-read-ahead " + selectedReadAheadMiB + "M --vfs-read-chunk-size 4M --vfs-read-chunk-size-limit 32M" +
                " --dir-cache-time 5s --poll-interval 0 --vfs-write-back 0s" +
                " --vfs-cache-max-size 4G --vfs-cache-min-free-space 1G --vfs-cache-max-age 1h" +
                " --contimeout 5s --timeout 15s --low-level-retries 2 --transfers 2" +
                " --exclude " + Quote("**/#recycle/**") + " --exclude " + Quote("**/_DAV/**") +
                " --log-level INFO --log-format date,time" +
                " --rc --rc-addr " + address + " --rc-user hybrid";
            var p = new Process { StartInfo = new ProcessStartInfo(exe, args) {
                UseShellExecute = false, CreateNoWindow = true, RedirectStandardError = true, RedirectStandardOutput = true
            }, EnableRaisingEvents = true };
            var e = p.StartInfo.EnvironmentVariables;
            string prefix = "RCLONE_CONFIG_" + remote.ToUpperInvariant() + "_";
            e[prefix + "TYPE"] = "ftp";
            e[prefix + "HOST"] = server.Host;
            e[prefix + "PORT"] = server.Port.ToString();
            e[prefix + "USER"] = cfg.Username ?? "";
            e[prefix + "PASS"] = Obscure(exe, cfg.Password ?? "");
            e["RCLONE_RC_PASS"] = secret;
            p.ErrorDataReceived += (s,a) => { if (a.Data != null) Post(() => OnLog(a.Data)); };
            p.OutputDataReceived += (s,a) => { if (a.Data != null) Post(() => OnLog(a.Data)); };
            p.Exited += (s,a) => Post(() => OnExit(p));
            try { p.Start(); p.BeginErrorReadLine(); p.BeginOutputReadLine(); return p; }
            catch { p.Dispose(); throw; }
        }

        private async Task Start()
        {
            if (busy || sleeping || closing || (engine != null && !engine.HasExited)) return;
            busy = true;
            try
            {
                var previous = engine;
                engine = null;
                if (previous != null) previous.Dispose();
                endpoint = LocalEndpoint(); token = RandomToken();
                string address = endpoint, secret = token;
                AppConfig cfg = config;
                int selectedReadAheadMiB = readAheadMiB;
                int selectedRamBufferMiB = ramBufferMiB;
                engine = await Task.Run(() => Launch(cfg, address, secret, selectedReadAheadMiB, selectedRamBufferMiB));
                tray.Text = "yongbongE Hybrid " + config.DriveLetter;
                // RC startup may precede real mounting. Never announce completion here.
                await Task.Delay(2500);
                if (engine != null && !engine.HasExited)
                {
                    try { await Rc("vfs/stats"); retries = 0; }
                    catch { /* process still starting; leave it running */ }
                }
            }
            catch (Exception ex) { Notify("마운트 시작 실패: " + ex.Message, ToolTipIcon.Error); }
            finally { busy = false; }
        }

        private void OnExit(Process p)
        {
            if (p != engine || closing) return;
            if (sleeping) return;
            Notify("NAS 연결 프로그램이 종료되었습니다. 캐시는 보존됩니다.", ToolTipIcon.Warning);
            if (!busy && retries++ < 2) { delayed.Interval = 5000; delayed.Start(); }
        }

        private void OnLog(string line)
        {
            int copied = line.IndexOf(": Copied (", StringComparison.Ordinal);
            if (copied >= 0)
            {
                int info = line.IndexOf("INFO", StringComparison.Ordinal);
                string name = info >= 0 && copied >= info + 4 ? line.Substring(info, copied - info).Substring(4).Trim(' ', ':') : "파일";
                if (receipt == null || receipt.IsDisposed) receipt = new TransferNotice();
                receipt.Confirm(name);
            }
            else if (line.IndexOf("failed to transfer file from cache", StringComparison.OrdinalIgnoreCase) >= 0 ||
                     line.IndexOf("Writeback failed", StringComparison.OrdinalIgnoreCase) >= 0 ||
                     line.IndexOf("Release error", StringComparison.OrdinalIgnoreCase) >= 0)
                Notify("NAS 전송 실패. 원본을 확인하고 캐시를 삭제하지 마세요.", ToolTipIcon.Error);
        }

        private Task<string> Rc(string method)
        {
            string address = endpoint, secret = token;
            return Task.Run(() =>
            {
                var request = (HttpWebRequest)WebRequest.Create("http://" + address + "/" + method);
                request.Proxy = null;
                request.AllowAutoRedirect = false;
                request.Method = "POST";
                request.ContentType = "application/json";
                request.Timeout = 4000;
                request.ReadWriteTimeout = 4000;
                request.Headers[HttpRequestHeader.Authorization] = "Basic " +
                    Convert.ToBase64String(Encoding.UTF8.GetBytes("hybrid:" + secret));
                byte[] body = Encoding.UTF8.GetBytes("{}");
                request.ContentLength = body.Length;
                using (var stream = request.GetRequestStream()) stream.Write(body, 0, body.Length);
                using (var response = request.GetResponse())
                using (var reader = new StreamReader(response.GetResponseStream()))
                    return reader.ReadToEnd();
            });
        }

        private void PowerChanged(object sender, PowerModeChangedEventArgs args)
        {
            if (args.Mode == PowerModes.Suspend) Post(() => { sleeping = true; delayed.Stop(); });
            else if (args.Mode == PowerModes.Resume) Post(async () =>
            {
                sleeping = false;
                await Task.Delay(3500);
                await Recover();
            });
        }

        private async Task Recover()
        {
            if (closing || busy || sleeping) return;
            if (engine == null || engine.HasExited) { retries = 0; await Start(); return; }
            busy = true;
            try
            {
                await Rc("vfs/forget");
                await Rc("vfs/stats");
                // Do not equate an RC response with NAS connectivity.
                Notify("폴더 캐시 갱신 요청 완료. NAS는 다음 접근 때 확인됩니다.");
            }
            catch
            {
                Notify("연결 상태 확인 실패. 미전송 데이터 보호를 위해 강제 종료하지 않습니다.", ToolTipIcon.Warning);
            }
            finally { busy = false; }
        }

        private static bool Zero(string stats, string name)
        {
            return Regex.IsMatch(stats, "\"" + name + "\"\\s*:\\s*0(?:\\s*[,}])");
        }

        private async Task<bool> StopClean()
        {
            if (engine == null || engine.HasExited) return true;
            try
            {
                string status = await Rc("vfs/stats");
                if (!(Zero(status, "inUse") && Zero(status, "uploadsQueued") &&
                      Zero(status, "uploadsInProgress") && Zero(status, "erroredFiles")))
                {
                    Notify("열린 파일 또는 미전송 작업이 있습니다. 종료/설정 변경을 보류합니다.", ToolTipIcon.Warning);
                    return false;
                }
                try { await Rc("core/quit"); } catch { /* server may close the request when exiting */ }
                Process p = engine;
                bool ended = await Task.Run(() => p.WaitForExit(8000));
                if (!ended) { Notify("안전 종료 대기 시간 초과. 강제 종료하지 않습니다.", ToolTipIcon.Warning); return false; }
                p.Dispose(); engine = null;
                return true;
            }
            catch { Notify("전송 상태를 확인할 수 없어 종료를 보류합니다.", ToolTipIcon.Warning); return false; }
        }

        private async Task Settings()
        {
            if (busy || closing) return;
            using (var form = new SettingsForm(config))
            {
                if (form.ShowDialog() != DialogResult.OK) return;
                delayed.Stop(); busy = true;
                try
                {
                    if (!await StopClean()) return;
                    config = form.ResultConfig;
                    config.Save(Application.ExecutablePath);
                    retries = 0;
                }
                catch (Exception ex) { Notify(ex.Message, ToolTipIcon.Error); return; }
                finally { busy = false; }
            }
            await Start();
        }

        private async Task Quit()
        {
            if (busy || closing) return;
            delayed.Stop(); busy = true;
            try
            {
                if (!await StopClean()) return;
                closing = true;
                ExitThread();
            }
            finally { busy = false; }
        }

        protected override void Dispose(bool disposing)
        {
            closing = true;
            if (disposing)
            {
                SystemEvents.PowerModeChanged -= PowerChanged;
                delayed.Dispose();
                tray.Visible = false;
                tray.Dispose();
                if (receipt != null) receipt.Dispose();
                ui.Dispose();
                if (engine != null) engine.Dispose(); // never kill a transfer on disposal
            }
            base.Dispose(disposing);
        }
    }
    internal sealed class TransferNotice : Form
    {
        private readonly Label message;
        private readonly System.Windows.Forms.Timer timer;
        internal TransferNotice()
        {
            Text = "용봉E · NAS 전송";
            FormBorderStyle = FormBorderStyle.FixedToolWindow;
            ShowInTaskbar = false;
            TopMost = true;
            StartPosition = FormStartPosition.Manual;
            Width = 380; Height = 124;
            var title = new Label { Text = "NAS 전송 성공", Dock = DockStyle.Top,
                Height = 33, Font = new Font(SystemFonts.MessageBoxFont, FontStyle.Bold),
                ForeColor = Color.DarkGreen, TextAlign = ContentAlignment.MiddleLeft, Padding = new Padding(12,0,0,0) };
            message = new Label { Dock = DockStyle.Fill, Padding = new Padding(12,4,8,8),
                AutoEllipsis = true, TextAlign = ContentAlignment.MiddleLeft };
            Controls.Add(message); Controls.Add(title);
            timer = new System.Windows.Forms.Timer { Interval = 1800 };
            timer.Tick += (s,e) => { timer.Stop(); Hide(); };
        }
        protected override bool ShowWithoutActivation { get { return true; } }
        internal void Confirm(string name)
        {
            if (IsDisposed) return;
            message.Text = name + "\nRclone 서버 전송 성공 응답";
            var bounds = Screen.PrimaryScreen.WorkingArea;
            Location = new Point(bounds.Right - Width - 12, bounds.Bottom - Height - 12);
            if (!Visible) Show();
            timer.Stop(); timer.Start();
        }
        protected override void Dispose(bool disposing)
        {
            if (disposing) timer.Dispose();
            base.Dispose(disposing);
        }
    }
}
