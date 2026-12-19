param(
    [Parameter(Mandatory=$true)][string]$ReleaseApiUrl,
    [Parameter(Mandatory=$true)][string]$ToolInfoFile
)

$ErrorActionPreference='Stop'
[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
$release=Invoke-RestMethod -Uri $ReleaseApiUrl -Headers @{ 'User-Agent'='Launcher-Updater'; Accept='application/vnd.github+json' } -TimeoutSec 30
$title=[string]$release.name
if($title -notmatch '(?i)^AnLauncher\s+(\d+\.\d+\.\d+)\s*$'){
    throw "Release title did not contain a supported version: $title"
}
$releaseVersionText=$Matches[1]
$releaseVersion=[Version]::Parse($releaseVersionText)
$localInfo=Get-Content -LiteralPath $ToolInfoFile -Raw | ConvertFrom-Json
$localVersionText=[string]@($localInfo.version)[0]
if($localVersionText -notmatch '^\d+\.\d+\.\d+$'){throw "The local version is invalid: $localVersionText"}
$localVersion=[Version]::Parse($localVersionText)
[pscustomobject]@{
    HasUpdate=($releaseVersion -gt $localVersion)
    LocalVersion=$localVersionText
    ReleaseVersion=$releaseVersionText
    ReleaseTitle=$title
    ReleaseUrl=[string]$release.html_url
    StandaloneAsset=@($release.assets | Where-Object {
        [string]$_.name -match '(?i)^AnLauncher.*\.exe$'
    } | Select-Object -First 1)
}
