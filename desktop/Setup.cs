using System;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Diagnostics;
using System.Reflection;
using System.Security.AccessControl;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Windows.Forms;

[assembly: AssemblyTitle("Windows Space Cleanup Setup")]
[assembly: AssemblyVersion("ASSEMBLY_VERSION")]

sealed class Setup : Form {
    const string Product = "WindowsSpaceCleanup-PreviewPREVIEW_NUMBER";
    const string Digest = "ARCHIVE_DIGEST";
    const string Exe = "SpaceCleanup.exe";
    readonly TextBox dest = new TextBox();
    readonly CheckBox shortcut = new CheckBox();
    readonly Button install = new Button();
    readonly Label detail = new Label();
    string installed;

    [STAThread]
    static int Main(string[] args) {
        if (args.Length == 1 && args[0] == "--self-test") {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            // Write only to a fresh, private folder chosen by the test runner's TEMP.
            try {
                string parent = Path.GetTempPath();
                string dest = Path.Combine(parent, Product + "-" + Guid.NewGuid().ToString("N"));
                Extract(dest);
                TestLinks(parent,dest);
                if (!File.Exists(Path.Combine(dest, Exe))) return 2;
                using (var wizard = new Setup()) {
                    wizard.ShowInTaskbar = false;
                    wizard.Opacity = 0;
                    wizard.Show();
                    wizard.Update();
                    using (var bitmap = new Bitmap(wizard.Width,wizard.Height)) {
                        wizard.DrawToBitmap(bitmap,new Rectangle(0,0,wizard.Width,wizard.Height));
                        bitmap.Save(Path.Combine(dest,"setup-test.png"),System.Drawing.Imaging.ImageFormat.Png);
                    }
                }
                try { Extract(dest); } catch(IOException) { return 0; }
                return 3;
            } catch(Exception ex) { Console.Error.WriteLine(ex); return 1; }
        }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Setup());
        return 0;
    }

    static void CheckFolder(DirectoryInfo folder) {
        for (var d = folder; d != null; d = d.Parent)
            if (!d.Exists || (d.Attributes & FileAttributes.ReparsePoint) != 0)
                throw new IOException("请选择已存在、没有联接或符号链接的本地上级目录。");
    }

    static void Extract(string target) {
        var dst = new DirectoryInfo(target);
        if (!Path.IsPathRooted(target) || target.StartsWith("\\") || dst.Parent == null ||
            !String.Equals(dst.FullName,target,StringComparison.OrdinalIgnoreCase) ||
            target.Length > 155 || target.Substring(2).Contains(":") || target.Contains("%") ||
            target.EndsWith(".") || new DriveInfo(dst.Root.Name).DriveType != DriveType.Fixed)
            throw new IOException("请选择较短的本地固定磁盘路径。");
        CheckFolder(dst.Parent);
        if (dst.Exists || File.Exists(target)) throw new IOException("此目录已存在。请选择新目录，已有文件不会被覆盖。");
        using (var input = Assembly.GetExecutingAssembly().GetManifestResourceStream("app.zip"))
        using (var sha = SHA256.Create()) {
            var hash = BitConverter.ToString(sha.ComputeHash(input)).Replace("-","");
            if (hash != Digest) throw new IOException("内置程序包校验失败。");
            input.Position = 0;
            var acl = new DirectorySecurity();
            acl.SetAccessRuleProtection(true, false);
            var rights = InheritanceFlags.ContainerInherit | InheritanceFlags.ObjectInherit;
            foreach (var sid in new [] {WindowsIdentity.GetCurrent().User, new SecurityIdentifier("S-1-5-18"),
                     new SecurityIdentifier("S-1-5-32-544")})
                acl.AddAccessRule(new FileSystemAccessRule(sid, FileSystemRights.FullControl, rights,
                    PropagationFlags.None, AccessControlType.Allow));
            var stage = Directory.CreateDirectory(Path.Combine(dst.Parent.FullName, ".wsc-" + Guid.NewGuid().ToString("N")), acl);
            CheckFolder(stage);
            using (var zip = new ZipArchive(input,ZipArchiveMode.Read)) {
                foreach(var item in zip.Entries) {
                    string file = Path.GetFullPath(Path.Combine(stage.FullName, item.FullName));
                    if (!file.StartsWith(stage.FullName + "\\", StringComparison.OrdinalIgnoreCase) || item.FullName.Contains(":"))
                        throw new IOException("包内路径不正确。");
                    Directory.CreateDirectory(Path.GetDirectoryName(file));
                    using (var src=item.Open()) using (var stream = new FileStream(file,FileMode.CreateNew))
                        src.CopyTo(stream);
                }
            }
            stage.MoveTo(target);
        }
    }

    static Version Edition(string exe) {
        if (!Path.IsPathRooted(exe) || exe.StartsWith("\\") ||
            !String.Equals(Path.GetFileName(exe),Exe,StringComparison.OrdinalIgnoreCase) ||
            new DriveInfo(Path.GetPathRoot(exe)).DriveType!=DriveType.Fixed)
            throw new IOException("已有快捷方式指向其他程序，已保留。");
        CheckFolder(new FileInfo(exe).Directory);
        var version=Path.Combine(Path.GetDirectoryName(exe),"VERSION");
        if (!File.Exists(exe) || !File.Exists(version) ||
            (File.GetAttributes(exe)&FileAttributes.ReparsePoint)!=0 ||
            (File.GetAttributes(version)&FileAttributes.ReparsePoint)!=0 ||
            new FileInfo(version).Length>64)
            throw new IOException("无法核实现有版本，保留原快捷方式。");
        var info=FileVersionInfo.GetVersionInfo(exe);
        var value=new Version(info.FileVersion);
        if (info.FileDescription!="Windows Space Cleanup Desktop" ||
            !File.ReadAllText(version).Trim().StartsWith(value.ToString(3)+"-preview.",StringComparison.Ordinal))
            throw new IOException("已有快捷方式不属于空间助手，已保留。");
        return value;
    }

    static string CheckLink(dynamic shell, string name, Version next) {
        if((File.GetAttributes(name)&FileAttributes.ReparsePoint)!=0)
            throw new IOException("桌面链接异常，已保留。");
        dynamic previous=shell.CreateShortcut(name);
        string target=previous.TargetPath;
        if(!String.IsNullOrEmpty((string)previous.Arguments) || Edition(target)>next)
            throw new IOException("已有快捷方式包含自定义参数或指向更新版本，已保留。");
        return target;
    }

    static void MakeShortcut(string path,string folder) {
        if (String.IsNullOrEmpty(folder)) throw new IOException("未找到桌面目录。");
        CheckFolder(new DirectoryInfo(folder));
        string exe=Path.Combine(path,Exe);
        Version next=Edition(exe);
        string name=Path.Combine(folder,"空间助手.lnk");
        string fresh=Path.Combine(folder,".wsc-"+Guid.NewGuid().ToString("N")+".lnk");
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        string prior=File.Exists(name)?CheckLink(shell,name,next):null;
        if(String.Equals(prior,exe,StringComparison.OrdinalIgnoreCase)) return;
        dynamic link=shell.CreateShortcut(fresh);
        link.TargetPath=exe;
        link.WorkingDirectory=path;
        link.Description="Windows Space Cleanup · Desktop Preview PREVIEW_NUMBER";
        link.Save();
        if (!String.Equals(CheckLink(shell,fresh,next),exe,StringComparison.OrdinalIgnoreCase))
            throw new IOException("新快捷方式校验失败。");
        if(prior==null) File.Move(fresh,name);
        else {
            if(!String.Equals(prior,CheckLink(shell,name,next),StringComparison.OrdinalIgnoreCase))
                throw new IOException("快捷方式已变化，保留当前设置。");
            string backup=Path.Combine(path,"previous-shortcut.lnk");
            File.Copy(name,backup,false);
            File.Replace(fresh,name,null);
        }
    }

    static void TestLinks(string parent,string current) {
        string scratch=Path.Combine(parent,"links-"+Guid.NewGuid().ToString("N"));
        string other=Path.Combine(scratch,"other");
        Directory.CreateDirectory(other);
        File.Copy(Path.Combine(current,Exe),Path.Combine(other,Exe));
        File.Copy(Path.Combine(current,"VERSION"),Path.Combine(other,"VERSION"));
        MakeShortcut(current,scratch);
        MakeShortcut(other,scratch);
        string name=Path.Combine(scratch,"空间助手.lnk");
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        if(!String.Equals((string)shell.CreateShortcut(name).TargetPath,Path.Combine(other,Exe),
                          StringComparison.OrdinalIgnoreCase)) throw new IOException();
        dynamic link=shell.CreateShortcut(name);
        link.Arguments="--custom";
        link.Save();
        bool refused=false;
        try { MakeShortcut(current,scratch); } catch(IOException) { refused=true; }
        if(!refused || (string)shell.CreateShortcut(name).Arguments!="--custom") throw new IOException();
        link.Arguments="";
        link.TargetPath=Path.Combine(scratch,"unrelated.exe");
        link.Save();
        try { MakeShortcut(current,scratch); } catch(IOException) { return; }
        throw new IOException("Unexpected replacement");
    }

    Setup() {
        AutoScaleMode=AutoScaleMode.None;
        Font=new Font("Microsoft YaHei UI",10);
        ForeColor=Color.FromArgb(25,45,73);
        Text="空间助手 · 安装向导";
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        ClientSize=new Size(580,354);
        StartPosition=FormStartPosition.CenterScreen;
        FormBorderStyle=FormBorderStyle.FixedDialog;
        MaximizeBox=false;
        BackColor=Color.White;
        var header = new Label { Text="安装空间助手", Font=new Font(Font.FontFamily,18,FontStyle.Bold) };
        header.SetBounds(28,24,510,44);
        detail.Text="Windows Space Cleanup   /   桌面预览版 PREVIEW_NUMBER   ·   x64";
        detail.SetBounds(30,70,520,28);
        detail.ForeColor=Color.FromArgb(80,100,128);
        var label = new Label {Text="程序目录（请选择尚未创建的文件夹）"};
        label.SetBounds(30,113,520,24);
        dest.SetBounds(32,144,420,32);
        var fallback=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        dest.Text=Path.Combine(Directory.Exists(@"D:\") && new DriveInfo("D").DriveType==DriveType.Fixed ? @"D:\" : fallback,Product);
        var browse=new Button { Text="浏览…" };
        browse.SetBounds(461,141,87,32);
        browse.Click += (s,e) => {
            using(var dialog=new FolderBrowserDialog { Description="选择上级目录" })
                if(dialog.ShowDialog(this)==DialogResult.OK) dest.Text=Path.Combine(dialog.SelectedPath,Product);
        };
        shortcut.Checked=true;
        shortcut.Text="创建或更新桌面的「空间助手」，保留旧版程序";
        shortcut.SetBounds(32,188,500,30);
        var hint=new Label {Text="仅当前用户使用。需要 Edge WebView2 运行时。不会注册开机启动、\n监控任务或自动清理。移除前请停用并移除监控任务，再删除程序目录。"};
        hint.Font=new Font(Font.FontFamily,9);
        hint.SetBounds(30,226,520,52);
        var cancel=new Button{Text="取消"};
        cancel.SetBounds(310,292,100,38);
        cancel.Click+=(s,e)=>Close();
        install.SetBounds(423,292,125,38);
        install.Text="开始安装";
        install.FlatStyle=FlatStyle.Flat;
        install.BackColor=Color.FromArgb(37,100,231);
        install.ForeColor=Color.White;
        install.Click+=(s,e)=>{
            try {
                if(installed!=null) {
                    Process.Start(new ProcessStartInfo(Path.Combine(installed,Exe)) {WorkingDirectory=installed,UseShellExecute=false});
                    Close();
                    return;
                }
                install.Enabled=false;
                UseWaitCursor=true;
                string path=dest.Text.Trim();
                Extract(path);
                installed=path;
                header.Text="安装完成";
                detail.Text="已校验程序包，可以启动空间助手。";
                install.Text="启动空间助手";
                dest.ReadOnly=true;
                browse.Enabled=shortcut.Enabled=false;
                cancel.Text="关闭";
                if(shortcut.Checked) MakeShortcut(path,Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory));
            } catch(Exception ex){MessageBox.Show(this,ex.Message,Text);}
            finally{install.Enabled=true; UseWaitCursor=false;}
        };
        Controls.AddRange(new Control[]{header,detail,label,dest,browse,shortcut,hint,cancel,install});
        using(var g=Graphics.FromHwnd(IntPtr.Zero)) Scale(new SizeF(g.DpiX/96f,g.DpiY/96f));
    }
}
