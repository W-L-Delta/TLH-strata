// Program.cs — TLH-strata Windows native shell (WinForms + WebView2).
//
// This is deliberately only a shell: the page is served by the same local
// Python backend as in a browser.  If the backend is down the shell starts it
// hidden; if Strata is down it asks the backend to launch it once and then
// lets the page show progress.  No model or engine code lives in here.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace TLHStrata
{
    internal static class Program
    {
        internal const string AppVersion = "0.0.3";
        internal const int Port = 8097;
        internal const string BaseUrl = "http://127.0.0.1:8097/";
        internal const string StateUrl = BaseUrl + "api/state";
        internal const string StartStrataUrl = BaseUrl + "api/strata/start";
        internal static readonly string Root = FindRoot();
        internal static string LastError = "";

        private static string FindRoot()
        {
            string env = Environment.GetEnvironmentVariable("TLH_STRATA_ROOT");
            if (!string.IsNullOrEmpty(env) && Directory.Exists(env)) return Path.GetFullPath(env);
            string start = AppDomain.CurrentDomain.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar);
            DirectoryInfo dir = new DirectoryInfo(start);
            for (int i = 0; i < 7 && dir != null; i++, dir = dir.Parent)
            {
                if (File.Exists(Path.Combine(dir.FullName, "tlh_strata", "app.py"))
                    && File.Exists(Path.Combine(dir.FullName, "web", "index.html")))
                    return dir.FullName;
            }
            return start;
        }

        private static string stateDirCache;

        private static bool CanWriteStateDir(string dir)
        {
            Directory.CreateDirectory(dir);
            string probe = Path.Combine(dir, ".write-probe-" + Process.GetCurrentProcess().Id);
            File.WriteAllText(probe, "ok");
            File.Delete(probe);
            return true;
        }

        internal static string StateDir
        {
            get
            {
                if (!string.IsNullOrEmpty(stateDirCache)) return stateDirCache;
                // Normal runs use %LOCALAPPDATA%\TLH-strata.  The override is
                // useful for portable/testing setups and for a parent process
                // that restricts writes outside its workspace.
                string forced = Environment.GetEnvironmentVariable("TLH_STRATA_STATE_DIR");
                if (!string.IsNullOrEmpty(forced))
                {
                    stateDirCache = Path.GetFullPath(forced);
                    Directory.CreateDirectory(stateDirCache);
                    return stateDirCache;
                }
                string local = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "TLH-strata");
                try { if (CanWriteStateDir(local)) { stateDirCache = local; return stateDirCache; } } catch { }
                // A restricted parent (sandbox) may not allow writes to LOCALAPPDATA.
                // Keep the native shell useful by using the checkout's ignored cache,
                // then the system temp directory, instead of showing an access error.
                try
                {
                    string portable = Path.Combine(Root, ".cache", "native-state");
                    if (CanWriteStateDir(portable)) { stateDirCache = portable; return stateDirCache; }
                }
                catch { }
                stateDirCache = Path.Combine(Path.GetTempPath(), "TLH-strata");
                Directory.CreateDirectory(stateDirCache);
                return stateDirCache;
            }
        }

        internal static void Log(string message)
        {
            try
            {
                File.AppendAllText(Path.Combine(StateDir, "shell.log"),
                    DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "  " + message + Environment.NewLine,
                    new UTF8Encoding(false));
            }
            catch { }
        }

        [STAThread]
        private static void Main(string[] args)
        {
            Trace("main enter");
            if (!SingleInstance.TryAcquire())
            {
                SingleInstance.WakeExisting();
                return;
            }
            try
            {
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                Application.Run(new MainForm());
            }
            catch (Exception ex)
            {
                Log("fatal: " + ex.ToString());
                Trace("fatal: " + ex.ToString());
                MessageBox.Show("TLH-strata 启动失败：\r\n\r\n" + ex.Message, "TLH-strata",
                    MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
            finally
            {
                SingleInstance.Release();
            }
        }

        // Opt-in startup diagnostics: set TLH_STRATA_TRACE to a writable file.
        internal static void Trace(string message)
        {
            string path = Environment.GetEnvironmentVariable("TLH_STRATA_TRACE");
            if (string.IsNullOrEmpty(path)) return;
            try { File.AppendAllText(path, DateTime.Now.ToString("HH:mm:ss.fff") + " " + message + "\r\n"); } catch { }
        }

        internal static PythonCommand FindPython()
        {
            string forced = Environment.GetEnvironmentVariable("TLH_STRATA_PYTHON");
            if (!string.IsNullOrEmpty(forced) && File.Exists(forced))
                return new PythonCommand(forced, new string[0]);
            return PythonFinder.Find();
        }

        internal static string BackendArguments(PythonCommand py)
        {
            string options = "-m tlh_strata --port " + Port;
            if (py.Prefix.Length == 0) return options;
            return string.Join(" ", py.Prefix) + " " + options;
        }

        private static Dictionary<string, object> GetJson(string url, int timeoutMs)
        {
            try
            {
                HttpWebRequest req = (HttpWebRequest)WebRequest.Create(url);
                req.Method = "GET";
                req.Timeout = timeoutMs;
                req.ReadWriteTimeout = timeoutMs;
                req.Proxy = null;
                req.KeepAlive = false;
                using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                using (StreamReader reader = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
                {
                    if ((int)resp.StatusCode != 200) return null;
                    return MiniJson.ParseObject(reader.ReadToEnd());
                }
            }
            catch { return null; }
        }

        internal static bool ProbeBackend()
        {
            Dictionary<string, object> state = GetJson(StateUrl, 900);
            if (state == null) return false;
            object appRaw;
            if (!state.TryGetValue("app", out appRaw)) return false;
            Dictionary<string, object> app = appRaw as Dictionary<string, object>;
            return app != null && MiniJson.Str(app, "name") == "TLH-strata";
        }

        internal static bool PostJson(string url, string json, int timeoutMs)
        {
            try
            {
                HttpWebRequest req = (HttpWebRequest)WebRequest.Create(url);
                req.Method = "POST";
                req.ContentType = "application/json";
                req.Timeout = timeoutMs;
                req.ReadWriteTimeout = timeoutMs;
                req.Proxy = null;
                req.KeepAlive = false;
                byte[] body = Encoding.UTF8.GetBytes(json);
                req.ContentLength = body.Length;
                using (Stream stream = req.GetRequestStream()) stream.Write(body, 0, body.Length);
                using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                    return (int)resp.StatusCode >= 200 && (int)resp.StatusCode < 300;
            }
            catch { return false; }
        }

        // Start the normal local web backend hidden if it is not already ours.
        internal static async Task<bool> EnsureBackendAsync()
        {
            LastError = "";
            if (ProbeBackend()) return true;
            PythonCommand py = FindPython();
            if (py == null)
            {
                LastError = "找不到 Python（需要 Python 3.10+）。请安装 Python 并确保 pythonw.exe / python.exe 在 PATH，或设置 TLH_STRATA_PYTHON。";
                Log("backend not started: " + LastError);
                return false;
            }
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo(py.Exe, BackendArguments(py));
                psi.WorkingDirectory = Root;
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                psi.EnvironmentVariables["PYTHONUTF8"] = "1";
                Process.Start(psi);
                Log("started backend: " + py.Display + " (cwd " + Root + ")");
            }
            catch (Exception ex)
            {
                LastError = "启动本地网页后端失败（" + py.Display + "）：" + ex.Message;
                Log(LastError);
                return false;
            }
            for (int i = 0; i < 60; i++)
            {
                await Task.Delay(250);
                if (ProbeBackend()) return true;
            }
            LastError = "本地网页后端已尝试启动，但 15 秒内没有在 8097 端口就绪。请确认 Python 3.10+ 可用、端口 8097 未被其它程序占用；也可先运行 TLH-strata 的 start.cmd 查看日志。";
            Log("backend timeout: " + LastError);
            return false;
        }

        // Best effort: ask TLH-strata to launch Strata from its saved settings.
        // The POST returns immediately; downloading/loading is shown by the UI.
        internal static void EnsureStrata()
        {
            try
            {
                Dictionary<string, object> state = GetJson(StateUrl, 2500);
                if (state == null) return;
                object raw;
                if (!state.TryGetValue("strata", out raw)) return;
                Dictionary<string, object> strata = raw as Dictionary<string, object>;
                if (strata == null) return;
                if (MiniJson.Bool(strata, "connected") || MiniJson.Bool(strata, "busy")) return;
                PostJson(StartStrataUrl, "{}", 10000);
            }
            catch (Exception ex) { Log("ensure strata: " + ex.Message); }
        }

        internal static void OpenExternal(string uri)
        {
            try
            {
                Uri parsed;
                if (!Uri.TryCreate(uri, UriKind.Absolute, out parsed)) return;
                if (parsed.Scheme != Uri.UriSchemeHttp && parsed.Scheme != Uri.UriSchemeHttps) return;
                Process.Start(new ProcessStartInfo(parsed.AbsoluteUri) { UseShellExecute = true });
            }
            catch (Exception ex) { Log("open external: " + ex.Message); }
        }

        internal static bool IsAppUrl(string uri)
        {
            if (string.IsNullOrEmpty(uri)) return false;
            if (string.Equals(uri, "about:blank", StringComparison.OrdinalIgnoreCase)) return true;
            try
            {
                Uri u = new Uri(uri);
                return u.Scheme == Uri.UriSchemeHttp && u.Port == Port && u.IsLoopback;
            }
            catch { return false; }
        }
    }
}
