param(
    [Parameter(Mandatory=$true)][string]$Archive,
    [Parameter(Mandatory=$true)][string]$Destination,
    [Parameter(Mandatory=$true)][string]$Version
)

$ErrorActionPreference='Stop'

function Test-ExtractedPackage([string]$root,[string]$version){
    $launcher=Get-ChildItem -LiteralPath $root -Recurse -Filter 'Run-Launcher.bat' -File -ErrorAction SilentlyContinue|Select-Object -First 1
    if(-not $launcher){return $false}
    $info=Join-Path $launcher.Directory.FullName 'Options\tool_info.json'
    if(-not (Test-Path -LiteralPath $info)){return $false}
    try{
        $data=Get-Content -LiteralPath $info -Raw -Encoding UTF8|ConvertFrom-Json
        return ([string]@($data.version)[0] -eq $version)
    }catch{return $false}
}

function Get-ArchiveExtractor {
    $paths=[Collections.Generic.List[string]]::new()
    foreach($name in @('7z.exe','7za.exe','WinRAR.exe')){
        foreach($command in (Get-Command $name -All -ErrorAction SilentlyContinue)){
            if($command.Source){$paths.Add($command.Source)}
        }
    }
    foreach($base in @($env:ProgramFiles,${env:ProgramFiles(x86)},$env:LOCALAPPDATA,$env:APPDATA)){
        if(-not $base){continue}
        foreach($relative in @('7-Zip\7z.exe','WinRAR\WinRAR.exe','Programs\7-Zip\7z.exe','Programs\WinRAR\WinRAR.exe')){$paths.Add((Join-Path $base $relative))}
    }
    return $paths|Where-Object {$_ -and (Test-Path -LiteralPath $_ -PathType Leaf)}|Select-Object -Unique
}

New-Item -ItemType Directory -Force -Path $Destination|Out-Null
$Archive=[IO.Path]::GetFullPath($Archive)
$Destination=[IO.Path]::GetFullPath($Destination)
$extracted=$false

# Use Windows/.NET ZIP support first; external extractors are optional fallbacks.
try{
    if([IO.Path]::GetExtension($Archive) -ieq '.zip'){
        try{Expand-Archive -LiteralPath $Archive -DestinationPath $Destination -Force -ErrorAction Stop}
        catch{
            Add-Type -AssemblyName System.IO.Compression.FileSystem
            [IO.Compression.ZipFile]::ExtractToDirectory($Archive,$Destination)
        }
        $extracted=Test-ExtractedPackage $Destination $Version
    }
}catch{Write-Verbose "Built-in ZIP extraction failed: $($_.Exception.Message)"}

if(-not $extracted){
    foreach($tool in @(Get-ArchiveExtractor)){
        try{
            if([IO.Path]::GetFileName($tool) -ieq 'WinRAR.exe'){
                & $tool x -ibck -y $Archive ($Destination+'\')|Out-Null
            }else{
                & $tool x -y ("-o{0}" -f $Destination) $Archive|Out-Null
            }
            if(Test-ExtractedPackage $Destination $Version){$extracted=$true;break}
        }catch{Write-Verbose "Extractor failed ($tool): $($_.Exception.Message)"}
    }
}

if(-not $extracted){
    throw 'UPDATER_EXTRACTION_FAILED'
}
