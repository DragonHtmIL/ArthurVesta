param(
    [switch]$Force,
    [string]$Url = "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl-shared.zip"
)

$ErrorActionPreference = "Stop"

$toolsDir = $PSScriptRoot
$destinationDir = Join-Path $toolsDir "ffmpeg"

function Find-Ffmpeg {
    param([string]$ToolsDirectory)

    $candidates = @(
        (Join-Path $ToolsDirectory "ffmpeg\bin\ffmpeg.exe"),
        (Join-Path $ToolsDirectory "ffmpeg\ffmpeg.exe")
    )

    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) {
            return (Resolve-Path -LiteralPath $candidate).Path
        }
    }

    $command = Get-Command "ffmpeg.exe" -ErrorAction SilentlyContinue
    if ($null -ne $command) {
        return $command.Source
    }

    return $null
}

$installed = Find-Ffmpeg -ToolsDirectory $toolsDir
if ($installed -and -not $Force) {
    Write-Host "FFmpeg is already installed: $installed"
    exit 0
}

if ($Force -and $installed) {
    Write-Host "FFmpeg is already installed at $installed; forcing a fresh download."
}

New-Item -ItemType Directory -Force -Path $destinationDir | Out-Null

$archivePath = Join-Path ([IO.Path]::GetTempPath()) ("ffmpeg-" + [guid]::NewGuid().ToString("N") + ".zip")
$extractDir = Join-Path ([IO.Path]::GetTempPath()) ("ffmpeg-extract-" + [guid]::NewGuid().ToString("N"))

try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

    Write-Host "Downloading FFmpeg..."
    Write-Host $Url
    Invoke-WebRequest -Uri $Url -OutFile $archivePath -UseBasicParsing

    New-Item -ItemType Directory -Force -Path $extractDir | Out-Null

    $sevenZipCommand = Get-Command "7z.exe" -ErrorAction SilentlyContinue
    if ($null -eq $sevenZipCommand) {
        $sevenZipCommand = Get-Command "7za.exe" -ErrorAction SilentlyContinue
    }
    if ($null -ne $sevenZipCommand) {
        $sevenZipPath = $sevenZipCommand.Source
    }
    else {
        $sevenZipPath = $null
        foreach ($path in @(
            (Join-Path ${env:ProgramFiles} "7-Zip\7z.exe"),
            (Join-Path ${env:ProgramFiles(x86)} "7-Zip\7z.exe")
        )) {
            if ($path -and (Test-Path -LiteralPath $path -PathType Leaf)) {
                $sevenZipPath = $path
                break
            }
        }
    }

    $winRarCommand = Get-Command "WinRAR.exe" -ErrorAction SilentlyContinue
    if ($null -eq $winRarCommand) {
        $winRarCommand = Get-Command "rar.exe" -ErrorAction SilentlyContinue
    }
    if ($null -ne $winRarCommand) {
        $winRarPath = $winRarCommand.Source
    }
    else {
        $winRarPath = $null
        foreach ($path in @(
            (Join-Path ${env:ProgramFiles} "WinRAR\WinRAR.exe"),
            (Join-Path ${env:ProgramFiles(x86)} "WinRAR\WinRAR.exe")
        )) {
            if ($path -and (Test-Path -LiteralPath $path -PathType Leaf)) {
                $winRarPath = $path
                break
            }
        }
    }

    if ($sevenZipPath) {
        Write-Host "Extracting with 7-Zip..."
        & $sevenZipPath x $archivePath "-o$extractDir" "-y"
        if ($LASTEXITCODE -ne 0) {
            throw "7-Zip extraction failed with exit code $LASTEXITCODE."
        }
    }
    elseif ($winRarPath) {
        Write-Host "Extracting with WinRAR..."
        & $winRarPath x -y $archivePath ($extractDir + "\")
        if ($LASTEXITCODE -ne 0) {
            throw "WinRAR extraction failed with exit code $LASTEXITCODE."
        }
    }
    else {
        Write-Host "7-Zip/WinRAR not found; extracting with Windows built-in Expand-Archive..."
        Expand-Archive -LiteralPath $archivePath -DestinationPath $extractDir -Force
    }

    $binFfmpeg = Get-ChildItem -LiteralPath $extractDir -Filter "ffmpeg.exe" -File -Recurse |
        Where-Object { $_.Directory.Name -ieq "bin" } |
        Select-Object -First 1

    if ($null -ne $binFfmpeg) {
        $sourceDir = $binFfmpeg.Directory.Parent.FullName
    }
    else {
        $ffmpegExe = Get-ChildItem -LiteralPath $extractDir -Filter "ffmpeg.exe" -File -Recurse |
            Select-Object -First 1
        if ($null -eq $ffmpegExe) {
            throw "The downloaded archive did not contain ffmpeg.exe."
        }
        $sourceDir = $ffmpegExe.Directory.FullName
    }

    Write-Host "Installing FFmpeg to $destinationDir..."
    Get-ChildItem -LiteralPath $sourceDir -Force | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination $destinationDir -Recurse -Force
    }

    $installed = Find-Ffmpeg -ToolsDirectory $toolsDir
    if ($null -eq $installed) {
        throw "FFmpeg extraction completed, but ffmpeg.exe was not found in $destinationDir."
    }

    Write-Host "FFmpeg installed: $installed"
}
finally {
    Remove-Item -LiteralPath $archivePath -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $extractDir -Recurse -Force -ErrorAction SilentlyContinue
}
