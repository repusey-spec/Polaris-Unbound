using System;
using System.Drawing;
using System.Threading;
using System.Windows.Forms;
using Fsp;
using Microsoft.Win32;

namespace TinyFtpDrive
{
    internal static class Program
    {
        private const string MutexName = "Local\\yongbongE.SingleInstance";

        [STAThread]
        private static void Main(string[] args)
        {
            if (args.Length == 3 && args[0] == "--self-test")
            {
                try { NativeSelfTest.Run(args[1], args[2]); Environment.Exit(0); }
                catch (Exception ex) { Console.Error.WriteLine(ex); Environment.Exit(1); }
                return;
            }
            bool created;
            using (var mutex = new Mutex(true, MutexName, out created))
            {
                if (!created)
                {
                    MessageBox.Show("yongbongE가 이미 실행 중입니다.\n설정은 작업표시줄 알림 영역 아이콘에서 열 수 있습니다.",
                        "yongbongE", MessageBoxButtons.OK, MessageBoxIcon.Information);
                    return;
                }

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
                else
                {
                    cfg.Save(Application.ExecutablePath);
                }

                try
                {
                    var context = new TrayAppContext(cfg);
                    try { Application.Run(context); }
                    finally { context.Shutdown(); }
                }
                catch (Exception ex)
                {
                    MessageBox.Show(
                        "yongbongE를 시작하지 못했습니다.\n\n" + ex.Message +
                        "\n\nWinFsp 2.x가 설치되어 있는지도 확인해 주세요.",
                        "yongbongE", MessageBoxButtons.OK, MessageBoxIcon.Error);
                }
            }
        }
    }

    internal sealed class TrayAppContext : ApplicationContext
    {
        private AppConfig _config;
        private NotifyIcon _tray;
        private FileSystemHost _host;
        private FtpFileSystem _fileSystem;
        private bool _shutdown;
        private System.Windows.Forms.Timer _startupTimer;
        private Control _ui;
        private int _videoMiB;
        private int _delay;
        private TransferNotice _notice;
        private const string PreferenceKey = @"Software\yongbongE\Hybrid";

        public TrayAppContext(AppConfig config)
        {
            _config = config;
            try
            {
                _delay = ReadPreference("StartupDelaySeconds", 0, 0, 60);
                _videoMiB = ReadPreference("RamBufferMiB", 16, 2, 64);
                _ui = new Control();
                var handle = _ui.Handle;
                BuildTray();
                SystemEvents.PowerModeChanged += OnPowerModeChanged;
                if (_delay == 0) MountDrive();
                else
                {
                    _startupTimer = new System.Windows.Forms.Timer { Interval = _delay * 1000 };
                    _startupTimer.Tick += (s,e) =>
                    {
                        _startupTimer.Stop();
                        try { MountDrive(); }
                        catch (Exception ex) { MessageBox.Show(ex.Message, "yongbongE", MessageBoxButtons.OK, MessageBoxIcon.Error); }
                    };
                    _startupTimer.Start();
                }
            }
            catch
            {
                Shutdown();
                throw;
            }
        }

        private void OnPowerModeChanged(object sender, PowerModeChangedEventArgs e)
        {
            if (e.Mode == PowerModes.Suspend)
                LightweightFtpClient.NotifyPowerTransition(false);
            else if (e.Mode == PowerModes.Resume)
                LightweightFtpClient.NotifyPowerTransition(true);
            else return;
            // Existing WinFsp host stays mounted; only invalidate read/network generation, never abort writes.
            try { _fileSystem?.OnPowerTransition(); } catch { }
        }

        private static int ReadPreference(string name, int fallback, int min, int max)
        {
            try {
                using (var key = Registry.CurrentUser.OpenSubKey(PreferenceKey)) {
                    object raw = key?.GetValue(name);
                    if (raw is int && (int)raw >= min && (int)raw <= max) return (int)raw;
                }
            } catch { }
            return fallback;
        }
        private void ShowPerformanceSettings()
        {
            using (var form = new Form { Text = "용봉E 성능 설정", Width = 460, Height = 225,
                FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false, MinimizeBox = false,
                StartPosition = FormStartPosition.CenterScreen })
            {
                var a = new Label { Text = "시작 지연 (초, 0 = 즉시)", Left = 16, Top = 19, Width = 275 };
                var delay = new NumericUpDown { Left = 305, Top = 16, Width = 100, Minimum = 0, Maximum = 60, Value = _delay };
                var b = new Label { Text = "전체 영상 RAM 캐시 상한 (MiB)", Left = 16, Top = 58, Width = 275 };
                var ram = new NumericUpDown { Left = 305, Top = 55, Width = 100, Minimum = 2, Maximum = 64, Value = _videoMiB };
                var help = new Label { Text = "영상 캐시는 재생할 때만 할당됩니다. 변경값은 다음 실행부터 적용됩니다.", Left = 16, Top = 95, Width = 405, Height = 40 };
                var ok = new Button { Text = "저장", Left = 232, Top = 141, Width = 82, DialogResult = DialogResult.OK };
                var cancel = new Button { Text = "취소", Left = 320, Top = 141, Width = 82, DialogResult = DialogResult.Cancel };
                form.Controls.AddRange(new Control[] { a, delay, b, ram, help, ok, cancel });
                form.AcceptButton = ok; form.CancelButton = cancel;
                if (form.ShowDialog() != DialogResult.OK) return;
                try {
                    using (var key = Registry.CurrentUser.CreateSubKey(PreferenceKey)) {
                        key.SetValue("StartupDelaySeconds", (int)delay.Value, RegistryValueKind.DWord);
                        key.SetValue("RamBufferMiB", (int)ram.Value, RegistryValueKind.DWord);
                    }
                    _delay = (int)delay.Value; _videoMiB = (int)ram.Value;
                    _tray?.ShowBalloonTip(1500, "yongbongE", "다음 실행부터 적용됩니다.", ToolTipIcon.Info);
                } catch (Exception ex) { MessageBox.Show(ex.Message); }
            }
        }
        private void OnTransferCompleted(string path, long size)
        {
            try { if (!_shutdown && _ui != null) _ui.BeginInvoke(new Action(() => {
                if (_shutdown) return;
                if (_notice == null || _notice.IsDisposed) _notice = new TransferNotice();
                _notice.Confirm(path, size);
            })); } catch { }
        }
        private void OnTransferFailed(string path)
        {
            try { if (!_shutdown && _ui != null) _ui.BeginInvoke(new Action(() =>
                _tray?.ShowBalloonTip(3000, "NAS 전송 실패", "임시 파일 보존: " + path, ToolTipIcon.Error))); } catch { }
        }

        private void BuildTray()
        {
            var menu = new ContextMenuStrip();
            menu.Items.Add("설정", null, (s, e) => ShowSettings());
            menu.Items.Add("시작 지연 / 영상 캐시 설정", null, (s, e) => ShowPerformanceSettings());
            menu.Items.Add("FTP 연결 초기화", null, (s, e) => ResetConnection());
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("종료", null, (s, e) => ExitApplication());

            _tray = new NotifyIcon
            {
                Icon = SystemIcons.Application,
                Text = "yongbongE 0.29 " + _config.DriveLetter,
                Visible = true,
                ContextMenuStrip = menu
            };
            _tray.DoubleClick += (s, e) => ShowSettings();
        }

        private void MountDrive()
        {
            UnmountDrive();
            _startupTimer?.Stop();
            _fileSystem = new FtpFileSystem(_config, _videoMiB);
            _fileSystem.TransferCompleted += OnTransferCompleted;
            _fileSystem.TransferFailed += OnTransferFailed;
            _host = new FileSystemHost(_fileSystem);

            string drive = AppConfig.NormalizeDriveLetter(_config.DriveLetter);
            // Fine-grained WinFsp dispatcher: slow MP3 property reads must never serialize ReadDirectory.
            int status = _host.MountEx(drive, 0, null, false, 0);
            if (status < 0)
            {
                _host.Dispose();
                _host = null;
                _fileSystem.Dispose();
                _fileSystem = null;
                throw new InvalidOperationException(
                    drive + " 드라이브를 마운트할 수 없습니다. 해당 문자가 이미 사용 중인지 확인해 주세요.\nNTSTATUS=0x" + status.ToString("X8"));
            }
        }

        private void UnmountDrive()
        {
            if (_host != null)
            {
                try { _host.Unmount(); } catch { }
                try { _host.Dispose(); } catch { }
                _host = null;
            }
            if (_fileSystem != null)
            {
                try { _fileSystem.Dispose(); } catch { }
                _fileSystem = null;
            }
        }

        private void ShowSettings()
        {
            using (var form = new SettingsForm(_config))
            {
                if (form.ShowDialog() != DialogResult.OK) return;
                if (!CanStopSafely()) return;
                AppConfig next = form.ResultConfig;
                next.Save(Application.ExecutablePath);
                _config = next;
                try
                {
                    MountDrive();
                    if (_tray != null) _tray.Text = "yongbongE 0.29 " + _config.DriveLetter;
                    _tray?.ShowBalloonTip(1500, "yongbongE",
                        "설정을 저장했습니다. " + _config.DriveLetter + "는 다음 접근 때 FTP에 연결합니다.", ToolTipIcon.Info);
                }
                catch (Exception ex)
                {
                    MessageBox.Show(ex.Message, "yongbongE", MessageBoxButtons.OK, MessageBoxIcon.Error);
                }
            }
        }

        private void ResetConnection()
        {
            _fileSystem?.ResetConnection();
            _tray?.ShowBalloonTip(1200, "yongbongE",
                "FTP 세션을 비웠습니다. 다음 " + _config.DriveLetter + " 접근 때 다시 연결합니다.", ToolTipIcon.Info);
        }

        private bool CanStopSafely()
        {
            if (_fileSystem == null || !_fileSystem.HasPendingWrites) return true;
            MessageBox.Show("NAS 전송 또는 열린 쓰기 작업이 있습니다. 파일을 닫고 전송 완료를 확인한 뒤 다시 시도하세요.", "yongbongE", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return false;
        }
        private void ExitApplication()
        {
            if (!CanStopSafely()) return;
            Shutdown();
            ExitThread();
        }

        protected override void ExitThreadCore()
        {
            Shutdown();
            base.ExitThreadCore();
        }

        public void Shutdown()
        {
            if (_shutdown) return;
            _shutdown = true;
            SystemEvents.PowerModeChanged -= OnPowerModeChanged;
            _startupTimer?.Dispose();
            UnmountDrive();
            if (_notice != null) _notice.Dispose();
            if (_ui != null) _ui.Dispose();
            if (_tray != null)
            {
                _tray.Visible = false;
                _tray.Dispose();
                _tray = null;
            }
        }
    }
    internal sealed class TransferNotice : Form
    {
        private readonly Label message;
        private readonly System.Windows.Forms.Timer timer;
        internal TransferNotice()
        {
            Text = "용봉E · NAS 전송"; FormBorderStyle = FormBorderStyle.FixedToolWindow;
            ShowInTaskbar = false; TopMost = true; StartPosition = FormStartPosition.Manual;
            Width = 380; Height = 124;
            var title = new Label { Text = "NAS 전송 성공", Dock = DockStyle.Top,
                Height = 33, Font = new Font(SystemFonts.MessageBoxFont, FontStyle.Bold),
                ForeColor = Color.DarkGreen, Padding = new Padding(12,0,0,0) };
            message = new Label { Dock = DockStyle.Fill, Padding = new Padding(12,4,8,8), AutoEllipsis = true };
            Controls.Add(message); Controls.Add(title);
            timer = new System.Windows.Forms.Timer { Interval = 1800 };
            timer.Tick += (s,e) => { timer.Stop(); Hide(); };
        }
        protected override bool ShowWithoutActivation { get { return true; } }
        internal void Confirm(string path, long size)
        {
            message.Text = path + "\n" + size.ToString("N0") + " bytes · 서버 응답 및 크기 확인";
            var bounds = Screen.PrimaryScreen.WorkingArea;
            Location = new Point(bounds.Right - Width - 12, bounds.Bottom - Height - 12);
            if (!Visible) Show();
            timer.Stop(); timer.Start();
        }
        protected override void Dispose(bool disposing) { if (disposing) timer.Dispose(); base.Dispose(disposing); }
    }
}
