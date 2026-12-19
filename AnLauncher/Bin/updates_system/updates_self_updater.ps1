param(
    [Parameter(Mandatory=$true)][string]$DownloadedExe,
    [Parameter(Mandatory=$true)][string]$TargetExe,
    [int]$ExeProcessId=0,
    [int]$LauncherProcessId=0
)

$ErrorActionPreference='Stop'

foreach($processId in @($ExeProcessId,$LauncherProcessId)){
    if($processId -le 0){continue}
    $deadline=(Get-Date).AddSeconds(30)
    while((Get-Process -Id $processId -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline){
        Start-Sleep -Milliseconds 200
    }
}

$backup=$TargetExe+'.update-backup'
$installed=$false
try{
    Remove-Item -LiteralPath $backup -Force -ErrorAction SilentlyContinue
    if(Test-Path -LiteralPath $TargetExe){Copy-Item -LiteralPath $TargetExe -Destination $backup -Force}
    for($attempt=0;$attempt -lt 50;$attempt++){
        try{
            Copy-Item -LiteralPath $DownloadedExe -Destination $TargetExe -Force
            $installed=$true
            break
        }catch{
            if($attempt -eq 49){throw}
            Start-Sleep -Milliseconds 200
        }
    }
    if(-not $installed){throw 'The updated executable could not replace the running executable.'}
    Remove-Item -LiteralPath $backup -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $DownloadedExe -Force -ErrorAction SilentlyContinue
    Start-Process -FilePath $TargetExe -WorkingDirectory (Split-Path -Parent $TargetExe)
}catch{
    if((Test-Path -LiteralPath $backup) -and -not $installed){
        try{Copy-Item -LiteralPath $backup -Destination $TargetExe -Force}catch{}
    }
    throw
}
