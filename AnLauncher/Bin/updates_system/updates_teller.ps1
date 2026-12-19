param(
    [Parameter(Mandatory=$true)][string]$ReleaseApiUrl,
    [Parameter(Mandatory=$true)][string]$ToolInfoFile,
    [int]$LauncherProcessId=0,
    [switch]$Manual
)

$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
$systemRoot=Split-Path -Parent $MyInvocation.MyCommand.Path
$appRoot=Split-Path -Parent (Split-Path -Parent $systemRoot)
. (Join-Path $systemRoot 'updates_messages.ps1')
$checker=Join-Path $systemRoot 'updates_checker.ps1'
try {
    $result=& $checker -ReleaseApiUrl $ReleaseApiUrl -ToolInfoFile $ToolInfoFile
    if($result.HasUpdate){
        $message=(Get-UpdateText $appRoot 'update_available' @($result.ReleaseVersion,$result.LocalVersion))+"`r`n`r`n"+(Get-UpdateText $appRoot 'download_update_prompt')
        $answer=[Windows.Forms.MessageBox]::Show($message,(Get-UpdateText $appRoot 'check_for_updates'),[Windows.Forms.MessageBoxButtons]::YesNo,[Windows.Forms.MessageBoxIcon]::Information)
        if($answer -eq [Windows.Forms.DialogResult]::Yes){
            $standaloneExe=[string]$env:AL_LAUNCHER_EXE
            $asset=@($result.StandaloneAsset)[0]
            if($standaloneExe -and $asset){
                $download=[IO.Path]::Combine([IO.Path]::GetTempPath(),('AnLauncher-'+$result.ReleaseVersion+'.exe'))
                Invoke-WebRequest -Uri ([string]$asset.browser_download_url) -OutFile $download -UseBasicParsing -Headers @{ 'User-Agent'='Launcher-Updater' } -TimeoutSec 180
                $updater=Join-Path $systemRoot 'updates_self_updater.ps1'
                $exeProcessId=if($env:AL_LAUNCHER_PID){[int]$env:AL_LAUNCHER_PID}else{0}
                $arguments='-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -DownloadedExe "{1}" -TargetExe "{2}" -ExeProcessId {3} -LauncherProcessId {4}' -f $updater,$download,$standaloneExe,$exeProcessId,$LauncherProcessId
                Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList $arguments
                if($LauncherProcessId -gt 0){Stop-Process -Id $LauncherProcessId -Force}
            }else{
            $downloader=Join-Path $systemRoot 'updates_downloader.ps1'
            $arguments='-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -Version "{1}" -AppRoot "{2}" -ParentProcessId {3}' -f $downloader,$result.ReleaseVersion,$appRoot,$LauncherProcessId
            Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList $arguments
            if($LauncherProcessId -gt 0){Stop-Process -Id $LauncherProcessId -Force}
            }
        }
    } elseif($Manual){
        [Windows.Forms.MessageBox]::Show((Get-UpdateText $appRoot 'up_to_date' @($result.LocalVersion)),(Get-UpdateText $appRoot 'check_for_updates'))|Out-Null
    }
} catch {
    if($Manual){[Windows.Forms.MessageBox]::Show((Get-UpdateText $appRoot 'update_checker_failed'),(Get-UpdateText $appRoot 'check_for_updates'),[Windows.Forms.MessageBoxButtons]::OK,[Windows.Forms.MessageBoxIcon]::Error)|Out-Null}
    exit 1
}
