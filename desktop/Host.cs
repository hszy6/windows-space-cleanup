using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using Obj = System.Collections.Generic.Dictionary<string, object>;

[assembly: AssemblyTitle("Windows Space Cleanup Desktop")]
[assembly: AssemblyVersion("ASSEMBLY_VERSION")]

sealed class Desktop : Form {
    static readonly string Home = AppDomain.CurrentDomain.BaseDirectory;
    static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 32 * 1024 * 1024 };
    readonly WebView2 view = new WebView2 { Dock = DockStyle.Fill };
    readonly NotifyIcon tray = new NotifyIcon();
    readonly bool test;
    bool capture;
    bool busy, cancellable, cancelled, en, started;
    Process worker;
    Obj pending;
    string ticket, summary;
    CoreWebView2 Web { get { return view.CoreWebView2; } }
    string T(string zh, string english) { return en ? english : zh; }

    [STAThread]
    static int Main(string[] args) {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        bool check = args.Length >= 1 && args[0] == "--self-test";
        if (check) Environment.ExitCode = 2;
        using (var window = new Desktop(check)) {
            window.capture = check && args.Length == 2 && args[1] == "--capture";
            Application.Run(window);
        }
        return Environment.ExitCode;
    }

    Desktop(bool check) {
        test = check;
        Text = "空间助手   ·   Windows Space Cleanup   " + Assembly.GetExecutingAssembly().GetName().Version.ToString(3);
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        StartPosition = FormStartPosition.CenterScreen;
        var area = Screen.PrimaryScreen.WorkingArea;
        using (var g = Graphics.FromHwnd(IntPtr.Zero)) {
            float scale = g.DpiX / 96f;
            int width = Math.Min((int)(1220 * scale), area.Width - (int)(48 * scale));
            int height = Math.Min((int)(810 * scale), area.Height - (int)(82 * scale));
            ClientSize = new Size(width, height);
            MinimumSize = new Size(Math.Min((int)(740 * scale), width), Math.Min((int)(500 * scale), height));
        }
        BackColor = Color.FromArgb(245,247,251);
        if (test) { ShowInTaskbar = false; Opacity = 0; }
        Controls.Add(view);
        tray.Icon = Icon;
        tray.Text = "空间助手 · Space Cleanup";
        tray.ContextMenuStrip = new ContextMenuStrip();
        tray.ContextMenuStrip.Items.Add("打开 / Open", null, (s,e) => Restore());
        tray.ContextMenuStrip.Items.Add("退出 / Exit", null, (s,e) => { Restore(); Close(); });
        tray.DoubleClick += (s,e) => Restore();
        FormClosing += (s,e) => {
            if (busy && e.CloseReason == CloseReason.UserClosing) {
                e.Cancel = true;
                MessageBox.Show(this, T("操作尚未完成。请等待，或先取消只读扫描。",
                    "Wait for the operation to finish or cancel the read-only scan first."), Text);
            }
        };
        FormClosed += (s,e) => { tray.Visible = false; tray.Dispose(); };
        Shown += Boot;
    }

    void Restore() {
        Show();
        if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
        Activate();
        tray.Visible = false;
    }

    async void Boot(object sender, EventArgs args) {
        try {
            CoreWebView2Environment.SetLoaderDllFolderPath(Home);
            view.CreationProperties = new CoreWebView2CreationProperties {
                UserDataFolder = Path.Combine(Home, "WebViewData"),
                IsInPrivateModeEnabled = true,
                AdditionalBrowserArguments = "--disable-background-networking --disable-features=msEdgeSidebarV2"
            };
            await view.EnsureCoreWebView2Async(null);
            view.AllowExternalDrop = false;
            var opts = Web.Settings;
            opts.AreDefaultContextMenusEnabled = false;
            opts.AreDevToolsEnabled = false;
            opts.AreHostObjectsAllowed = false;
            opts.AreDefaultScriptDialogsEnabled = false;
            opts.AreBrowserAcceleratorKeysEnabled = false;
            opts.IsGeneralAutofillEnabled = false;
            opts.IsPasswordAutosaveEnabled = false;
            opts.IsStatusBarEnabled = false;
            Web.NewWindowRequested += (s,e) => e.Handled = true;
            Web.DownloadStarting += (s,e) => e.Cancel = true;
            Web.PermissionRequested += (s,e) => e.State = CoreWebView2PermissionState.Deny;
            Web.NavigationStarting += (s,e) => {
                if (started || (e.Uri != "about:blank" && !e.Uri.StartsWith("data:text/html",StringComparison.Ordinal))) e.Cancel = true;
                else started = true;
            };
            Web.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
            Web.WebResourceRequested += (s,e) => {
                if (!e.Request.Uri.StartsWith("about:", StringComparison.Ordinal))
                    e.Response = Web.Environment.CreateWebResourceResponse(null,403,"Blocked","");
            };
            Web.WebMessageReceived += (s,e) => {
                if (!started || e.Source != "about:blank") return;
                string json = e.WebMessageAsJson;
                // Leave WebView's callback before opening any native modal dialog.
                BeginInvoke(new Action(() => Receive(json)));
            };
            using (var reader = new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("app.html")))
                Web.NavigateToString(reader.ReadToEnd());
            if (test) {
                await Task.Delay(25000);
                if (!IsDisposed && !busy) Close();
            }
        } catch(Exception ex) {
            Environment.ExitCode = 3;
            if (!test) MessageBox.Show(this, "无法加载桌面界面。请核对 Edge WebView2 运行时和目录写入权限。\n" + ex.Message, Text);
            Close();
        }
    }

    static string Field(Obj data, string key) {
        object val;
        return data.TryGetValue(key, out val) && val != null ? val.ToString() : "";
    }

    void Send(object packet) { Web.PostWebMessageAsJson(Json.Serialize(packet)); }
    bool Confirm(string text) {
        return MessageBox.Show(this, text, T("确认操作 · 空间助手","Confirm · Space Cleanup"),
            MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) == DialogResult.Yes;
    }

    static readonly Obj Verbs = new Obj {
        {"release-originals","核实并释放原件 / Reclaim originals"}, {"restore-originals","恢复原件 / Restore originals"},
        {"apply-rules","应用存储规范 / Apply storage rules"}, {"undo-rules","撤销上批设置 / Undo storage rules"},
        {"goal-step","执行目标方案中的单项 / Apply one step"}, {"unstage","恢复暂存文件 / Restore downloads"},
        {"clean","移入隔离区 / Quarantine"}, {"restore","恢复文件 / Restore"}, {"purge","永久清除隔离副本 / Permanently purge"},
        {"repair","清理已核实的中断副本 / Repair"}, {"move","迁移并建立联接 / Move"}, {"resume","继续迁移 / Resume"},
        {"rollback","回滚迁移 / Roll back"}, {"release","永久删除保留的原件 / Permanently release originals"},
        {"recover","恢复中断的切换 / Recover"}
    };

    string Description(Obj request, Obj result) {
        var verb = Field(request,"verb");
        var label = Verbs[verb].ToString();
        if (verb=="release-originals" || verb=="restore-originals")
            return label+"\n\n"+Field(result,"summary")+"\n\n"+
                T("仅执行这一项，是否确认？","Continue with just this item?");
        if (verb=="apply-rules" || verb=="undo-rules")
            return (verb == "apply-rules" ? T("确认优化存储", "Optimize storage") : T("确认撤销", "Undo changes"))+"\n\n"+Field(result,"summary")+"\n\n"+
                T("仅执行上述操作。确认继续吗？","Continue with the listed changes?");
        if (Field(result,"action")=="stage")
            label = T("跨盘暂存选中的下载文件。校验后会移除原件，暂存区可能是唯一副本。",
                      "Stage selected downloads. After verification, originals are removed. Stored files may be your only copy.");
        var keys = new []{"source","destination","original","backup","group","path","quarantine_dir","batch"};
        var names = new []{"原路径","目标路径","保留原件","备份位置","分组","来源","隔离区","批次"};
        for (int i=0; i<keys.Length; i++) {
            var value=Field(result,keys[i]);
            if (value!="") label += "\n" + T(names[i],keys[i]) + "   " + value;
        }
        var n = Field(result, result.ContainsKey("count") ? "count" : "files");
        return label + "\n\n" + n + T(" 项，"," items, ") + Field(result,"bytes") + " bytes\n" +
            T("确认执行已预览的操作吗？","Apply the previewed operation?");
    }

    async void Receive(string json) {
        if (json.Length > 65536) {
            if (!busy) Send(new { error=T("输入过长，请缩短路径。","Input too long. Shorten the path.") });
            return;
        }
        Obj q;
        try { q = Json.Deserialize<Obj>(json); } catch { return; }
        if (q == null) return;
        string op = Field(q,"op");
        if (op == "cancel") {
            if (cancellable && worker != null) {
                try { if (!worker.HasExited) { worker.Kill(); cancelled = true; } }
                catch (InvalidOperationException) {} catch (System.ComponentModel.Win32Exception) {}
            }
            return;
        }
        if (op == "dismiss" && !busy) { pending = null; ticket = null; summary = null; return; }
        if (op == "tray") { if (!test) { tray.Visible = true; Hide(); } return; }
        if (op == "ready") {
            if (test && !busy) {
                try {
                    await Task.Delay(350);
                    if (await Web.ExecuteScriptAsync("!!document.querySelector('[data-storage-home]') && !document.querySelector('[data-value=clean]') && !document.querySelector('dialog[open]')") != "true")
                        throw new InvalidOperationException();
                    if (capture) {
                        using (var stream = new FileStream(Path.Combine(Home,"overview.png"),FileMode.CreateNew))
                            await Web.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,stream);
                    }
                    Environment.ExitCode = 0;
                } catch { Environment.ExitCode = 4; }
                Close();
            }
            return;
        }
        if (busy || (test && op != "rules")) return;
        busy = true;
        cancelled = false;
        en = Field(q,"lang") == "en";
        try {
            string token = null, output = null;
            if (op == "apply") {
                if (pending == null || ticket == null) throw new InvalidOperationException(T("请重新预览","Preview again"));
                q = pending;
                token = ticket;
                pending = null; ticket = null;
                if (!Confirm(summary)) { Send(new { cancelled=true }); return; }
            } else { pending = null; ticket = null; }
            switch (op) {
            case "copy-location":
                string location = Field(q,"path");
                if (location.Length > 512 || !System.Text.RegularExpressions.Regex.IsMatch(location, @"^[a-zA-Z]:\\") ||
                    location.IndexOfAny(Path.GetInvalidPathChars()) >= 0 ||
                    !String.Equals(location, Path.GetFullPath(location), StringComparison.OrdinalIgnoreCase))
                    throw new ArgumentException("Invalid local folder");
                Clipboard.SetText(location);
                Send(new { result=new { copied=true } });
                return;
            case "pick":
                using (var picker = new FolderBrowserDialog { ShowNewFolderButton = false,
                    Description = T("请选择本地文件夹","Choose a local folder") }) {
                    if (picker.ShowDialog(this) == DialogResult.OK) Send(new { result=new { path=picker.SelectedPath } });
                    else Send(new { cancelled=true });
                }
                return;
            case "rules-import":
                using (var import = new OpenFileDialog { Filter="JSON|*.json", RestoreDirectory=true }) {
                    if (import.ShowDialog(this) != DialogResult.OK) { Send(new { cancelled=true }); return; }
                    output = import.FileName;
                }
                break;
            case "rules-export":
                using (var export = new SaveFileDialog { Filter="JSON|*.json", FileName="StorageRules.json", RestoreDirectory=true }) {
                    if (export.ShowDialog(this) != DialogResult.OK) { Send(new { cancelled=true }); return; }
                    output = export.FileName;
                    if (File.Exists(output)) throw new IOException(T("请使用新文件名。","Choose a new name."));
                }
                break;
            case "export":
                using (var saver = new SaveFileDialog { Filter="HTML|*.html|Excel|*.xlsx|CSV|*.csv",
                        FileName="Space-" + DateTime.Now.ToString("yyyyMMdd-HHmmss"), RestoreDirectory=true }) {
                    if (saver.ShowDialog(this) != DialogResult.OK) { Send(new { cancelled=true }); return; }
                    output = saver.FileName;
                    if (File.Exists(output)) throw new IOException(T("请选择新文件名，不覆盖现有报告。","Choose a new filename."));
                }
                break;
            case "storage-watch":
                string watch = Field(q,"verb");
                if (watch != "status" && watch != "preview" &&
                    !Confirm(T("确认更改每日存储位置检查？","Change daily storage checks?") + "\n" +
                        (watch == "install" ? T("每天 ","Daily ") + Field(q,"at") : watch == "pause" ? T("暂停","Pause") :
                          watch == "resume" ? T("恢复","Resume") : T("关闭并移除检查任务","Remove check")) +
                        T("\n只检查已保存的规范并在本机提醒。不会移动文件或修改软件设置。",
                          "\nLocal checks and notifications only. Files and app settings stay in place."))) {
                    Send(new { cancelled=true }); return;
                }
                break;
            case "schedule":
                string action = Field(q,"verb");
                if (action != "status" && action != "preview" &&
                    !Confirm(T("确认更改当前用户的每日监控任务？","Change the current user's daily monitoring task?")
                        + "\nWindowsSpaceCleanup · " + action + " " + Field(q,"at") +
                        T("\n运行时会扫描、记录历史并生成报告。不会自动清理。","\nScans, records and reports only. No automatic cleanup."))) {
                    Send(new { cancelled=true }); return;
                }
                break;
            case "settings":
                if (!Confirm(T("保存设置？桌面版和命令行共用这些设置。","Save shared desktop and CLI preferences?"))) {
                    Send(new { cancelled=true }); return;
                }
                break;
            case "rules": case "rules-downloads": case "goal": case "inventory": case "tree": case "duplicates": case "groups":
                cancellable = true; break;
            case "apply": case "record": case "overview": case "appearance": case "recovery": case "verify": case "preview":
                break;
            default: throw new ArgumentException("Unsupported operation");
            }
            Obj data = await Run(q, token, output);
            if (cancelled) { Send(new { cancelled=true }); return; }
            if (op == "preview" && Field(data, "token") != "") {
                summary = Description(q,data);
                pending = q;
                ticket = Field(data,"token");
                data["canApply"] = true;
            }
            data.Remove("token");
            Send(new { result=data });
        } catch (Exception ex) {
            if (cancelled) Send(new { cancelled=true });
            else Send(new { error=ex.Message });
        } finally { busy = false; cancellable = false; worker = null; }
    }

    async Task<Obj> Run(Obj request, string token, string output) {
        var info = new ProcessStartInfo(Path.Combine(Home,"runtime","python.exe"),"-I -B desktop\\engine.py") {
            WorkingDirectory=Home, UseShellExecute=false, CreateNoWindow=true, RedirectStandardInput=true,
            RedirectStandardError=true, RedirectStandardOutput=true, StandardOutputEncoding=Encoding.UTF8,
            StandardErrorEncoding=Encoding.UTF8
        };
        using (var p=Process.Start(info)) {
            worker = p;
            var reader = p.StandardOutput.ReadToEndAsync();
            var buffer = Encoding.UTF8.GetBytes(Json.Serialize(new { request=request, token=token, output=output }));
            p.StandardInput.BaseStream.Write(buffer,0,buffer.Length);
            p.StandardInput.Close();
            string line;
            while ((line = await p.StandardError.ReadLineAsync()) != null) {
                if (line.StartsWith("{\"event\": \"progress\""))
                    Send(new { progress=Json.Deserialize<Obj>(line) });
            }
            string response = await reader;
            await Task.Run(() => p.WaitForExit());
            if (cancelled) return null;
            var envelope=Json.Deserialize<Obj>(response);
            if (envelope == null) throw new IOException(T("本地引擎没有返回结果。","No response from the local engine."));
            if (p.ExitCode != 0 || envelope.ContainsKey("error")) throw new IOException(Field(envelope,"error"));
            return (Obj)envelope["result"];
        }
    }
}
