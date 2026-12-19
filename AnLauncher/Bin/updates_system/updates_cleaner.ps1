param([Parameter(Mandatory=$true)][string]$UpdatesRoot)

$ErrorActionPreference='Stop'
try {
    $UpdatesRoot=[IO.Path]::GetFullPath($UpdatesRoot)
    $expected=Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) '..\updates_files'
    $expected=[IO.Path]::GetFullPath($expected)
    if(-not [string]::Equals($UpdatesRoot,$expected,[StringComparison]::OrdinalIgnoreCase)){throw 'The cleanup folder is not the launcher updates folder.'}
    for($attempt=0;$attempt -lt 20;$attempt++){
        try {if(Test-Path -LiteralPath $UpdatesRoot){Remove-Item -LiteralPath $UpdatesRoot -Recurse -Force -ErrorAction Stop};exit 0}
        catch {Start-Sleep -Milliseconds 500}
    }
    throw 'The staged update files could not be removed.'
} catch {
    try {
        Add-Type -AssemblyName System.Windows.Forms
        $appRoot=Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path))
        . (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'updates_messages.ps1')
        [Windows.Forms.MessageBox]::Show((Get-UpdateText $appRoot 'update_cleanup_failed'),'AnLauncher',[Windows.Forms.MessageBoxButtons]::OK,[Windows.Forms.MessageBoxIcon]::Warning)|Out-Null
    } catch {}
    exit 1
}
