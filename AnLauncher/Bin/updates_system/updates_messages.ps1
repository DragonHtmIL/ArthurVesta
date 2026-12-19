function Get-UpdateText([string]$AppRoot,[string]$Key,[string[]]$Values=@()) {
    $languageCode='en'
    try {
        $settings=Get-Content -LiteralPath (Join-Path $AppRoot 'Options\languages\languages.json') -Raw|ConvertFrom-Json
        if([string]$settings.actived -in @('en','he','ru')){$languageCode=[string]$settings.actived}
    } catch {}
    $languageFile=Join-Path $AppRoot ("Options\languages\{0}.json" -f $languageCode)
    try {$language=Get-Content -LiteralPath $languageFile -Raw|ConvertFrom-Json;$message=[string]$language.text.$Key} catch {$message=''}
    if(-not $message){$message=$Key}
    for($index=0;$index -lt $Values.Count;$index++){$message=$message.Replace("{$index}",$Values[$index])}
    return $message
}
function Start-UpdatesCleaner([string]$SystemRoot,[string]$UpdatesRoot) {
    $cleaner=Join-Path $SystemRoot 'updates_cleaner.ps1'
    if(-not (Test-Path -LiteralPath $cleaner)){return}
    $arguments='-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -UpdatesRoot "{1}"' -f $cleaner,$UpdatesRoot
    try {Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList $arguments|Out-Null} catch {}
}
