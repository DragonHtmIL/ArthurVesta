$ErrorActionPreference = 'Stop'
$launcher = Join-Path $PSScriptRoot 'Launcher.ps1'
if (-not (Test-Path -LiteralPath $launcher)) { throw "Launcher.ps1 was not found at $launcher" }
$optionsDirectory = Join-Path (Split-Path -Parent $PSScriptRoot) 'Options'
$toolInfoFile = Join-Path $optionsDirectory 'tool_info.json'
$shortcutName = 'AnLauncher'
if (Test-Path -LiteralPath $toolInfoFile) {
    try {
        $toolInfo = Get-Content -LiteralPath $toolInfoFile -Raw | ConvertFrom-Json
        if ($toolInfo.desktop_shortcut_name) { $shortcutName = [string]$toolInfo.desktop_shortcut_name }
    } catch {}
}
$desktop = [Environment]::GetFolderPath('Desktop')
$shortcutPath = Join-Path $desktop ($shortcutName + '.lnk')
if (Test-Path -LiteralPath $shortcutPath -PathType Leaf) {
    Write-Host "Desktop shortcut already exists: $shortcutPath"
    exit 0
}
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = Join-Path $env:SystemRoot 'System32\wscript.exe'
$shortcut.Arguments = '//B //Nologo "' + (Join-Path $PSScriptRoot 'Run-Launcher.vbs') + '"'
$shortcut.WorkingDirectory = (Split-Path -Parent $PSScriptRoot)
$shortcut.Description = "Launch $shortcutName"
$customizations = Join-Path $optionsDirectory 'customizations'
$customIcon = Join-Path $customizations 'lIcon.ico'
$customImage = $null
foreach($extension in '.png','.jpg','.jpeg') { $candidate = Join-Path $customizations ('lIcon' + $extension); if(Test-Path -LiteralPath $candidate){$customImage=$candidate;break} }
if (Test-Path -LiteralPath $customIcon) {
    $shortcut.IconLocation = "$customIcon,0"
} elseif($customImage) {
    try {
        $image=[Drawing.Image]::FromFile($customImage)
        try {
            $iconBitmap=[Drawing.Bitmap]::new(256,256)
            try { $graphics=[Drawing.Graphics]::FromImage($iconBitmap); try { $graphics.DrawImage($image,0,0,256,256); $iconHandle=$iconBitmap.GetHicon(); $icon=[Drawing.Icon]::FromHandle($iconHandle); $iconFile=Join-Path $customizations 'lIcon.ico'; $stream=[IO.File]::Create($iconFile); try{$icon.Save($stream)}finally{$stream.Dispose();$icon.Dispose()} } finally{$graphics.Dispose()} } finally{$iconBitmap.Dispose()}
            $shortcut.IconLocation = "$iconFile,0"
        } finally {$image.Dispose()}
    } catch { $shortcut.IconLocation = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe,0" }
} else {
    $shortcut.IconLocation = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe,0"
}
$shortcut.Save()
Write-Host "Desktop shortcut created: $shortcutPath"
