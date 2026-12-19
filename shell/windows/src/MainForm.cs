// MainForm.cs — the native window for TLH-strata on Windows.

using System;
using System.Drawing;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace TLHStrata
{
    internal sealed class MainForm : Form
    {
        private readonly WebView2 view;
        private readonly MenuStrip menu;
        private Timer retryTimer;
        private bool shuttingDown;

        public MainForm()
        {
            Program.Trace("MainForm ctor");
            Text = "TLH-strata";
            // WinForms' CenterScreen mixes DIPs and physical pixels at 150%
            // scaling.  Work in physical pixels ourselves and go maximized when
            // the desired CSS-like 1280x860 (scaled) would not fit.
            AutoScaleMode = AutoScaleMode.None;
            Rectangle work = Screen.PrimaryScreen.WorkingArea;
            float scale;
            using (Graphics probe = CreateGraphics()) scale = probe.DpiX / 96f;
            int wantW = (int)Math.Round(1280 * scale);
            int wantH = (int)Math.Round(860 * scale);
            MinimumSize = new Size((int)Math.Round(900 * scale), (int)Math.Round(600 * scale));
            StartPosition = FormStartPosition.Manual;
            if (wantW >= work.Width || wantH >= work.Height)
            {
                WindowState = FormWindowState.Maximized;
            }
            else
            {
                Bounds = new Rectangle(work.Left + (work.Width - wantW) / 2, work.Top + (work.Height - wantH) / 2, wantW, wantH);
            }
            BackColor = Color.FromArgb(245, 247, 252);
            DoubleBuffered = true;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
            Program.Trace("before RestoreWindowBounds");
            try { RestoreWindowBounds(); } catch (Exception ex) { Program.Trace("restore ex: " + ex); }
            Program.Trace("after RestoreWindowBounds");

            menu = new MenuStrip();
            menu.BackColor = Color.FromArgb(251, 252, 255);
            menu.ForeColor = Color.FromArgb(30, 39, 62);
            menu.Padding = new Padding(8, 3, 8, 3);

            ToolStripMenuItem fileMenu = new ToolStripMenuItem("文件");
            ToolStripMenuItem openBrowser = new ToolStripMenuItem("在浏览器中打开");
            openBrowser.Click += delegate { Program.OpenExternal(Program.BaseUrl); };
            ToolStripMenuItem exitItem = new ToolStripMenuItem("退出");
            exitItem.Click += delegate { Close(); };
            fileMenu.DropDownItems.Add(openBrowser);
            fileMenu.DropDownItems.Add(new ToolStripSeparator());
            fileMenu.DropDownItems.Add(exitItem);

            ToolStripMenuItem viewMenu = new ToolStripMenuItem("查看");
            ToolStripMenuItem refresh = new ToolStripMenuItem("刷新");
            refresh.ShortcutKeys = Keys.F5;
            refresh.Click += delegate { ReloadPage(); };
            ToolStripMenuItem devtools = new ToolStripMenuItem("开发者工具");
            devtools.ShortcutKeys = Keys.F12;
            devtools.Click += delegate { OpenDevTools(); };
            viewMenu.DropDownItems.Add(refresh);
            viewMenu.DropDownItems.Add(devtools);

            ToolStripMenuItem helpMenu = new ToolStripMenuItem("帮助");
            ToolStripMenuItem about = new ToolStripMenuItem("关于 TLH-strata");
            about.Click += delegate
            {
                MessageBox.Show(this,
                    "TLH-strata v" + Program.AppVersion + "\r\n\r\n" +
                    "本地聊天客户端 · Strata 推理引擎。\r\n" +
                    "窗口只是一个原生外壳，页面由同目录下的 Python 后端提供。\r\n\r\n" +
                    "关闭窗口不会停止网页后端或 Strata；需要卸载模型请在页面控制台停止引擎。",
                    "关于 TLH-strata", MessageBoxButtons.OK, MessageBoxIcon.Information);
            };
            helpMenu.DropDownItems.Add(about);

            menu.Items.Add(fileMenu);
            menu.Items.Add(viewMenu);
            menu.Items.Add(helpMenu);
            MainMenuStrip = menu;

            view = new WebView2();
            view.Dock = DockStyle.Fill;
            view.DefaultBackgroundColor = Color.FromArgb(245, 247, 252);
            Controls.Add(view);
            Controls.Add(menu);

            Load += async delegate { Program.Trace("Load event"); await BootAsync(); };
            Shown += delegate { Program.Trace("Shown event"); };
            FormClosing += delegate { shuttingDown = true; if (retryTimer != null) retryTimer.Stop(); try { SaveBounds(); } catch { } };
            ResizeEnd += delegate { try { SaveBounds(); } catch { } };
        }

        private async Task BootAsync()
        {
            Program.Trace("BootAsync enter");
            try
            {
                Program.Trace("StateDir=" + Program.StateDir);
                string dataDir = Path.Combine(Program.StateDir, "WebView2");
                Directory.CreateDirectory(dataDir);
                CoreWebView2EnvironmentOptions options = new CoreWebView2EnvironmentOptions(
                    "--disable-background-timer-throttling --disable-renderer-backgrounding --disable-backgrounding-occluded-windows");
                CoreWebView2Environment env = await CoreWebView2Environment.CreateAsync(null, dataDir, options);
                await view.EnsureCoreWebView2Async(env);

                CoreWebView2 core = view.CoreWebView2;
                core.Settings.IsStatusBarEnabled = false;
                core.Settings.AreDevToolsEnabled = true;
                core.Settings.AreDefaultContextMenusEnabled = true;
                core.NavigationStarting += delegate (object sender, CoreWebView2NavigationStartingEventArgs e)
                {
                    if (Program.IsAppUrl(e.Uri)) return;
                    e.Cancel = true;
                    Program.OpenExternal(e.Uri);
                };
                core.NewWindowRequested += delegate (object sender, CoreWebView2NewWindowRequestedEventArgs e)
                {
                    e.Handled = true;
                    if (Program.IsAppUrl(e.Uri))
                    {
                        try { core.Navigate(e.Uri); } catch { }
                    }
                    else Program.OpenExternal(e.Uri);
                };
                core.NavigationCompleted += delegate (object sender, CoreWebView2NavigationCompletedEventArgs e)
                {
                    if (!e.IsSuccess) Program.Log("navigation failed: " + e.WebErrorStatus);
                };

                bool ready = await Program.EnsureBackendAsync();
                if (!ready)
                {
                    ShowProblem(Program.LastError);
                    return;
                }
#pragma warning disable 4014
                Task.Run(delegate { Program.EnsureStrata(); });
#pragma warning restore 4014
                core.Navigate(Program.BaseUrl);
            }
            catch (Exception ex)
            {
                Program.Log("boot failed: " + ex.ToString());
                Program.Trace("boot exception: " + ex.ToString());
                string hint = "无法初始化 WebView2。Windows 11 通常自带 WebView2 Runtime；较旧的 Windows 10 请安装 Microsoft Edge WebView2 Runtime。\r\n\r\n" + ex.Message;
                if (view.CoreWebView2 != null)
                {
                    ShowProblem(hint);
                }
                else
                {
                    MessageBox.Show(this, hint, "TLH-strata", MessageBoxButtons.OK, MessageBoxIcon.Error);
                }
            }
        }

        private void ReloadPage()
        {
            try
            {
                if (view.CoreWebView2 != null) view.CoreWebView2.Reload();
            }
            catch (Exception ex) { Program.Log("reload: " + ex.Message); }
        }

        private void OpenDevTools()
        {
            try
            {
                if (view.CoreWebView2 != null) view.CoreWebView2.OpenDevToolsWindow();
            }
            catch (Exception ex) { Program.Log("devtools: " + ex.Message); }
        }

        private static string EscapeHtml(string text)
        {
            if (text == null) return "";
            return text.Replace("&", "&amp;").Replace("<", "&lt;").Replace(">", "&gt;");
        }

        private void ShowProblem(string message)
        {
            if (view.CoreWebView2 == null) return;
            string html = "<!doctype html><html lang='zh-CN'><meta charset='utf-8'>" +
                "<title>TLH-strata</title><style>html,body{height:100%;margin:0}body{display:flex;align-items:center;justify-content:center;" +
                "background:#f5f7fc;color:#121827;font:14px/1.7 'Segoe UI','Microsoft YaHei',sans-serif}main{max-width:600px;padding:30px 34px;" +
                "background:#fff;border:1px solid rgba(20,31,58,.1);border-radius:20px;box-shadow:0 18px 50px rgba(31,44,94,.1)}h1{font-size:20px;margin:0 0 10px}" +
                "p{color:#465069;margin:8px 0}pre{white-space:pre-wrap;word-break:break-word;padding:12px 14px;background:#f4f6fc;border-radius:10px;color:#7a3c43;font:12px/1.65 Consolas,monospace}" +
                "small{color:#7d879d}</style><main><h1>TLH-strata 暂时无法打开</h1><p>" + EscapeHtml(message) +
                "</p><p><small>窗口每 3 秒会自动重试。也可以在终端运行 start.cmd 查看详细日志。</small></p></main></html>";
            try { view.CoreWebView2.NavigateToString(html); } catch { }
            if (retryTimer == null)
            {
                retryTimer = new Timer();
                retryTimer.Interval = 3000;
                retryTimer.Tick += async delegate
                {
                    if (shuttingDown) return;
                    retryTimer.Stop();
                    bool ready = await Program.EnsureBackendAsync();
                    if (ready)
                    {
                        try { view.CoreWebView2.Navigate(Program.BaseUrl); } catch { }
#pragma warning disable 4014
                        Task.Run(delegate { Program.EnsureStrata(); });
#pragma warning restore 4014
                    }
                    else
                    {
                        ShowProblem(Program.LastError);
                        if (!shuttingDown) retryTimer.Start();
                    }
                };
            }
            retryTimer.Start();
        }

        private static string BoundsFile
        {
            get { return Path.Combine(Program.StateDir, "window.txt"); }
        }

        private void RestoreWindowBounds()
        {
            if (!File.Exists(BoundsFile)) return;
            string[] p = File.ReadAllText(BoundsFile).Split(',');
            int w, h, x, y, state = 0;
            if (p.Length < 4 || !int.TryParse(p[0], out w) || !int.TryParse(p[1], out h)
                || !int.TryParse(p[2], out x) || !int.TryParse(p[3], out y)) return;
            if (p.Length > 4) int.TryParse(p[4], out state);
            if (w <= 0 || h <= 0) return;
            Rectangle area = Screen.FromPoint(new Point(x, y)).WorkingArea;
            int nw = Math.Min(w, area.Width);
            int nh = Math.Min(h, area.Height);
            int nx = Math.Min(Math.Max(x, area.Left), area.Right - nw);
            int ny = Math.Min(Math.Max(y, area.Top), area.Bottom - nh);
            StartPosition = FormStartPosition.Manual;
            Bounds = new Rectangle(nx, ny, nw, nh);
            if (state == 2) WindowState = FormWindowState.Maximized;
        }

        private void SaveBounds()
        {
            Rectangle r = WindowState == FormWindowState.Normal ? Bounds : RestoreBounds;
            if (r.Width <= 0 || r.Height <= 0) return;
            File.WriteAllText(BoundsFile, string.Format("{0},{1},{2},{3},{4}", r.Width, r.Height, r.Left, r.Top, (int)WindowState));
        }
    }
}
