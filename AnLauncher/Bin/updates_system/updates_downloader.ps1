param(
    [Parameter(Mandatory=$true)][string]$Version,
    [Parameter(Mandatory=$true)][string]$AppRoot,
    [int]$ParentProcessId=0
)

$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
$systemRoot=Split-Path -Parent $MyInvocation.MyCommand.Path
$appRoot=Split-Path -Parent (Split-Path -Parent $systemRoot)
. (Join-Path $systemRoot 'updates_messages.ps1')
function Show-UpdateError([string]$key,[string[]]$values=@()){
    [Windows.Forms.MessageBox]::Show((Get-UpdateText $appRoot $key $values),(Get-UpdateText $appRoot 'check_for_updates'),[Windows.Forms.MessageBoxButtons]::OK,[Windows.Forms.MessageBoxIcon]::Error)|Out-Null
}
$updatesRoot=Join-Path (Split-Path -Parent $systemRoot) 'updates_files'
$failureKey='update_download_failed';$failureValues=@()
try {
    $AppRoot=[IO.Path]::GetFullPath($AppRoot)
    if($Version -notmatch '^\d+\.\d+\.\d+$'){throw 'The requested version is invalid.'}
    if(-not (Test-Path -LiteralPath (Join-Path $AppRoot 'Run-Launcher.bat'))){throw 'The launcher folder could not be verified.'}
    if(Test-Path -LiteralPath $updatesRoot){Remove-Item -LiteralPath $updatesRoot -Recurse -Force}
    New-Item -ItemType Directory -Force -Path $updatesRoot | Out-Null
    $archive=Join-Path $updatesRoot "AnLauncher.$Version.rar"
    $url="https://github.com/DragonHtmIL/ArthurVesta/releases/download/yproflaunch/AnLauncher.$Version.rar"
    [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -Uri $url -OutFile $archive -UseBasicParsing -Headers @{ 'User-Agent'='Launcher-Updater' } -TimeoutSec 180
    $extractor=Join-Path $systemRoot 'updates_extractor.ps1'
    $failureKey='update_extraction_failed'
    & $extractor -Archive $archive -Destination $updatesRoot -Version $Version
    $replacer=Join-Path $systemRoot 'updates_files_replacer.ps1'
    $arguments='-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -AppRoot "{1}" -UpdatesRoot "{2}" -Version "{3}" -ParentProcessId {4}' -f $replacer,$AppRoot,$updatesRoot,$Version,$ParentProcessId
    Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList $arguments
} catch {
    $detail=$_.Exception.Message
    if($detail -eq 'UPDATER_EXTRACTOR_MISSING'){$failureKey='update_extractor_missing'}
    elseif($detail -like 'UPDATER_PACKAGE_VERSION_MISMATCH|*'){$failureKey='update_package_version_mismatch';$failureValues=@($Version,$detail.Split('|')[-1])}
    elseif($detail -eq 'UPDATER_EXTRACTION_FAILED' -or $detail -eq 'UPDATER_PACKAGE_INVALID'){$failureKey='update_extraction_failed'}
    Show-UpdateError $failureKey $failureValues
    Start-UpdatesCleaner $systemRoot $updatesRoot
    exit 1
}
