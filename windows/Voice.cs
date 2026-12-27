using System;
using System.IO;
using System.IO.Pipes;
using System.Text;
using System.Diagnostics;
using System.Threading;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Windows.Forms;
using System.Drawing;
using Microsoft.Win32;
using Microsoft.Win32.SafeHandles;
using System.Runtime.InteropServices;

[assembly: System.Reflection.AssemblyVersion("1.3.0.0")]
[assembly: System.Reflection.AssemblyProduct("KESTIR Voice Local")]
[assembly: System.Reflection.AssemblyTitle("KESTIR Voice")]

internal static class Voice {
    const string Origin = "chrome-extension://gfifmejcdmcmehlkkdceladpihflfecm/";
    const string Name = "KESTIR Voice";
    const string Key = @"Software\Google\Chrome\NativeMessagingHosts\co.kestir.voice.local";
    static readonly SecurityIdentifier User = WindowsIdentity.GetCurrent().User;
    static readonly string Root = AppDomain.CurrentDomain.BaseDirectory;
    static readonly string Manifest = Path.Combine(Root, "co.kestir.voice.local.json");
    static string pipe = "KESTIR.Voice.Local." + User.Value;
    static readonly object Gate = new object();
    static Process service;
    static NotifyIcon icon;
    static bool checking = false;
    static volatile bool exiting;

    static byte[] Frame(Stream input) {
        var reader = new BinaryReader(input);
        int size = reader.ReadInt32();
        if (size < 1 || size > 2048) throw new InvalidDataException();
        byte[] data = reader.ReadBytes(size);
        if (data.Length != size) throw new EndOfStreamException();
        return data;
    }
    static void Send(Stream output, byte[] bytes) {
        var writer = new BinaryWriter(output);
        writer.Write(bytes.Length);
        writer.Write(bytes);
        writer.Flush();
    }
    static byte[] Relay(byte[] request) {
        using (var link = new NamedPipeClientStream(".", pipe,
                PipeAccessRights.ReadWrite | PipeAccessRights.ReadPermissions, PipeOptions.None,
                TokenImpersonationLevel.Identification, HandleInheritability.None)) {
            link.Connect(2500);
            if (!User.Equals(link.GetAccessControl().GetOwner(typeof(SecurityIdentifier))))
                throw new UnauthorizedAccessException();
            Send(link, request);
            return Frame(link);
        }
    }
    static int Native(string[] args) {
        byte[] response;
        if (args.Length == 0 || args[0] != Origin) {
            response = Encoding.ASCII.GetBytes("{\"ok\":false,\"error\":\"forbidden\"}");
        } else {
            try {
                Guid suffix;
                if (Guid.TryParse(Environment.GetEnvironmentVariable("VOICE_TEST_PIPE"), out suffix))
                    pipe += "." + suffix.ToString("N");
                response = Relay(Frame(Console.OpenStandardInput()));
            } catch (Exception ex) {
                if (Environment.GetEnvironmentVariable("VOICE_TEST_PIPE") != null)
                    Console.Error.WriteLine(ex.ToString());
                response = Encoding.ASCII.GetBytes("{\"ok\":false,\"error\":\"offline\"}");
            }
        }
        Send(Console.OpenStandardOutput(), response);
        return 0;
    }
    static string Receive(int seconds) {
        var pending = service.StandardOutput.ReadLineAsync();
        if (!pending.Wait(seconds * 1000)) throw new TimeoutException();
        return pending.Result;
    }
    static string Ask(string command) {
        lock (Gate) {
            service.StandardInput.WriteLine(command);
            service.StandardInput.Flush();
            return Receive(command == "QUIT" ? 30 : 8);
        }
    }
    [StructLayout(LayoutKind.Sequential)]
    struct SecurityAttributes {
        public int Length;
        public IntPtr Descriptor;
        public int Inherit;
    }
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern SafePipeHandle CreateNamedPipe(string name, uint openMode, uint pipeMode,
        uint instances, uint output, uint input, uint timeout, ref SecurityAttributes attributes);

    static NamedPipeServerStream LocalPipe() {
        // Block remote clients in the kernel. A deny rule on NETWORK would
        // reject even two local processes in the same Windows SSH session.
        const uint Duplex = 3, FirstInstance = 0x80000, RejectRemote = 8;
        var security = new PipeSecurity();
        security.SetOwner(User);
        security.SetAccessRuleProtection(true, false);
        security.AddAccessRule(new PipeAccessRule(User, PipeAccessRights.FullControl, AccessControlType.Allow));
        var pin = GCHandle.Alloc(security.GetSecurityDescriptorBinaryForm(), GCHandleType.Pinned);
        try {
            var sa = new SecurityAttributes {Length = Marshal.SizeOf(typeof(SecurityAttributes)),
                                              Descriptor = pin.AddrOfPinnedObject()};
            var handle = CreateNamedPipe(@"\\.\pipe\" + pipe, Duplex | FirstInstance, RejectRemote,
                                         1, 4096, 4096, 0, ref sa);
            if (handle.IsInvalid) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
            return new NamedPipeServerStream(PipeDirection.InOut, false, false, handle);
        } finally { pin.Free(); }
    }
    static void Serve() {
        while (!exiting) {
            try {
                using (var server = LocalPipe()) {
                    server.WaitForConnection();
                    var read = System.Threading.Tasks.Task.Run(() => Frame(server));
                    if (!read.Wait(3000)) continue;
                    string result = Ask("EXT " + Convert.ToBase64String(read.Result));
                    if (result != null && result.StartsWith("REPLY ", StringComparison.Ordinal))
                        Send(server, Encoding.ASCII.GetBytes(result.Substring(6)));
                }
            } catch (Exception ex) {
                if (checking) Console.Error.WriteLine(ex.ToString());
                if (!exiting) Thread.Sleep(100);
            }
        }
    }
    static void ProtectArchive(string dir) {
        var acl = new DirectorySecurity();
        acl.SetOwner(User);
        acl.SetAccessRuleProtection(true, false);
        var flags = InheritanceFlags.ContainerInherit | InheritanceFlags.ObjectInherit;
        acl.AddAccessRule(new FileSystemAccessRule(User, FileSystemRights.FullControl, flags,
            PropagationFlags.None, AccessControlType.Allow));
        Directory.CreateDirectory(dir, acl);
        if ((File.GetAttributes(dir) & FileAttributes.ReparsePoint) != 0 ||
            !User.Equals(Directory.GetAccessControl(dir).GetOwner(typeof(SecurityIdentifier))))
            throw new UnauthorizedAccessException();
        Directory.SetAccessControl(dir, acl);
    }
    static string Chrome() {
        foreach (var baseDir in new[]{Environment.SpecialFolder.ProgramFiles, Environment.SpecialFolder.ProgramFilesX86,
                                      Environment.SpecialFolder.LocalApplicationData}) {
            string path = Path.Combine(Environment.GetFolderPath(baseDir), @"Google\Chrome\Application\chrome.exe");
            if (File.Exists(path)) return path;
        }
        throw new FileNotFoundException("Chybí Google Chrome. Nainstalujte jej a znovu spusťte Voice.");
    }
    static void Start() {
        if (!checking) ProtectArchive(Path.Combine(Environment.GetFolderPath(
            Environment.SpecialFolder.LocalApplicationData), "KESTIR Voice Local"));
        string args = "-I -B -X utf8 -m meetings.local --desktop" + (checking ? " --check" : "");
        var info = new ProcessStartInfo(Path.Combine(Root, @"python\python.exe"), args) {
            UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = Path.Combine(Root, "app"),
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true
        };
        info.EnvironmentVariables["LOCALAPPDATA"] = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        service = Process.Start(info);
        service.BeginErrorReadLine();
        if (Receive(60) != "READY") throw new InvalidOperationException();
        new Thread(Serve) { IsBackground = true }.Start();
    }
    static string Login() {
        string line = Ask("OPEN");
        if (line == null || !System.Text.RegularExpressions.Regex.IsMatch(line,
            @"\AURL http://127\.0\.0\.1:[0-9]{1,5}/meetings/login\.html#[0-9]{10}-[0-9a-f]{32}-[0-9a-f]{64}\z"))
            throw new InvalidDataException();
        return line.Substring(4);
    }
    static void Open() {
        try {
            Process.Start(new ProcessStartInfo(Chrome(), "--new-window \"" + Login() + "\"") {UseShellExecute=false});
        } catch { Show("Archiv se nepodařilo otevřít. Ověřte instalaci Chromu a spusťte Voice znovu."); }
    }
    static void Show(string msg) { MessageBox.Show(msg, Name, MessageBoxButtons.OK, MessageBoxIcon.Information); }
    static void Registration(bool add) {
        using (var key = add ? Registry.CurrentUser.CreateSubKey(Key) : Registry.CurrentUser.OpenSubKey(Key, true)) {
            if (key == null) return;
            object current = key.GetValue(null);
            if (current != null && !String.Equals(current as string, Manifest, StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Nejdřív odpojte rozšíření v původní složce Voice.");
            if (add) {
                if (!File.Exists(Manifest) || !File.Exists(Path.Combine(Root, "VoiceHost.exe"))) throw new FileNotFoundException();
                key.SetValue("", Manifest, RegistryValueKind.String);
            } else if (current != null) key.DeleteValue("");
        }
    }
    static void Connect(bool add) {
        try {
            Registration(add);
            if (add) {
                Process.Start(new ProcessStartInfo(Chrome(), "chrome://extensions/") {UseShellExecute=false});
                string path = Path.Combine(Root, "extension");
                Process.Start("explorer.exe", "\"" + path + "\"");
                Show("V Chromu zapněte Režim pro vývojáře, zvolte Načíst rozbalené a vyberte složku extension.\n\n" + path);
            } else Show("Propojení je vypnuté. V Chromu můžete rozšíření odebrat.");
        } catch (InvalidOperationException ex) { Show(ex.Message); }
          catch { Show("Propojení s Chromem se nepodařilo nastavit. Zkontrolujte úplnost složky Voice."); }
    }
    static void Quit() {
        try {
            if (!service.HasExited && Ask("QUIT") == "BUSY") {
                Show("Probíhá nahrávání, ukládání nebo přepis. Počkejte na dokončení a zkuste to znovu.");
                return;
            }
        } catch { if (!service.HasExited) { Show("Voice ještě pracuje. Zkuste to znovu za chvíli."); return; } }
        exiting = true;
        Application.ExitThread();
    }
    static void Desktop(EventWaitHandle reopen) {
        var menu = new ContextMenuStrip();
        menu.Items.Add("Otevřít archiv", null, (s,e) => Open());
        menu.Items.Add("Připojit rozšíření pro Chrome", null, (s,e) => Connect(true));
        menu.Items.Add("Odpojit rozšíření", null, (s,e) => Connect(false));
        menu.Items.Add("Ukončit", null, (s,e) => Quit());
        using (icon = new NotifyIcon {Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath),
                                      Text = Name, ContextMenuStrip = menu, Visible = true})
        using (var timer = new System.Windows.Forms.Timer {Interval = 500}) {
            icon.DoubleClick += (s,e) => Open();
            timer.Tick += (s,e) => {
                if (service.HasExited) {
                    timer.Stop();
                    Show("Voice se neočekávaně zastavil. Spusťte jej znovu a v archivu zkontrolujte neuložené záznamy.");
                    Application.ExitThread();
                } else if (reopen.WaitOne(0)) Open();
            };
            timer.Start();
            Open();
            Application.Run();
            icon.Visible = false;
        }
    }
    static int Verify() {
        Guid id = Guid.NewGuid();
        pipe += "." + id.ToString("N");
        string test = Path.Combine(Path.GetTempPath(), "VoiceACL-" + id.ToString("N"));
        ProtectArchive(test);
        try {
            ProtectArchive(test);
            if (!Directory.GetAccessControl(test).AreAccessRulesProtected) return 7;
        } finally { Directory.Delete(test); }
        Start();
        if (Login() == Login()) return 3;
        var info = new ProcessStartInfo(Path.Combine(Root,"VoiceHost.exe"), Origin + " --parent-window=0") {
            UseShellExecute=false, CreateNoWindow=true, RedirectStandardInput=true, RedirectStandardOutput=true
        };
        info.EnvironmentVariables["VOICE_TEST_PIPE"] = id.ToString();
        using (var host = Process.Start(info)) {
            Send(host.StandardInput.BaseStream, Encoding.ASCII.GetBytes("{\"action\":\"status\",\"url\":\"https://meet.google.com/abc-defg-hij\"}"));
            host.StandardInput.Close();
            if (!host.WaitForExit(9000)) return 4;
            string reply = Encoding.ASCII.GetString(Frame(host.StandardOutput.BaseStream));
            if (!reply.Contains("\"status\":\"idle\"") || !reply.Contains("\"prompt\":true")) return 5;
        }
        if (Ask("QUIT") != null || !service.WaitForExit(15000)) return 6;
        return service.ExitCode;
    }
    [STAThread]
    static int Main(string[] args) {
#if HOST
        return Native(args);
#else
        checking = args.Length == 1 && args[0] == "--self-test";
        try {
            Chrome();
            if (checking) return Verify();
            if (args.Length != 0) return 2;
            bool first;
            using (var reopen = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\" + pipe + ".Open", out first)) {
                if (!first) { reopen.Set(); return 0; }
                Application.EnableVisualStyles();
                Start();
                Desktop(reopen);
            }
            return 0;
        } catch (Exception ex) {
            if (!checking) Show(ex is FileNotFoundException && ex.Message.StartsWith("Chybí Google") ? ex.Message :
                "Voice se nepodařilo spustit. Rozbalte celý ZIP do vlastní složky a ověřte, že máte Microsoft Visual C++ Redistributable x64.");
            return 1;
        } finally {
            exiting = true;
            if (service != null) {
                service.StandardInput.Close();
                service.WaitForExit(10000);
                service.Dispose();
            }
        }
#endif
    }
}
