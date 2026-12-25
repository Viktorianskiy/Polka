using System;
using System.IO;
using System.Diagnostics;
using System.Security.Cryptography;
using System.Threading;
using System.Windows.Forms;

internal static class ApplyUpdate {
    static string Hash(string path) {
        using (var stream = File.OpenRead(path))
        using (var sha = SHA256.Create())
            return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
    }
    static Process Launch(string exe, string args) {
        return Process.Start(new ProcessStartInfo(exe,args) {
            UseShellExecute=false, WorkingDirectory=Path.GetDirectoryName(exe)
        });
    }
    static int Main(string[] args) {
        if(args.Length!=4) return 1;
        string folder=AppDomain.CurrentDomain.BaseDirectory;
        string target=Path.GetFullPath(args[1]);
        string next=Path.Combine(folder,"Polka.exe");
        string previous=Path.Combine(folder,"previous.exe");
        string ready=Path.Combine(folder,"started");
        bool replaced=false, stopped=false;
        try {
            if(!target.EndsWith(".exe", StringComparison.OrdinalIgnoreCase) ||
                !String.Equals(Path.GetDirectoryName(target),Directory.GetParent(folder.TrimEnd('\\')).FullName,StringComparison.OrdinalIgnoreCase) ||
                File.Exists(previous) || File.Exists(ready)) throw new Exception("Invalid update location.");
            try {
                using(var running=Process.GetProcessById(Int32.Parse(args[0]))) {
                    if(!String.Equals(running.MainModule.FileName,target,StringComparison.OrdinalIgnoreCase)) throw new Exception("Unexpected program.");
                    if(!running.WaitForExit(90000))throw new Exception("Close Polka before updating.");
                }
            } catch(ArgumentException) {}
            stopped=true;
            if(Hash(next)!=args[2] || Hash(target)!=args[3]) throw new Exception("SHA-256 mismatch.");
            for(int i=0;;i++) {
                try { File.Replace(next,target,previous,true);break; }
                catch(IOException) { if(i>=40) throw; Thread.Sleep(500); }
                catch(UnauthorizedAccessException) { if(i>=40) throw; Thread.Sleep(500); }
            }
            replaced=true;
            using(var child=Launch(target,"--updated \""+ready+"\"")) {
                while(!child.WaitForExit(500)) {
                    if(File.Exists(ready))return 0;
                }
                if(!File.Exists(ready))throw new Exception("New version failed to start.");
            }
            return 0;
        } catch(Exception ex) {
            try {
                if(replaced && File.Exists(previous))File.Replace(previous,target,null,true);
                if(stopped && Hash(target)==args[3])Launch(target,"");
            } catch(Exception) {}
            MessageBox.Show("Не удалось установить обновление. Данные в кэше сохранены.\n"+ex.Message,"Полка");
            return 2;
        }
    }
}
