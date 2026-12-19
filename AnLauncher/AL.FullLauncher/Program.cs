using System.Diagnostics;
using System.Reflection;
using System.Security;

internal static class Program
{
    private const string ProductFolder = "AnLauncher";
    private const string ResourcePrefix = "AL.FullLauncher.Resources/";

    [STAThread]
    private static int Main()
    {
        try
        {
            string? processPath = Environment.ProcessPath;
            string root = !string.IsNullOrWhiteSpace(processPath)
                ? Path.GetDirectoryName(Path.GetFullPath(processPath)) ?? AppContext.BaseDirectory
                : AppContext.BaseDirectory;
            Directory.CreateDirectory(root);
            ExtractEmbeddedFiles(root);

            string script = Path.Combine(root, "Bin/Launcher.ps1");
            if (!File.Exists(script)) throw new FileNotFoundException("Embedded Launcher.ps1 is missing.", script);

            string powershell = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows), "System32", "WindowsPowerShell", "v1.0", "powershell.exe");
            if (!File.Exists(powershell)) powershell = "powershell.exe";

            var start = new ProcessStartInfo { FileName = powershell, UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = root };
            foreach (string arg in new[] { "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", script }) start.ArgumentList.Add(arg);
            string? exe = Environment.ProcessPath;
            if (!string.IsNullOrWhiteSpace(exe)) start.Environment["AL_LAUNCHER_EXE"] = exe;
            start.Environment["AL_LAUNCHER_PID"] = Environment.ProcessId.ToString();

            using Process? process = Process.Start(start);
            if (process == null) throw new InvalidOperationException("Windows PowerShell could not be started.");
            process.WaitForExit();
            return process.ExitCode;
        }
        catch (Exception ex)
        {
            System.Windows.Forms.MessageBox.Show(ex.Message, ProductFolder, System.Windows.Forms.MessageBoxButtons.OK, System.Windows.Forms.MessageBoxIcon.Error);
            return 1;
        }
    }

    private static void ExtractEmbeddedFiles(string root)
    {
        Assembly assembly = Assembly.GetExecutingAssembly();
        string rootFull = Path.GetFullPath(root) + Path.DirectorySeparatorChar;
        foreach (string name in assembly.GetManifestResourceNames())
        {
            if (!name.StartsWith(ResourcePrefix, StringComparison.Ordinal)) continue;
            string relative = name.Substring(ResourcePrefix.Length).Replace('/', Path.DirectorySeparatorChar);
            string destination = Path.GetFullPath(Path.Combine(root, relative));
            if (!destination.StartsWith(rootFull, StringComparison.OrdinalIgnoreCase)) throw new SecurityException("Invalid embedded resource path.");
            string relativeNormalized = relative.Replace(Path.DirectorySeparatorChar, '/');
            bool userData = relativeNormalized.StartsWith("Options/", StringComparison.OrdinalIgnoreCase)
                || relativeNormalized.StartsWith("Shortcuts/", StringComparison.OrdinalIgnoreCase);
            bool preservedLog = relativeNormalized.Equals("Bin/launcher.log", StringComparison.OrdinalIgnoreCase)
                || relativeNormalized.Equals("Bin/license-accepted.json", StringComparison.OrdinalIgnoreCase);
            if (userData || preservedLog)
            {
                if (File.Exists(destination)) continue;
            }
            Directory.CreateDirectory(Path.GetDirectoryName(destination)!);
            using Stream input = assembly.GetManifestResourceStream(name) ?? throw new InvalidOperationException("Cannot read resource: " + name);
            using FileStream output = new(destination, FileMode.Create, FileAccess.Write, FileShare.None);
            input.CopyTo(output);
        }
    }
}
