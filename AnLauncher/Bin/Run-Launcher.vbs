Option Explicit

Dim shell, files, appRoot, scriptPath, command, i, forwarded, argument
Set shell = CreateObject("WScript.Shell")
Set files = CreateObject("Scripting.FileSystemObject")
appRoot = files.GetParentFolderName(files.GetParentFolderName(WScript.ScriptFullName))
shell.CurrentDirectory = appRoot
scriptPath = files.BuildPath(files.GetParentFolderName(WScript.ScriptFullName), "Launcher.ps1")
command = "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File " & Chr(34) & scriptPath & Chr(34)
forwarded = ""
For i = 0 To WScript.Arguments.Count - 1
    argument = Replace(WScript.Arguments(i), Chr(34), Chr(34) & Chr(34))
    forwarded = forwarded & " " & Chr(34) & argument & Chr(34)
Next
command = command & forwarded
shell.Run command, 0, False
