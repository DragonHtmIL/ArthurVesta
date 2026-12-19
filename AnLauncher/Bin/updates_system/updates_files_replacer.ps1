param(
    [Parameter(Mandatory=$true)][string]$AppRoot,
    [Parameter(Mandatory=$true)][string]$UpdatesRoot,
    [Parameter(Mandatory=$true)][string]$Version,
    [int]$ParentProcessId=0
)

$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
$systemRoot=Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $systemRoot 'updates_messages.ps1')

function Write-ReplacerLog([string]$message){
    $log=Join-Path $AppRoot 'Bin\launcher.log'
    $line="{0} [ERROR] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss.fff'),$message
    try{
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $log)|Out-Null
        [IO.File]::AppendAllText($log,$line+[Environment]::NewLine,[Text.UTF8Encoding]::new($true))
    }catch{}
}

function Show-UpdateError([string]$key,[string[]]$values=@()){
    [Windows.Forms.MessageBox]::Show((Get-UpdateText $AppRoot $key $values),(Get-UpdateText $AppRoot 'check_for_updates'),[Windows.Forms.MessageBoxButtons]::OK,[Windows.Forms.MessageBoxIcon]::Error)|Out-Null
}

$failureKey='update_replace_failed'
$failureValues=@()
$backupRoot=Join-Path ([IO.Path]::GetTempPath()) ("AnLauncher-update-"+[guid]::NewGuid().ToString('N'))

try{
    $AppRoot=[IO.Path]::GetFullPath($AppRoot)
    $UpdatesRoot=[IO.Path]::GetFullPath($UpdatesRoot)
    if($ParentProcessId -gt 0){
        $deadline=(Get-Date).AddMinutes(2)
        while((Get-Process -Id $ParentProcessId -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline){Start-Sleep -Milliseconds 400}
        if(Get-Process -Id $ParentProcessId -ErrorAction SilentlyContinue){$failureKey='update_launcher_close_timeout';throw 'Launcher close timeout.'}
    }

    $launcher=Get-ChildItem -LiteralPath $UpdatesRoot -Recurse -Filter 'Run-Launcher.bat' -File -ErrorAction Stop|Select-Object -First 1
    if(-not $launcher){throw 'The extracted update does not contain the launcher.'}
    $packageRoot=$launcher.Directory.FullName
    $info=Get-Content -LiteralPath (Join-Path $packageRoot 'Options\tool_info.json') -Raw -Encoding UTF8|ConvertFrom-Json
    $packageVersion=[string]@($info.version)[0]
    if($packageVersion -ne $Version){$failureKey='update_package_version_mismatch';$failureValues=@($Version,$packageVersion);throw 'Package version mismatch.'}

    New-Item -ItemType Directory -Force -Path $backupRoot|Out-Null
    foreach($preserved in @('Options','Shortcuts')){
        $source=Join-Path $AppRoot $preserved
        if(Test-Path -LiteralPath $source){Copy-Item -LiteralPath $source -Destination (Join-Path $backupRoot $preserved) -Recurse -Force}
    }
    $launcherLog=Join-Path $AppRoot 'Bin\launcher.log'
    if(Test-Path -LiteralPath $launcherLog -PathType Leaf){Copy-Item -LiteralPath $launcherLog -Destination (Join-Path $backupRoot 'launcher.log') -Force}

    # Replace software only. User configuration and shortcuts remain in place.
    $binRoot=Join-Path $AppRoot 'Bin'
    if(Test-Path -LiteralPath $binRoot){Remove-Item -LiteralPath $binRoot -Recurse -Force}
    New-Item -ItemType Directory -Force -Path $binRoot|Out-Null
    $packageBin=Join-Path $packageRoot 'Bin'
    if(Test-Path -LiteralPath $packageBin){
        Get-ChildItem -LiteralPath $packageBin -Force|Where-Object {$_.Name -ine 'launcher.log'}|ForEach-Object {
            Copy-Item -LiteralPath $_.FullName -Destination $binRoot -Recurse -Force
        }
    }

    foreach($item in (Get-ChildItem -LiteralPath $packageRoot -Force)){
        if($item.Name -iin @('Options','Shortcuts','Bin')){continue}
        Copy-Item -LiteralPath $item.FullName -Destination $AppRoot -Recurse -Force
    }

    $backupLog=Join-Path $backupRoot 'launcher.log'
    if(Test-Path -LiteralPath $backupLog){Copy-Item -LiteralPath $backupLog -Destination $launcherLog -Force}

    Remove-Item -LiteralPath $backupRoot -Recurse -Force -ErrorAction SilentlyContinue
    Start-Process -FilePath (Join-Path $AppRoot 'Run-Launcher.bat') -WorkingDirectory $AppRoot -WindowStyle Hidden
    Start-UpdatesCleaner $systemRoot $UpdatesRoot
}catch{
    $detail=$_.Exception.ToString()
    try{
        foreach($preserved in @('Options','Shortcuts')){
            $backup=Join-Path $backupRoot $preserved
            $destination=Join-Path $AppRoot $preserved
            if(Test-Path -LiteralPath $backup){Remove-Item -LiteralPath $destination -Recurse -Force -ErrorAction SilentlyContinue;Copy-Item -LiteralPath $backup -Destination $destination -Recurse -Force}
        }
        $backupLog=Join-Path $backupRoot 'launcher.log'
        if(Test-Path -LiteralPath $backupLog){Copy-Item -LiteralPath $backupLog -Destination (Join-Path $AppRoot 'Bin\launcher.log') -Force}
    }catch{
        $detail += "`r`nRollback failed: "+$_.Exception.ToString()
    }
    Write-ReplacerLog ("Update replacement failed. "+$detail)
    Remove-Item -LiteralPath $backupRoot -Recurse -Force -ErrorAction SilentlyContinue
    Show-UpdateError $failureKey $failureValues
    Start-UpdatesCleaner $systemRoot $UpdatesRoot
}
