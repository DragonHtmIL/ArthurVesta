# Yandex Profiles Launcher — Full EXE build

## What it produces
A single-file, self-contained Windows x64 EXE. The existing PowerShell WinForms app, language files, default profile metadata and icon are embedded in the executable. On first launch, payload files are extracted to `%LOCALAPPDATA%\Yandex Profiles Launcher`; writable profile shortcuts, icons and settings stay there.

## Important limitation
This is a single-file distribution, not yet a native C# rewrite of the UI. It does not need the .NET runtime installed because publishing is self-contained, but it uses Windows PowerShell 5.1 and Windows Forms supplied by Windows 10/11.

## Build
1. Install the **.NET SDK**: https://dotnet.microsoft.com/download/dotnet/
2. Keep the `Build Project` folder beside the original project files as provided.
3. Run `Build-EXE.bat` inside `Build Project`.
4. Output: `Build Project\publish\Yandex Profiles Launcher.exe`.

## Resource Hacker
The project sets the application icon, product, company, description and version at build time. Open the resulting EXE in Resource Hacker to inspect/edit ICON and VERSIONINFO resources. Make a backup before saving edits.

## Data location
`%LOCALAPPDATA%\Yandex Profiles Launcher`
Embedded defaults are extracted only when missing, preserving user profiles and settings on later launches.
