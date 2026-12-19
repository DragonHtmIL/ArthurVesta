param([string]$StartupArgument='')
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$script:Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$script:AppRoot = Split-Path -Parent $script:Root
$script:ShortcutsDir = Join-Path $script:AppRoot 'Shortcuts'
$script:CategoryShortcutsDir = Join-Path $script:ShortcutsDir 'categories'
$script:IconsDir = Join-Path $script:ShortcutsDir 'icons'
$script:OptionsDir = Join-Path $script:AppRoot 'Options'
$script:ShortcutsFile = Join-Path $script:ShortcutsDir 'shortcuts.json'
$script:CategoriesFile = Join-Path $script:ShortcutsDir 'categories.json'
$script:LanguageDir = Join-Path $script:OptionsDir 'languages'
$script:LanguageSettingsFile = Join-Path $script:LanguageDir 'languages.json'
$script:LauncherSettingsFile = Join-Path $script:OptionsDir 'settings.json'
$script:ToolInfoFile = Join-Path $script:OptionsDir 'tool_info.json'
$script:LicenseAcceptanceFile = Join-Path $script:Root 'license-accepted.json'
$script:LogFile = Join-Path $script:Root 'launcher.log'
$script:LogWriter = $null
try {
    $script:LogWriter = [IO.StreamWriter]::new($script:LogFile, $false, [Text.UTF8Encoding]::new($true))
    $script:LogWriter.AutoFlush = $true
} catch {}
function Write-Log([string]$Message, [string]$Level='INFO') {
    if ($script:LogWriter) {
        try { $script:LogWriter.WriteLine("{0} [{1}] {2}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss.fff'), $Level, $Message) } catch {}
    }
}
Write-Log 'Launcher starting.'
New-Item -ItemType Directory -Force -Path $script:ShortcutsDir,$script:CategoryShortcutsDir,$script:IconsDir,$script:OptionsDir,$script:LanguageDir | Out-Null
$script:CurrentCategory='All'
if($StartupArgument -match '^--categore-(.+)$'){$script:RequestedCategorySlug=$Matches[1].ToLowerInvariant()}else{$script:RequestedCategorySlug=''}
$script:CustomizationsDir = Join-Path $script:OptionsDir 'customizations'
New-Item -ItemType Directory -Force -Path $script:CustomizationsDir | Out-Null

function Load-Language($code) {
    $file = Join-Path $script:LanguageDir ($code + '.json')
    if (Test-Path -LiteralPath $file) {
        try { return ([IO.File]::ReadAllText($file,[Text.Encoding]::UTF8)|ConvertFrom-Json) }
        catch { Write-Log "Could not load language '$code': $($_.Exception.Message)" 'ERROR' }
    }
    $english = Join-Path $script:LanguageDir 'en.json'
    if (Test-Path -LiteralPath $english) {
        try { return ([IO.File]::ReadAllText($english,[Text.Encoding]::UTF8)|ConvertFrom-Json) }
        catch { Write-Log "Could not load fallback language 'en': $($_.Exception.Message)" 'ERROR' }
    }
    Write-Log "Language files unavailable; using Launcher built-in fallback text." 'WARN'
    return [pscustomobject]@{ direction='ltr'; text=[pscustomobject]@{} }
}
function Text($key) {
    $value = $script:Language.text.$key
    if ($value) { return [string]$value }
    return $key
}
function Open-Shortcut($shortcutPath) {
    Write-Log "Opening shortcut '$shortcutPath'."
    if (-not (Test-Path -LiteralPath $shortcutPath -PathType Leaf)) {
        [Windows.Forms.MessageBox]::Show((Text 'shortcut_missing'),(Text 'shortcut_unavailable'))|Out-Null
        return
    }
    try {
        Start-Process -FilePath $shortcutPath
        if ([bool]$script:LauncherSettings.CloseLauncherOnShortcut) { $script:Form.Close() }
    }
    catch { Write-Log "Failed to open shortcut '$shortcutPath': $($_.Exception.Message)" 'ERROR'; [Windows.Forms.MessageBox]::Show((Text 'shortcut_open_failed'),(Text 'shortcut_unavailable'))|Out-Null }
}
function Read-ToolInfo {
    try { return (Get-Content -LiteralPath $script:ToolInfoFile -Raw | ConvertFrom-Json) } catch { return [pscustomobject]@{} }
}
function Get-LauncherName {
    $info=Read-ToolInfo
    if($info.app_title -and -not [string]::IsNullOrWhiteSpace([string]$info.app_title)){return [string]$info.app_title}
    return 'AnLauncher'
}
function Get-LauncherIconPath {
    foreach($ext in '.ico','.png','.jpg','.jpeg'){$candidate=Join-Path $script:CustomizationsDir ('lIcon'+$ext);if(Test-Path -LiteralPath $candidate -PathType Leaf){return $candidate}}
    return $null
}
function Set-LauncherIdentity([string]$name,[string]$logoPath) {
    $info=Read-ToolInfo
    if(-not $info.version){$info | Add-Member -NotePropertyName version -NotePropertyValue @('0.0.0') -Force}
    $info | Add-Member -NotePropertyName app_title -NotePropertyValue $name -Force
    $info | Add-Member -NotePropertyName desktop_shortcut_name -NotePropertyValue $name -Force
    if($logoPath){
        $ext=[IO.Path]::GetExtension($logoPath).ToLowerInvariant()
        if($ext -notin '.ico','.png','.jpg','.jpeg'){throw 'Choose an ICO, PNG, or JPG launcher icon.'}
        $destination=Join-Path $script:CustomizationsDir ('lIcon'+$ext)
        $sourceFull=[IO.Path]::GetFullPath($logoPath)
        $destinationFull=[IO.Path]::GetFullPath($destination)
        if($sourceFull -ine $destinationFull){
            $temporary=$destinationFull+'.tmp'+$ext
            Copy-Item -LiteralPath $logoPath -Destination $temporary -Force
            foreach($oldExt in '.ico','.png','.jpg','.jpeg'){$old=Join-Path $script:CustomizationsDir ('lIcon'+$oldExt);if((Test-Path -LiteralPath $old) -and ([IO.Path]::GetFullPath($old) -ine $destinationFull)){Remove-Item -LiteralPath $old -Force}}
            Move-Item -LiteralPath $temporary -Destination $destinationFull -Force
        }
    }
    $info | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $script:ToolInfoFile -Encoding UTF8
    if($script:Form){$script:Form.Text=Get-LauncherName;$script:TitleLabel.Text=Get-LauncherName;Set-LauncherWindowIcon}
}
function Set-LauncherWindowIcon {
    $custom=Get-LauncherIconPath
    try {
        if($custom -and [IO.Path]::GetExtension($custom) -ieq '.ico'){$script:Form.Icon=[Drawing.Icon]::new($custom)}
        elseif($custom){$img=[Drawing.Image]::FromFile($custom);try{$bitmap=[Drawing.Bitmap]::new($img);try{$handle=$bitmap.GetHicon();$script:Form.Icon=[Drawing.Icon]::FromHandle($handle)}finally{$bitmap.Dispose()}}finally{$img.Dispose()}}
        else{$script:Form.Icon=[Drawing.Icon]::ExtractAssociatedIcon((Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'))}
    } catch {Write-Log "Could not set launcher icon: $($_.Exception.Message)" 'WARN'}
}
function Save-LauncherSettings {
    try { $script:LauncherSettings | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $script:LauncherSettingsFile -Encoding UTF8 }
    catch { Write-Log "Could not save launcher settings: $($_.Exception.Message)" 'ERROR' }
}
function Read-ToolInfoVersion {
    try {
        $info=Get-Content -LiteralPath $script:ToolInfoFile -Raw | ConvertFrom-Json
        $value=@($info.version)[0]
        if([string]$value -match '(\d+\.\d+\.\d+)'){return $Matches[1]}
    } catch {Write-Log "Could not read app version: $($_.Exception.Message)" 'ERROR'}
    return '0.0.0'
}
function Apply-Theme($control) {
    $dark = [bool]$script:LauncherSettings.DarkMode
    $background = if ($dark) { [Drawing.Color]::FromArgb(32,35,40) } else { [Drawing.Color]::FromArgb(245,247,251) }
    $surface = if ($dark) { [Drawing.Color]::FromArgb(45,49,56) } else { [Drawing.Color]::White }
    $foreground = if ($dark) { [Drawing.Color]::FromArgb(235,238,242) } else { [Drawing.Color]::FromArgb(35,40,48) }
    if ($control -is [Windows.Forms.Form]) { $control.BackColor=$background; $control.ForeColor=$foreground }
    elseif ($control -is [Windows.Forms.Button]) { $control.BackColor=$surface; $control.ForeColor=$foreground; $control.FlatStyle='Flat' }
    elseif ($control -is [Windows.Forms.TextBox] -or $control -is [Windows.Forms.ComboBox]) { $control.BackColor=$surface; $control.ForeColor=$foreground }
    elseif ($control -is [Windows.Forms.Panel] -or $control -is [Windows.Forms.FlowLayoutPanel] -or $control -is [Windows.Forms.TableLayoutPanel]) { $control.BackColor=$surface }
    elseif ($control -is [Windows.Forms.Control]) { $control.BackColor=$surface; $control.ForeColor=$foreground }
    if ($control -isnot [Windows.Forms.Form]) {
        $control.RightToLeft = if ($script:Language.direction -eq 'rtl') { 'Yes' } else { 'Inherit' }
    }
    foreach ($child in $control.Controls) { Apply-Theme $child }
}
function Blend-Color($from,$to,[double]$amount) {
    $a=[int][Math]::Round($from.A+($to.A-$from.A)*$amount)
    $r=[int][Math]::Round($from.R+($to.R-$from.R)*$amount)
    $g=[int][Math]::Round($from.G+($to.G-$from.G)*$amount)
    $b=[int][Math]::Round($from.B+($to.B-$from.B)*$amount)
    return [Drawing.Color]::FromArgb($a,$r,$g,$b)
}
function Get-ThemeTargets($control,[bool]$dark) {
    $background=if($dark){[Drawing.Color]::FromArgb(32,35,40)}else{[Drawing.Color]::FromArgb(245,247,251)}
    $surface=if($dark){[Drawing.Color]::FromArgb(45,49,56)}else{[Drawing.Color]::White}
    $foreground=if($dark){[Drawing.Color]::FromArgb(235,238,242)}else{[Drawing.Color]::FromArgb(35,40,48)}
    if($control -is [Windows.Forms.Form]){return @{Back=$background;Fore=$foreground}}
    if($control -is [Windows.Forms.Button] -or $control -is [Windows.Forms.TextBox] -or $control -is [Windows.Forms.ComboBox]){return @{Back=$surface;Fore=$foreground}}
    if($control -is [Windows.Forms.Panel] -or $control -is [Windows.Forms.FlowLayoutPanel] -or $control -is [Windows.Forms.TableLayoutPanel]){return @{Back=$surface;Fore=$control.ForeColor}}
    return @{Back=$surface;Fore=$foreground}
}
function Add-ThemeTransitionEntries($control,[bool]$dark,[Collections.ArrayList]$entries) {
    $target=Get-ThemeTargets $control $dark
    [void]$entries.Add([pscustomobject]@{Control=$control;FromBack=$control.BackColor;FromFore=$control.ForeColor;ToBack=$target.Back;ToFore=$target.Fore})
    foreach($child in $control.Controls){Add-ThemeTransitionEntries $child $dark $entries}
}
function Start-ThemeTransition([bool]$dark) {
    if($script:ThemeTransitionTimer){$script:ThemeTransitionTimer.Stop();$script:ThemeTransitionTimer.Dispose();$script:ThemeTransitionTimer=$null}
    $entries=[Collections.ArrayList]::new()
    foreach($openForm in [Windows.Forms.Application]::OpenForms){Add-ThemeTransitionEntries $openForm $dark $entries}
    if($entries.Count -eq 0){return}
    $fromBorder=$script:CardBorderColor
    $toBorder=if($dark){[Drawing.Color]::FromArgb(105,115,130)}else{[Drawing.Color]::FromArgb(195,205,218)}
    $timer=New-Object Windows.Forms.Timer; $timer.Interval=15
    $watch=[Diagnostics.Stopwatch]::StartNew()
    $state=[pscustomobject]@{Entries=$entries;Timer=$timer;Watch=$watch;FromBorder=$fromBorder;ToBorder=$toBorder}
    $timer.Add_Tick({
        try {
        $progress=[Math]::Min(1.0,$state.Watch.Elapsed.TotalMilliseconds/240.0)
        $ease=$progress*$progress*(3-2*$progress)
        foreach($entry in $state.Entries){
            if($null -eq $entry.Control -or $entry.Control.IsDisposed){continue}
            $entry.Control.BackColor=Blend-Color $entry.FromBack $entry.ToBack $ease
            $entry.Control.ForeColor=Blend-Color $entry.FromFore $entry.ToFore $ease
        }
        $script:CardBorderColor=Blend-Color $state.FromBorder $state.ToBorder $ease
        if($progress -ge 1){
            foreach($entry in $state.Entries){if($null -ne $entry.Control -and -not $entry.Control.IsDisposed){$entry.Control.BackColor=$entry.ToBack;$entry.Control.ForeColor=$entry.ToFore}}
            $script:CardBorderColor=$state.ToBorder
            $state.Watch.Stop();$state.Timer.Stop();$state.Timer.Dispose()
            if($script:ThemeTransitionTimer -eq $state.Timer){$script:ThemeTransitionTimer=$null}
        }
        } catch {
            Write-Log ("Theme transition timer failed: "+($_ | Out-String)) 'ERROR'
            try{$state.Timer.Stop()}catch{}
            try{$state.Timer.Dispose()}catch{}
            $script:ThemeTransitionTimer=$null
        }
    }.GetNewClosure())
    $script:ThemeTransitionTimer=$timer
    $timer.Start()
}
function New-ImageBlend($from,$to,[double]$amount) {
    if(-not $from){return $to}
    if(-not $to){return $from}
    $bitmap=[Drawing.Bitmap]::new(24,24)
    $graphics=[Drawing.Graphics]::FromImage($bitmap)
    $fromAttributes=New-Object Drawing.Imaging.ImageAttributes
    $toAttributes=New-Object Drawing.Imaging.ImageAttributes
    $fromMatrix=New-Object Drawing.Imaging.ColorMatrix; $fromMatrix.Matrix33=[single](1-$amount)
    $toMatrix=New-Object Drawing.Imaging.ColorMatrix; $toMatrix.Matrix33=[single]$amount
    $fromAttributes.SetColorMatrix($fromMatrix); $toAttributes.SetColorMatrix($toMatrix)
    try {
        $graphics.Clear([Drawing.Color]::Transparent)
        $graphics.DrawImage($from,[Drawing.Rectangle]::new(0,0,24,24),0,0,$from.Width,$from.Height,[Drawing.GraphicsUnit]::Pixel,$fromAttributes)
        $graphics.DrawImage($to,[Drawing.Rectangle]::new(0,0,24,24),0,0,$to.Width,$to.Height,[Drawing.GraphicsUnit]::Pixel,$toAttributes)
        return $bitmap
    } catch {$bitmap.Dispose();throw}
    finally {$graphics.Dispose();$fromAttributes.Dispose();$toAttributes.Dispose()}
}
function Copy-IconBitmap($image) {
    $copy=[Drawing.Bitmap]::new($image.Width,$image.Height)
    $graphics=[Drawing.Graphics]::FromImage($copy)
    try {$graphics.DrawImageUnscaled($image,0,0);return $copy}
    catch {$copy.Dispose();throw}
    finally {$graphics.Dispose()}
}
function Start-IconTransition($button,$target) {
    if(-not $button -or -not $target){if($button){$button.Image=$target};return}
    $current=$button.Image
    $hasOld=$script:IconAnimations.ContainsKey($button)
    if(-not $hasOld -and (-not $current -or $current -eq $target)){$button.Image=$target;return}
    $from=$null
    if($current){try{$from=Copy-IconBitmap $current}catch{Write-Log "Could not snapshot icon for animation: $($_.Exception.Message)" 'WARN'}}
    if($hasOld){
        $old=$script:IconAnimations[$button]
        $old.Timer.Stop();$old.Timer.Dispose()
        if($old.Frame){$old.Frame.Dispose()}
        if($old.From){$old.From.Dispose()}
        [void]$script:IconAnimations.Remove($button)
    }
    if(-not $from){$button.Image=$target;return}
    if($current -eq $target){$button.Image=$target;$from.Dispose();return}
    $button.Image=$from
    $timer=New-Object Windows.Forms.Timer; $timer.Interval=15
    $watch=[Diagnostics.Stopwatch]::StartNew()
    $state=[pscustomobject]@{Button=$button;Timer=$timer;Watch=$watch;From=$from;To=$target;Frame=$null}
    $timer.Add_Tick({
        try {
        if($state.Button.IsDisposed){
            $state.Timer.Stop();$state.Timer.Dispose();if($state.Frame){$state.Frame.Dispose()};if($state.From){$state.From.Dispose()};[void]$script:IconAnimations.Remove($state.Button);return
        }
        $progress=[Math]::Min(1.0,$state.Watch.Elapsed.TotalMilliseconds/150.0)
        try {$frame=New-ImageBlend $state.From $state.To $progress}
        catch {
            Write-Log "Icon transition failed: $($_.Exception.Message)" 'WARN'
            $state.Button.Image=$state.To
            if($state.Frame){$state.Frame.Dispose()};if($state.From){$state.From.Dispose()}
            $state.Watch.Stop();$state.Timer.Stop();$state.Timer.Dispose();[void]$script:IconAnimations.Remove($state.Button);return
        }
        $state.Button.Image=$frame
        if($state.Frame){$state.Frame.Dispose()}
        $state.Frame=$frame
        if($progress -ge 1){
            $state.Button.Image=$state.To;$state.Frame.Dispose();$state.Frame=$null
            $state.From.Dispose()
            $state.Watch.Stop();$state.Timer.Stop();$state.Timer.Dispose();$script:IconAnimations.Remove($state.Button)
        }
        } catch {
            Write-Log ("Icon transition timer failed: "+($_ | Out-String)) 'ERROR'
            try{$state.Timer.Stop()}catch{}
            try{$state.Timer.Dispose()}catch{}
            if($script:IconAnimations -and $state.Button){try{[void]$script:IconAnimations.Remove($state.Button)}catch{}}
        }
    }.GetNewClosure())
    $script:IconAnimations[$button]=$state
    $timer.Start()
}
function Set-DarkMode([bool]$enabled) {
    $script:LauncherSettings.DarkMode=$enabled
    Save-LauncherSettings
    Start-ThemeTransition $enabled
    if ($script:ThemeButton) {
        Start-IconTransition $script:ThemeButton $(if($enabled){$script:LightThemeIcon}else{$script:DarkThemeIcon})
        $script:ThemeButton.AccessibleName=if($enabled){Text 'light_mode'}else{Text 'dark_mode'}
        $script:ThemeButton.AccessibleDescription=$script:ThemeButton.AccessibleName
    }
    if (Get-Command Update-ActionIcons -ErrorAction SilentlyContinue) { Update-ActionIcons $true }
}
function Set-Language($code) {
    Write-Log "Setting language to '$code'."
    $script:LanguageCode = $code
    $script:Language = Load-Language $code
    $settings = @{ hint='Available languages and the active language.'; languages=@('en','he','ru'); actived=$code }
    $settings | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $script:LanguageSettingsFile -Encoding UTF8
    if ($script:Form) {
        $script:Form.Text = Get-LauncherName
        $script:SettingsButton.AccessibleName = Text 'settings'
        if($script:ToolTips){$script:ToolTips.SetToolTip($script:SettingsButton,(Text 'settings'))}
        if ($script:ThemeButton) {
            Start-IconTransition $script:ThemeButton $(if($script:LauncherSettings.DarkMode){$script:LightThemeIcon}else{$script:DarkThemeIcon})
            $script:ThemeButton.AccessibleName=if($script:LauncherSettings.DarkMode){Text 'light_mode'}else{Text 'dark_mode'}
            $script:ThemeButton.AccessibleDescription=$script:ThemeButton.AccessibleName
        }
        if (Get-Command Apply-Theme -ErrorAction SilentlyContinue) { Apply-Theme $script:Form }
        $script:TitleLabel.Text = Get-LauncherName
        if (Get-Command Refresh-Cards -ErrorAction SilentlyContinue) { Refresh-Cards }
    }
}
function Check-ForUpdates([bool]$manual=$false) {
    if($script:UpdateCheckInProgress){
        # Recover if the checker exited before the UI timer observed it.
        if($script:UpdateClient -and $script:UpdateClient.HasExited){
            try{$script:UpdateClient.Dispose()}catch{}
            $script:UpdateClient=$null
            $script:UpdateCheckInProgress=$false
        }
    }
    if($script:UpdateCheckInProgress){
        if($manual){[Windows.Forms.MessageBox]::Show((Text 'update_check_in_progress'),(Text 'check_for_updates'))|Out-Null}
        return
    }
    $script:UpdateCheckInProgress=$true
    if($script:CheckForUpdatesButton){$script:CheckForUpdatesButton.Enabled=$false;$script:CheckForUpdatesButton.Text=Text 'checking_for_updates'}
    try {
        $teller=Join-Path $script:Root 'updates_system\updates_teller.ps1'
        if(-not (Test-Path -LiteralPath $teller)){throw 'The update checker is missing.'}
        $arguments=@('-NoProfile','-ExecutionPolicy','Bypass','-WindowStyle','Hidden','-File',('"{0}"' -f $teller),'-ReleaseApiUrl',('"{0}"' -f $script:ReleaseApiUrl),'-ToolInfoFile',('"{0}"' -f $script:ToolInfoFile),'-LauncherProcessId',"$PID")
        if($manual){$arguments+='-Manual'}
        $process=Start-Process -FilePath 'powershell.exe' -ArgumentList $arguments -WindowStyle Hidden -PassThru
        $timer=New-Object Windows.Forms.Timer
        $timer.Interval=500
        $timer.Add_Tick({
            if(-not $script:UpdateClient){$script:UpdateCheckInProgress=$false;$timer.Stop();$timer.Dispose();return}
            if(-not $script:UpdateClient.HasExited){return}
            $script:UpdateClient.Dispose();$script:UpdateClient=$null
            $script:UpdateCheckInProgress=$false
            $timer.Stop();$timer.Dispose()
            if($script:CheckForUpdatesButton -and -not $script:CheckForUpdatesButton.IsDisposed){$script:CheckForUpdatesButton.Enabled=$true;$script:CheckForUpdatesButton.Text=Text 'check_for_updates'}
        }.GetNewClosure())
        $script:UpdateClient=$process
        $timer.Start()
    } catch {
        $script:UpdateCheckInProgress=$false
        if($script:CheckForUpdatesButton){$script:CheckForUpdatesButton.Enabled=$true;$script:CheckForUpdatesButton.Text=Text 'check_for_updates'}
        Write-Log "Could not start update check: $($_.Exception.Message)" 'WARN'
        if($manual){[Windows.Forms.MessageBox]::Show((Text 'update_check_failed'),(Text 'check_for_updates'))|Out-Null}
    }
}
try {
$languageSettings = @{ languages=@('en','he','ru'); actived='en' }
if (Test-Path -LiteralPath $script:LanguageSettingsFile) { try { $languageSettings = [IO.File]::ReadAllText($script:LanguageSettingsFile,[Text.Encoding]::UTF8)|ConvertFrom-Json } catch { Write-Log "Could not read language settings: $($_.Exception.Message)" 'ERROR' } }
$script:LanguageCode = [string]$languageSettings.actived
if ($script:LanguageCode -notin @('en','he','ru')) { $script:LanguageCode='en' }
$script:Language = Load-Language $script:LanguageCode
$script:LauncherSettings = @{ DarkMode=$false; HideCreateShortcutButton=$false; CheckForUpdatesAutomatically=$true; RunLauncherFullScreen=$false; CloseLauncherOnShortcut=$false }
if (Test-Path -LiteralPath $script:LauncherSettingsFile) {
    try {
        $savedSettings = Get-Content -LiteralPath $script:LauncherSettingsFile -Raw | ConvertFrom-Json
        $script:LauncherSettings.DarkMode = [bool]$savedSettings.DarkMode
        $script:LauncherSettings.HideCreateShortcutButton = [bool]$savedSettings.HideCreateShortcutButton
        if($null -ne $savedSettings.CheckForUpdatesAutomatically){$script:LauncherSettings.CheckForUpdatesAutomatically=[bool]$savedSettings.CheckForUpdatesAutomatically}
        if($null -ne $savedSettings.RunLauncherFullScreen){$script:LauncherSettings.RunLauncherFullScreen=[bool]$savedSettings.RunLauncherFullScreen}
        if($null -ne $savedSettings.CloseLauncherOnShortcut){$script:LauncherSettings.CloseLauncherOnShortcut=[bool]$savedSettings.CloseLauncherOnShortcut}
    } catch { Write-Log "Could not read launcher settings: $($_.Exception.Message)" 'ERROR' }
}
$script:CardBorderColor=if($script:LauncherSettings.DarkMode){[Drawing.Color]::FromArgb(105,115,130)}else{[Drawing.Color]::FromArgb(195,205,218)}
$script:IconAnimations=@{}
$script:ThemeTransitionTimer=$null
$script:UpdatingCardLayout=$false
$script:CurrentVersion='0.0.0'
$script:ReleaseApiUrl='https://api.github.com/repos/DragonHtmIL/ArthurVesta/releases/tags/yproflaunch'
$script:UpdateClient=$null
$script:UpdateCheckInProgress=$false
$script:UpdateInProgress=$false
$script:CheckForUpdatesButton=$null
$script:SettingsDialog=$null
$script:CurrentVersion=Read-ToolInfoVersion

function Read-ProfileData {
    if (Test-Path -LiteralPath $script:ShortcutsFile) {
        try {
            $parsed = Get-Content -LiteralPath $script:ShortcutsFile -Raw | ConvertFrom-Json
            $profiles = @{}
            if ($parsed.profiles) { foreach ($property in $parsed.profiles.PSObject.Properties) { $profiles[$property.Name] = @{ name=$property.Value.name; 'prof shortcut name'=$property.Value.'prof shortcut name'; 'profile image'=$property.Value.'profile image'; category=$property.Value.category } } }
            return @{ hint=$parsed.hint; profiles=$profiles }
        } catch { Write-Log "Could not read profile data: $($_.Exception.Message)" 'ERROR' }
    }
    return @{ hint='Selected profile name by users'; profiles=@{} }
}
function Get-ShortcutRelativeKey($file) {
    $root=[IO.Path]::GetFullPath($script:CategoryShortcutsDir).TrimEnd('\')+'\'
    $full=[IO.Path]::GetFullPath($file.FullName)
    if($full.StartsWith($root,[StringComparison]::OrdinalIgnoreCase)){return $full.Substring($root.Length)}
    return $file.Name
}
function Get-CategoryDirectoryName([string]$category) {
    $safe=$category.Trim()
    foreach($invalid in [IO.Path]::GetInvalidFileNameChars()){$safe=$safe.Replace([string]$invalid,'_')}
    $safe=$safe.TrimEnd('.',' ')
    if([string]::IsNullOrWhiteSpace($safe)){throw 'Category name cannot be used as a folder name.'}
    return $safe
}
function Save-ProfileData($data) {
    Write-Log 'Saving profile data.'
    $temporaryFile=$script:ShortcutsFile+'.tmp'
    try {
        $json=$data | ConvertTo-Json -Depth 8
        [IO.File]::WriteAllText($temporaryFile,$json,[Text.UTF8Encoding]::new($true))
        Move-Item -LiteralPath $temporaryFile -Destination $script:ShortcutsFile -Force -ErrorAction Stop
        Sync-Categories $data
    } catch {
        if(Test-Path -LiteralPath $temporaryFile){Remove-Item -LiteralPath $temporaryFile -Force -ErrorAction SilentlyContinue}
        throw
    }
}
function ConvertTo-CategorySlug([string]$category) {
    $slug=$category.ToLowerInvariant().Trim()
    return [regex]::Replace($slug,'[^\p{L}\p{Nd}]+','-').Trim('-')
}
function Sync-Categories($data=(Read-ProfileData)) {
    $categories=@($data.profiles.Values | ForEach-Object { [string]$_.category } | Where-Object { -not [string]::IsNullOrWhiteSpace($_) } | Sort-Object -Unique)
    @{categories=$categories} | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $script:CategoriesFile -Encoding UTF8
}
function Get-CategoryNames {
    $data=Read-ProfileData
    Sync-Categories $data
    return @($data.profiles.Values | ForEach-Object { [string]$_.category } | Where-Object { -not [string]::IsNullOrWhiteSpace($_) } | Sort-Object -Unique)
}
function New-CategoryDesktopShortcut([string]$category) {
    $slug=ConvertTo-CategorySlug $category
    if([string]::IsNullOrWhiteSpace($slug)){throw 'This category name cannot be used in a shortcut argument.'}
    $desktop=[Environment]::GetFolderPath('Desktop')
    $safeLauncherName=[regex]::Replace((Get-LauncherName),'[<>:"/\\|?*]','_').TrimEnd('.',' ')
    $shortcutPath=Join-Path $desktop ($safeLauncherName+' - '+$slug+'.lnk')
    $shell=New-Object -ComObject WScript.Shell
    if(Test-Path -LiteralPath $shortcutPath){
        $existing=$shell.CreateShortcut($shortcutPath)
        $existingArgs=[string]$existing.Arguments
        if($existingArgs.IndexOf('--categore-'+$slug,[StringComparison]::OrdinalIgnoreCase) -lt 0 -or $existingArgs.IndexOf($script:Root,[StringComparison]::OrdinalIgnoreCase) -lt 0){throw "A different Desktop shortcut already uses this name: $shortcutPath"}
    }
    $shortcut=$shell.CreateShortcut($shortcutPath)
    $vbs=Join-Path $script:Root 'Run-Launcher.vbs'
    $shortcut.TargetPath=Join-Path $env:SystemRoot 'System32\wscript.exe'
    $shortcut.Arguments='//B //Nologo "'+$vbs+'" --categore-'+$slug
    $shortcut.WorkingDirectory=$script:AppRoot
    $shortcut.Description=(Text 'category_shortcut_description').Replace('{0}',$category)
    $custom=Get-LauncherIconPath
    if($custom -and [IO.Path]::GetExtension($custom) -ieq '.ico'){$shortcut.IconLocation="$custom,0"}
    elseif($custom){
        try {
            $image=[Drawing.Image]::FromFile($custom);$bitmap=[Drawing.Bitmap]::new(256,256);$graphics=[Drawing.Graphics]::FromImage($bitmap)
            try{$graphics.DrawImage($image,0,0,256,256);$iconHandle=$bitmap.GetHicon();$icon=[Drawing.Icon]::FromHandle($iconHandle);$iconFile=Join-Path $script:CustomizationsDir 'lIcon.ico';$stream=[IO.File]::Create($iconFile);try{$icon.Save($stream)}finally{$stream.Dispose();$icon.Dispose()}}finally{$graphics.Dispose();$bitmap.Dispose();$image.Dispose()}
            $shortcut.IconLocation="$iconFile,0"
        }catch{$shortcut.IconLocation="$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe,0"}
    }else{$shortcut.IconLocation="$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe,0"}
    $shortcut.Save()
    return $shortcutPath
}
function Set-CurrentCategory([string]$category) {
    if([string]::IsNullOrWhiteSpace($category)){$category='All'}
    $script:CurrentCategory=$category
    if($script:CategoryShortcutButton){$script:CategoryShortcutButton.Visible=$category -ne 'All';$script:CategoryShortcutButton.Text=(Text 'add_category_shortcut').Replace('{0}',$category)}
    if($script:CreateShortcutPanel){$script:CreateShortcutPanel.Visible=($category -ne 'All' -or -not [bool]$script:LauncherSettings.HideCreateShortcutButton)}
    if($centerCreateShortcutButton){$centerCreateShortcutButton.Invoke()}
    if($script:CategoryFlow){Refresh-CategoryButtons}
    Refresh-Cards
}
function Remove-Profile($item) {
    $message=(Text 'confirm_delete_profile').Replace('{0}',[string]$item.Name)
    $answer=[Windows.Forms.MessageBox]::Show($message,(Text 'delete_profile'),[Windows.Forms.MessageBoxButtons]::YesNo,[Windows.Forms.MessageBoxIcon]::Warning)
    if($answer -ne [Windows.Forms.DialogResult]::Yes){return}
    try {
        $data=Read-ProfileData
        $recordKey=Get-ShortcutRelativeKey $item.File
        if(-not $data.profiles.ContainsKey($recordKey) -and $data.profiles.ContainsKey($item.File.Name)){$recordKey=$item.File.Name}
        if(-not $data.profiles.ContainsKey($recordKey) -and $data.profiles.ContainsKey($item.File.BaseName)){$recordKey=$item.File.BaseName}
        $logoName=''
        if($data.profiles.ContainsKey($recordKey)){
            $logoName=[string]$data.profiles[$recordKey]['profile image']
            $data.profiles.Remove($recordKey)
        }
        Save-ProfileData $data
        if(Test-Path -LiteralPath $item.File.FullName){Remove-Item -LiteralPath $item.File.FullName -Force -ErrorAction Stop}
        Refresh-Cards
        if($logoName){
            $logoPath=Join-Path $script:IconsDir ([IO.Path]::GetFileName($logoName))
            if([IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($logoPath)) -ieq [IO.Path]::GetFullPath($script:IconsDir) -and (Test-Path -LiteralPath $logoPath -PathType Leaf)){
                Remove-Item -LiteralPath $logoPath -Force -ErrorAction Stop
                Write-Log "Profile logo deleted: $logoPath"
            }
        }
    } catch {
        Write-Log "Could not delete profile '$($item.File.Name)': $($_.Exception.Message)" 'ERROR'
        [Windows.Forms.MessageBox]::Show((Text 'delete_profile_failed'),(Text 'delete_profile'),[Windows.Forms.MessageBoxButtons]::OK,[Windows.Forms.MessageBoxIcon]::Error)|Out-Null
    }
}
function Show-SettingsDialog {
    $settingsForm=New-Object Windows.Forms.Form
    $script:SettingsDialog=$settingsForm
    $settingsForm.Text=Text 'settings'; $settingsForm.AutoSize=$true; $settingsForm.AutoSizeMode='GrowAndShrink'; $settingsForm.StartPosition='CenterParent'; $settingsForm.FormBorderStyle='FixedDialog'; $settingsForm.MaximizeBox=$false; $settingsForm.MinimizeBox=$false
    $settingsLayout=New-Object Windows.Forms.TableLayoutPanel; $settingsLayout.AutoSize=$true; $settingsLayout.AutoSizeMode='GrowAndShrink'; $settingsLayout.ColumnCount=2; $settingsLayout.RowCount=11; $settingsLayout.Padding=New-Object Windows.Forms.Padding(24,20,24,20); $settingsLayout.ColumnStyles.Add((New-Object Windows.Forms.ColumnStyle([Windows.Forms.SizeType]::Absolute,140))); $settingsLayout.ColumnStyles.Add((New-Object Windows.Forms.ColumnStyle([Windows.Forms.SizeType]::Absolute,295))); for($row=0;$row -lt 11;$row++){$settingsLayout.RowStyles.Add((New-Object Windows.Forms.RowStyle([Windows.Forms.SizeType]::AutoSize)))}; $settingsForm.Controls.Add($settingsLayout)
    $languageLabel=New-Object Windows.Forms.Label; $languageLabel.Text=Text 'language_setting'; $languageLabel.AutoSize=$true; $languageLabel.Anchor='Left'; $settingsLayout.Controls.Add($languageLabel,0,0)
    $languagePicker=New-Object Windows.Forms.ComboBox; $languagePicker.DropDownStyle='DropDownList'; $languagePicker.Dock='Fill'; $settingsLayout.Controls.Add($languagePicker,1,0)
    foreach($code in @('en','he','ru')){$languagePicker.Items.Add((Load-Language $code).language_name)|Out-Null}
    $currentLanguage=Load-Language $script:LanguageCode; $languagePicker.SelectedItem=$currentLanguage.language_name
    $nameLabel=New-Object Windows.Forms.Label; $nameLabel.Text=Text 'launcher_name'; $nameLabel.AutoSize=$true; $nameLabel.Anchor='Left'; $settingsLayout.Controls.Add($nameLabel,0,1)
    $nameBox=New-Object Windows.Forms.TextBox; $nameBox.Dock='Fill'; $nameBox.Text=Get-LauncherName; $settingsLayout.Controls.Add($nameBox,1,1)
    $logoLabel=New-Object Windows.Forms.Label; $logoLabel.Text=Text 'launcher_icon'; $logoLabel.AutoSize=$true; $logoLabel.Anchor='Left'; $settingsLayout.Controls.Add($logoLabel,0,2)
    $logoActions=New-Object Windows.Forms.FlowLayoutPanel; $logoActions.AutoSize=$true; $logoActions.WrapContents=$false; $logoActions.Dock='Fill'
    $logoPathBox=New-Object Windows.Forms.TextBox; $logoPathBox.ReadOnly=$true; $logoPathBox.Width=190; $currentLogo=Get-LauncherIconPath; if($currentLogo){$logoPathBox.Text=$currentLogo}; $logoActions.Controls.Add($logoPathBox)
    $logoBrowse=New-Object Windows.Forms.Button; $logoBrowse.Text=Text 'browse'; $logoBrowse.AutoSize=$true; $logoActions.Controls.Add($logoBrowse); $settingsLayout.Controls.Add($logoActions,1,2)
    $launcherIconPicker=New-Object Windows.Forms.OpenFileDialog; $launcherIconPicker.Filter=Text 'launcher_icon_filter'; $launcherIconPicker.Title=Text 'launcher_icon'
    $logoBrowse.Add_Click({if($launcherIconPicker.ShowDialog($settingsForm) -eq 'OK'){$logoPathBox.Tag=$launcherIconPicker.FileName;$logoPathBox.Text=[IO.Path]::GetFileName($launcherIconPicker.FileName)}})
    $fullScreen=New-Object Windows.Forms.CheckBox; $fullScreen.Text=Text 'run_launcher_full_screen'; $fullScreen.AutoSize=$true; $fullScreen.Checked=[bool]$script:LauncherSettings.RunLauncherFullScreen; $settingsLayout.Controls.Add($fullScreen,0,3); $settingsLayout.SetColumnSpan($fullScreen,2)
    $actions=New-Object Windows.Forms.FlowLayoutPanel; $actions.AutoSize=$true; $actions.AutoSizeMode='GrowAndShrink'; $actions.WrapContents=$false; $actions.Dock='Fill'; $apply=New-Object Windows.Forms.Button; $apply.Text=Text 'apply'; $apply.AutoSize=$true; $actions.Controls.Add($apply); $desktopShortcut=New-Object Windows.Forms.Button; $desktopShortcut.Text=Text 'create_desktop_shortcut'; $desktopShortcut.AutoSize=$true; $actions.Controls.Add($desktopShortcut); $settingsLayout.Controls.Add($actions,1,4)
    $script:CheckForUpdatesButton=New-Object Windows.Forms.Button; $script:CheckForUpdatesButton.Text=Text 'check_for_updates'; $script:CheckForUpdatesButton.AutoSize=$true; $script:CheckForUpdatesButton.Dock='Fill'; $settingsLayout.Controls.Add($script:CheckForUpdatesButton,0,5); $settingsLayout.SetColumnSpan($script:CheckForUpdatesButton,2)
    $notifyUpdates=New-Object Windows.Forms.CheckBox; $notifyUpdates.Text=Text 'notify_updates'; $notifyUpdates.AutoSize=$true; $notifyUpdates.Checked=[bool]$script:LauncherSettings.CheckForUpdatesAutomatically; $settingsLayout.Controls.Add($notifyUpdates,0,6); $settingsLayout.SetColumnSpan($notifyUpdates,2)
    $closeOnShortcut=New-Object Windows.Forms.CheckBox; $closeOnShortcut.Text=Text 'close_launcher_on_shortcut'; $closeOnShortcut.AutoSize=$true; $closeOnShortcut.Checked=[bool]$script:LauncherSettings.CloseLauncherOnShortcut; $settingsLayout.Controls.Add($closeOnShortcut,0,10); $settingsLayout.SetColumnSpan($closeOnShortcut,2)
    $addProfile=New-Object Windows.Forms.Button; $addProfile.Text=Text 'add_shortcut'; $addProfile.AutoSize=$true; $addProfile.Dock='Fill'; $settingsLayout.Controls.Add($addProfile,0,7); $settingsLayout.SetColumnSpan($addProfile,2)
    $tutorials=New-Object Windows.Forms.Button; $tutorials.Text=Text 'tutorials'; $tutorials.AutoSize=$true; $tutorials.Dock='Fill'; $settingsLayout.Controls.Add($tutorials,0,8); $settingsLayout.SetColumnSpan($tutorials,2)
    $exitLauncher=New-Object Windows.Forms.Button; $exitLauncher.Text=Text 'exit_launcher'; $exitLauncher.AutoSize=$true; $exitLauncher.Dock='Fill'; $settingsLayout.Controls.Add($exitLauncher,0,9); $settingsLayout.SetColumnSpan($exitLauncher,2)
    Apply-Theme $settingsForm
    $apply.Add_Click({
        $chosen=[string]$languagePicker.SelectedItem
        foreach($code in @('en','he','ru')){if((Load-Language $code).language_name -eq $chosen){Set-Language $code;break}}
        try {
            $name=$nameBox.Text.Trim();if([string]::IsNullOrWhiteSpace($name)){$name='AnLauncher';$nameBox.Text=$name}
            Set-LauncherIdentity $name ([string]$logoPathBox.Tag)
            $savedIcon=Get-LauncherIconPath
            $logoPathBox.Text=if($savedIcon){[IO.Path]::GetFileName($savedIcon)}else{''}
            $logoPathBox.Tag=''
            [Windows.Forms.MessageBox]::Show((Text 'launcher_identity_saved'),(Text 'settings'))|Out-Null
        }
        catch {[Windows.Forms.MessageBox]::Show($_.Exception.Message,(Text 'settings'))|Out-Null}
        $settingsForm.Text=Text 'settings'; $languageLabel.Text=Text 'language_setting'; $nameLabel.Text=Text 'launcher_name'; $logoLabel.Text=Text 'launcher_icon'; $fullScreen.Text=Text 'run_launcher_full_screen'; $apply.Text=Text 'apply'; $desktopShortcut.Text=Text 'create_desktop_shortcut'; $script:CheckForUpdatesButton.Text=Text 'check_for_updates'; $notifyUpdates.Text=Text 'notify_updates'; $closeOnShortcut.Text=Text 'close_launcher_on_shortcut'; $addProfile.Text=Text 'add_shortcut'; $tutorials.Text=Text 'tutorials'; $exitLauncher.Text=Text 'exit_launcher'
    })
    $script:CheckForUpdatesButton.Add_Click({Check-ForUpdates $true})
    $fullScreen.Add_CheckedChanged({
        $script:LauncherSettings.RunLauncherFullScreen=[bool]$this.Checked
        Save-LauncherSettings
        if($script:LauncherSettings.RunLauncherFullScreen){$script:Form.WindowState='Maximized';$script:Form.FormBorderStyle='None'}
        else{$script:Form.FormBorderStyle='Sizable';$script:Form.WindowState='Normal'}
        if($script:ExitButton){$script:ExitButton.Visible=[bool]$script:LauncherSettings.RunLauncherFullScreen}
    })
    $notifyUpdates.Add_CheckedChanged({$script:LauncherSettings.CheckForUpdatesAutomatically=[bool]$this.Checked;Save-LauncherSettings})
    $closeOnShortcut.Add_CheckedChanged({$script:LauncherSettings.CloseLauncherOnShortcut=[bool]$this.Checked;Save-LauncherSettings})
    $desktopShortcut.Add_Click({
        try {
            Write-Log 'Creating desktop shortcut.'
            $scriptPath=Join-Path $script:Root 'Create-Desktop-Shortcut.ps1'
            if(-not (Test-Path -LiteralPath $scriptPath)){throw 'Create-Desktop-Shortcut.ps1 is missing.'}
            & $scriptPath
            if($LASTEXITCODE -eq 0){[Windows.Forms.MessageBox]::Show((Text 'desktop_shortcut_created'),(Text 'settings'))|Out-Null}
        } catch { Write-Log "Desktop shortcut creation failed: $($_.Exception.Message)" 'ERROR'; [Windows.Forms.MessageBox]::Show(((Text 'desktop_shortcut_failed')+"`r`n"+$_.Exception.Message),(Text 'settings'))|Out-Null }
    })
    $addProfile.Add_Click({if(Show-ProfileDialog){Refresh-Cards}})
    $tutorials.Add_Click({[Windows.Forms.MessageBox]::Show((Text 'tutorials_body'),(Text 'tutorials'))|Out-Null})
    $exitLauncher.Add_Click({$settingsForm.Close();$script:Form.Close()})
    [void]$settingsForm.ShowDialog($script:Form)
    $script:SettingsDialog=$null
    $script:CheckForUpdatesButton=$null
}
function Get-ProfileItems {
    $data = Read-ProfileData
    $items = @()
    $files=@(Get-ChildItem -LiteralPath $script:CategoryShortcutsDir -File -Recurse | Where-Object { $_.Extension -in '.lnk','.url' })
    # Include shortcuts from the previous flat layout until they are edited or removed.
    $files+=@(Get-ChildItem -LiteralPath $script:ShortcutsDir -File | Where-Object { $_.Extension -in '.lnk','.url' })
    foreach ($file in ($files | Sort-Object FullName -Unique)) {
        $recordKey=Get-ShortcutRelativeKey $file
        $record = $data.profiles[$recordKey]
        if (-not $record) { $record = $data.profiles[$file.Name] }
        if (-not $record) { $record = $data.profiles[$file.BaseName] }
        $title = $file.BaseName
        $logo = ''
        $category = ''
        if ($record) {
            if ($record.name) { $title = [string]$record.name }
            if ($record.'profile image') { $logo = [string]$record.'profile image' }
            if ($record.category) { $category = [string]$record.category }
        }
        $items += [pscustomobject]@{ File=$file; Name=$title; Logo=$logo; Category=$category }
    }
    return $items
}
function Select-LogoPath($name,$existing='') {
    if ($existing -and (Test-Path -LiteralPath $existing)) { return $existing }
    $safe = [IO.Path]::GetFileNameWithoutExtension($name)
    foreach ($ext in '.png','.jpg','.jpeg','.gif','.ico','.bmp') {
        $candidate = Join-Path $script:IconsDir ($safe + $ext)
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
    return $null
}
function Show-ProfileDialog($entry=$null,$shortcutPath='') {
    Write-Log "Showing profile dialog; editing=$($null -ne $entry); shortcut='$shortcutPath'."
    $isEdit = $null -ne $entry
    $form = New-Object Windows.Forms.Form
    $form.Text = if ($isEdit) { Text 'edit' } else { Text 'add_shortcut' }
    $form.AutoSize=$true; $form.AutoSizeMode='GrowAndShrink'; $form.StartPosition='CenterParent'; $form.FormBorderStyle='FixedDialog'; $form.MaximizeBox=$false
    $nameLabel=New-Object Windows.Forms.Label; $nameLabel.Text=Text 'display_name'; $nameLabel.Location='24,24'; $nameLabel.AutoSize=$true; $form.Controls.Add($nameLabel)
    $nameBox=New-Object Windows.Forms.TextBox; $nameBox.Location='24,48'; $nameBox.Size='435,28'; if($isEdit){$nameBox.Text=$entry.Name}elseif($shortcutPath){$nameBox.Text=[IO.Path]::GetFileNameWithoutExtension($shortcutPath)}; $form.Controls.Add($nameBox)
    $shortcutLabel=New-Object Windows.Forms.Label; $shortcutLabel.Text=Text 'shortcut'; $shortcutLabel.Location='24,88'; $shortcutLabel.AutoSize=$true; $form.Controls.Add($shortcutLabel)
    $shortcutBox=New-Object Windows.Forms.TextBox; $shortcutBox.Location='24,112'; $shortcutBox.Size='335,26'; $shortcutBox.ReadOnly=$true
    if($isEdit){$shortcutBox.Text=$entry.File.FullName}; $form.Controls.Add($shortcutBox)
    if(-not $isEdit -and $shortcutPath){$shortcutBox.Text=$shortcutPath}
    $browse=New-Object Windows.Forms.Button; $browse.Text=Text 'browse'; $browse.Location='369,110'; $browse.Size='90,30'; $form.Controls.Add($browse)
    $categoryLabel=New-Object Windows.Forms.Label; $categoryLabel.Text=Text 'category'; $categoryLabel.Location='24,148'; $categoryLabel.AutoSize=$true; $form.Controls.Add($categoryLabel)
    $categoryBox=New-Object Windows.Forms.TextBox; $categoryBox.Location='24,172'; $categoryBox.Size='435,26'; if($isEdit){$categoryBox.Text=[string]$entry.Category}elseif($script:CurrentCategory -ne 'All'){$categoryBox.Text=$script:CurrentCategory}; $form.Controls.Add($categoryBox)
    $logoLabel=New-Object Windows.Forms.Label; $logoLabel.Text=Text 'logo_formats'; $logoLabel.Location='24,210'; $logoLabel.AutoSize=$true; $form.Controls.Add($logoLabel)
    $logoBox=New-Object Windows.Forms.TextBox; $logoBox.Location='24,234'; $logoBox.Size='335,26'; $logoBox.ReadOnly=$true
    if($isEdit -and $entry.Logo){$candidate=Join-Path $script:IconsDir $entry.Logo;if(Test-Path -LiteralPath $candidate){$logoBox.Text=$candidate}}; $form.Controls.Add($logoBox)
    $logoBrowse=New-Object Windows.Forms.Button; $logoBrowse.Text=Text 'choose_logo'; $logoBrowse.Location='369,232'; $logoBrowse.Size='90,30'; $form.Controls.Add($logoBrowse)
    $preview=New-Object Windows.Forms.PictureBox; $preview.Location='24,270'; $preview.Size='48,48'; $preview.SizeMode='Zoom'; $form.Controls.Add($preview)
    if($logoBox.Text){try{$preview.Image=[Drawing.Image]::FromFile($logoBox.Text)}catch{}}
    $shortcutPicker=New-Object Windows.Forms.OpenFileDialog; $shortcutPicker.Filter=Text 'shortcut_filter'; $shortcutPicker.Title=Text 'shortcut_picker_title'
    if($isEdit){$shortcutPicker.FileName=$entry.File.FullName}
    $browse.Add_Click({if($shortcutPicker.ShowDialog($form) -eq 'OK'){$shortcutBox.Text=$shortcutPicker.FileName;if(-not $nameBox.Text){$nameBox.Text=[IO.Path]::GetFileNameWithoutExtension($shortcutPicker.FileName)}}})
    $logoPicker=New-Object Windows.Forms.OpenFileDialog; $logoPicker.Filter=Text 'logo_filter'; $logoPicker.Title=Text 'logo_picker_title'
    $logoBrowse.Add_Click({if($logoPicker.ShowDialog($form) -eq 'OK'){$logoBox.Text=$logoPicker.FileName;try{$preview.Image=[Drawing.Image]::FromFile($logoPicker.FileName)}catch{[Windows.Forms.MessageBox]::Show((Text 'invalid_image'),(Text 'invalid_image_title'))|Out-Null}}})
    $save=New-Object Windows.Forms.Button; $save.Text=Text 'save'; $save.Location='344,326'; $save.Size='115,34'; $save.DialogResult='OK'; $form.Controls.Add($save); $form.AcceptButton=$save
    $cancel=New-Object Windows.Forms.Button; $cancel.Text=Text 'cancel'; $cancel.Location='246,326'; $cancel.Size='88,34'; $cancel.DialogResult='Cancel'; $form.Controls.Add($cancel); $form.CancelButton=$cancel
    Apply-Theme $form
    $result=$form.ShowDialog($script:Form)
    if($preview.Image){$preview.Image.Dispose()}
    if($result -ne 'OK'){return $false}
    if([string]::IsNullOrWhiteSpace($nameBox.Text)){[Windows.Forms.MessageBox]::Show((Text 'missing_name'),(Text 'missing_name_title'))|Out-Null;return $false}
    if(-not $shortcutBox.Text -or -not (Test-Path -LiteralPath $shortcutBox.Text) -or [IO.Path]::GetExtension($shortcutBox.Text).ToLowerInvariant() -notin '.lnk','.url'){[Windows.Forms.MessageBox]::Show((Text 'missing_shortcut'),(Text 'missing_shortcut_title'))|Out-Null;return $false}
    $sourceShortcut=$shortcutBox.Text
    $shortcutName=[IO.Path]::GetFileName($sourceShortcut)
    $category=$categoryBox.Text.Trim()
    $destinationDirectory=$script:CategoryShortcutsDir
    if(-not [string]::IsNullOrWhiteSpace($category)){$destinationDirectory=Join-Path $script:CategoryShortcutsDir (Get-CategoryDirectoryName $category)}
    New-Item -ItemType Directory -Force -Path $destinationDirectory|Out-Null
    $destination=Join-Path $destinationDirectory $shortcutName
    $sourceFull=[IO.Path]::GetFullPath($sourceShortcut);$destinationFull=[IO.Path]::GetFullPath($destination)
    if($sourceFull -ine $destinationFull){Copy-Item -LiteralPath $sourceShortcut -Destination $destination -Force}
    if($isEdit -and $sourceFull -ine $destinationFull){
        $oldFull=[IO.Path]::GetFullPath($entry.File.FullName)
        $categoryRoot=[IO.Path]::GetFullPath($script:CategoryShortcutsDir).TrimEnd('\')+'\'
        if($oldFull.StartsWith($categoryRoot,[StringComparison]::OrdinalIgnoreCase) -and (Test-Path -LiteralPath $oldFull)){Remove-Item -LiteralPath $oldFull -Force}
    }
    Write-Log "Profile shortcut saved: $destination"
    $logoName=''
    if($logoBox.Text -and (Test-Path -LiteralPath $logoBox.Text)){
        $ext=[IO.Path]::GetExtension($logoBox.Text).ToLowerInvariant()
        if($ext -notin '.png','.jpg','.jpeg','.gif','.ico','.bmp'){[Windows.Forms.MessageBox]::Show((Text 'unsupported_image'),(Text 'unsupported_image_title'))|Out-Null;return $false}
        $logoName=[IO.Path]::GetFileNameWithoutExtension($shortcutName)+$ext
        $logoDestination=Join-Path $script:IconsDir $logoName
        if(-not ([IO.Path]::GetFullPath($logoBox.Text) -ieq [IO.Path]::GetFullPath($logoDestination))){Copy-Item -LiteralPath $logoBox.Text -Destination $logoDestination -Force}
        Write-Log "Profile logo saved: $logoDestination"
    }
    $data=Read-ProfileData
    if(-not $data.profiles){$data.profiles=@{}}
    $newRecordKey=Get-ShortcutRelativeKey (Get-Item -LiteralPath $destination)
    if($isEdit){
        $oldRecordKey=Get-ShortcutRelativeKey $entry.File
        if($oldRecordKey -ne $newRecordKey){$data.profiles.Remove($oldRecordKey)}
    }
    $data.profiles[$newRecordKey]=@{ name=$nameBox.Text.Trim(); 'prof shortcut name'=$shortcutName; 'profile image'=$logoName; category=$category }
    Save-ProfileData $data
    return $true
}

$script:Form=New-Object Windows.Forms.Form
$script:ToolTips=New-Object Windows.Forms.ToolTip
$script:ThemeImageDir=Join-Path $script:Root 'images'
$script:DarkThemeIcon=$null; $script:LightThemeIcon=$null
function Load-ThemeIcon([string]$path) {
    if (-not (Test-Path -LiteralPath $path)) { return $null }
    $source=$null; $bitmap=$null; $graphics=$null
    try {
        $source=[Drawing.Image]::FromFile($path)
        $bitmap=[Drawing.Bitmap]::new(24,24)
        $graphics=[Drawing.Graphics]::FromImage($bitmap)
        $graphics.Clear([Drawing.Color]::Transparent)
        $graphics.InterpolationMode=[Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $graphics.SmoothingMode=[Drawing.Drawing2D.SmoothingMode]::HighQuality
        $scale=[Math]::Min(24.0/$source.Width,24.0/$source.Height)
        $width=[Math]::Max(1,[int][Math]::Round($source.Width*$scale))
        $height=[Math]::Max(1,[int][Math]::Round($source.Height*$scale))
        $x=[int][Math]::Floor((24-$width)/2); $y=[int][Math]::Floor((24-$height)/2)
        $graphics.DrawImage($source,$x,$y,$width,$height)
        return $bitmap
    } catch {
        if ($bitmap) { $bitmap.Dispose() }
        Write-Log "Could not load theme icon '$path': $($_.Exception.Message)" 'ERROR'
        return $null
    } finally {
        if ($graphics) { $graphics.Dispose() }
        if ($source) { $source.Dispose() }
    }
}
$script:DarkThemeIcon=Load-ThemeIcon (Join-Path $script:ThemeImageDir 'dark.png')
$script:LightThemeIcon=Load-ThemeIcon (Join-Path $script:ThemeImageDir 'light.png')
$script:SettingsDarkIcon=Load-ThemeIcon (Join-Path $script:ThemeImageDir 'settings_dark.png')
$script:SettingsLightIcon=Load-ThemeIcon (Join-Path $script:ThemeImageDir 'settings_light.png')
$script:DeleteDarkIcon=Load-ThemeIcon (Join-Path $script:ThemeImageDir 'delete_dark.png')
$script:DeleteLightIcon=Load-ThemeIcon (Join-Path $script:ThemeImageDir 'delete_light.png')
$script:DeleteHoverIcon=Load-ThemeIcon (Join-Path $script:ThemeImageDir 'delete_hover.png')
$script:ExitDarkIcon=Load-ThemeIcon (Join-Path $script:ThemeImageDir 'exit_dark.png')
$script:ExitLightIcon=Load-ThemeIcon (Join-Path $script:ThemeImageDir 'exit_light.png')
function Update-ActionIcons([bool]$animate=$false) {
    if($script:SettingsButton){
        $settingsIcon=if($script:LauncherSettings.DarkMode){$script:SettingsDarkIcon}else{$script:SettingsLightIcon}
        if($animate){Start-IconTransition $script:SettingsButton $settingsIcon}else{$script:SettingsButton.Image=$settingsIcon}
    }
    if($script:ExitButton){
        $exitIcon=if($script:LauncherSettings.DarkMode){$script:ExitDarkIcon}else{$script:ExitLightIcon}
        if($animate){Start-IconTransition $script:ExitButton $exitIcon}else{$script:ExitButton.Image=$exitIcon}
    }
    if($flow){
        foreach($card in $flow.Controls){
            $deleteButton=$card.Controls | Where-Object { $_.Name -eq 'DeleteProfileButton' } | Select-Object -First 1
            if($deleteButton){
                $deleteIcon=if($script:LauncherSettings.DarkMode){$script:DeleteDarkIcon}else{$script:DeleteLightIcon}
                if($animate){Start-IconTransition $deleteButton $deleteIcon}else{$deleteButton.Image=$deleteIcon}
            }
        }
    }
}
$script:Form.Text=Get-LauncherName; $script:Form.Size=New-Object Drawing.Size(900,650); $script:Form.MinimumSize=New-Object Drawing.Size(620,420); $script:Form.StartPosition='CenterScreen'; $script:Form.BackColor=[Drawing.Color]::FromArgb(245,247,251)
$script:Form.KeyPreview=$true
$script:Form.Add_KeyDown({
    if($eventArgs.KeyCode -eq [Windows.Forms.Keys]::F11){
        $eventArgs.Handled=$true
        $script:LauncherSettings.RunLauncherFullScreen=-not [bool]$script:LauncherSettings.RunLauncherFullScreen
        Save-LauncherSettings
        if($script:LauncherSettings.RunLauncherFullScreen){$script:Form.WindowState='Maximized';$script:Form.FormBorderStyle='None'}
        else{$script:Form.FormBorderStyle='Sizable';$script:Form.WindowState='Normal'}
        if($script:ExitButton){$script:ExitButton.Visible=[bool]$script:LauncherSettings.RunLauncherFullScreen}
    }
})
$script:WindowIconPath=Join-Path $script:Root 'yLauncher.ico'
Set-LauncherWindowIcon
$bar=New-Object Windows.Forms.Panel; $bar.Dock='Top'; $bar.Height=62; $bar.BackColor=[Drawing.Color]::White; $script:Form.Controls.Add($bar)
$script:TitleLabel=New-Object Windows.Forms.Label; $script:TitleLabel.Text=Get-LauncherName; $script:TitleLabel.Font=New-Object Drawing.Font('Segoe UI',16,[Drawing.FontStyle]::Bold); $script:TitleLabel.Location='20,14'; $script:TitleLabel.AutoSize=$true; $bar.Controls.Add($script:TitleLabel)
$script:SettingsButton=New-Object Windows.Forms.Button; $script:SettingsButton.Text=''; $script:SettingsButton.Size='40,40'; $script:SettingsButton.Anchor='Top,Right'; $script:SettingsButton.Location='638,10'; $script:SettingsButton.FlatStyle='Flat'; $script:SettingsButton.FlatAppearance.BorderSize=0; $script:SettingsButton.AccessibleName=Text 'settings'; $script:SettingsButton.AccessibleRole='PushButton'; $script:SettingsButton.Image=if($script:LauncherSettings.DarkMode){$script:SettingsDarkIcon}else{$script:SettingsLightIcon}; $script:SettingsButton.ImageAlign='MiddleCenter'; $script:ToolTips.SetToolTip($script:SettingsButton,(Text 'settings')); $bar.Controls.Add($script:SettingsButton)
$script:ThemeButton=New-Object Windows.Forms.Button; $script:ThemeButton.Text=''; $script:ThemeButton.Size='40,40'; $script:ThemeButton.Anchor='Top,Right'; $script:ThemeButton.Location='570,10'; $script:ThemeButton.Padding=New-Object Windows.Forms.Padding(7); $script:ThemeButton.FlatStyle='Flat'; $script:ThemeButton.FlatAppearance.BorderSize=0; $script:ThemeButton.ImageAlign='MiddleCenter'; $script:ThemeButton.AccessibleRole='PushButton'; $script:ThemeButton.Image=if($script:LauncherSettings.DarkMode){$script:LightThemeIcon}else{$script:DarkThemeIcon}; $script:ThemeButton.AccessibleName=if($script:LauncherSettings.DarkMode){Text 'light_mode'}else{Text 'dark_mode'}; $script:ThemeButton.AccessibleDescription=$script:ThemeButton.AccessibleName; $bar.Controls.Add($script:ThemeButton)
$script:ExitButton=New-Object Windows.Forms.Button; $script:ExitButton.Text=''; $script:ExitButton.Size='40,40'; $script:ExitButton.Anchor='Top,Right'; $script:ExitButton.Location='502,10'; $script:ExitButton.FlatStyle='Flat'; $script:ExitButton.FlatAppearance.BorderSize=0; $script:ExitButton.ImageAlign='MiddleCenter'; $script:ExitButton.AccessibleRole='PushButton'; $script:ExitButton.Image=if($script:LauncherSettings.DarkMode){$script:ExitDarkIcon}else{$script:ExitLightIcon}; $script:ExitButton.AccessibleName=Text 'exit_launcher'; $script:ExitButton.Visible=[bool]$script:LauncherSettings.RunLauncherFullScreen; $ToolTips.SetToolTip($script:ExitButton,(Text 'exit_launcher')); $bar.Controls.Add($script:ExitButton)
$script:ExitButton.Add_Click({$script:Form.Close()})
$updateHeaderLayout={
    $script:ExitButton.Visible=[bool]$script:LauncherSettings.RunLauncherFullScreen
    $script:ExitButton.Left=[Math]::Max(12,$bar.ClientSize.Width-$script:ExitButton.Width-16)
    $script:SettingsButton.Left=[Math]::Max(12,$script:ExitButton.Left-$script:SettingsButton.Width-8)
    $script:ThemeButton.Left=[Math]::Max(12,$script:SettingsButton.Left-$script:ThemeButton.Width-8)
}
$bar.Add_SizeChanged($updateHeaderLayout)
$updateHeaderLayout.Invoke()
$bar.Dock='None'; $bar.Location='0,0'; $bar.Size=New-Object Drawing.Size($script:Form.ClientSize.Width,62); $bar.Anchor='Top,Left,Right'
$dropZone=New-Object Windows.Forms.Panel; $dropZone.Location='18,74'; $dropZone.Size=New-Object Drawing.Size(($script:Form.ClientSize.Width-36),52); $dropZone.Anchor='Top,Left,Right'; $dropZone.AllowDrop=$true; $dropZone.BackColor=[Drawing.Color]::White; $dropZone.BorderStyle='FixedSingle'; $script:Form.Controls.Add($dropZone)
$dropLabel=New-Object Windows.Forms.Label; $dropLabel.Text=Text 'drop_shortcut'; $dropLabel.Dock='Fill'; $dropLabel.TextAlign='MiddleCenter'; $dropLabel.ForeColor=[Drawing.Color]::FromArgb(90,103,122); $dropLabel.AllowDrop=$true; $dropZone.Controls.Add($dropLabel)
$script:CategoryFlow=New-Object Windows.Forms.FlowLayoutPanel; $script:CategoryFlow.Location='12,140'; $script:CategoryFlow.Size=New-Object Drawing.Size(145,($script:Form.ClientSize.Height - 220)); $script:CategoryFlow.Anchor='Top,Bottom,Left'; $script:CategoryFlow.FlowDirection='TopDown'; $script:CategoryFlow.WrapContents=$false; $script:CategoryFlow.AutoScroll=$true; $script:CategoryFlow.Padding=New-Object Windows.Forms.Padding(2); $script:Form.Controls.Add($script:CategoryFlow)
$flow=New-Object Windows.Forms.FlowLayoutPanel; $flow.Location='170,140'; $flow.Size=New-Object Drawing.Size(($script:Form.ClientSize.Width-170),($script:Form.ClientSize.Height - 204)); $flow.Anchor='Top,Left,Right'; $flow.AutoScroll=$true; $flow.Padding=New-Object Windows.Forms.Padding(18,22,18,18); $flow.WrapContents=$true; $flow.BackColor=$script:Form.BackColor; $script:Form.Controls.Add($flow)
$script:CreateShortcutPanel=New-Object Windows.Forms.Panel; $script:CreateShortcutPanel.Height=64; $script:CreateShortcutPanel.Dock='Bottom'; $script:CreateShortcutPanel.BackColor=[Drawing.Color]::White; $script:Form.Controls.Add($script:CreateShortcutPanel)
$script:CreateShortcutButton=New-Object Windows.Forms.Button; $script:CreateShortcutButton.Text=Text 'create_desktop_shortcut'; $script:CreateShortcutButton.AutoSize=$true; $script:CreateShortcutButton.Anchor='Top'; $script:CreateShortcutPanel.Controls.Add($script:CreateShortcutButton)
$script:CategoryShortcutButton=New-Object Windows.Forms.Button; $script:CategoryShortcutButton.Text=''; $script:CategoryShortcutButton.AutoSize=$true; $script:CategoryShortcutButton.Anchor='Top'; $script:CategoryShortcutButton.Visible=$false; $script:CreateShortcutPanel.Controls.Add($script:CategoryShortcutButton)
$script:CategoryShortcutButton.Add_Click({
    try {$created=New-CategoryDesktopShortcut $script:CurrentCategory;[Windows.Forms.MessageBox]::Show((Text 'category_shortcut_created').Replace('{0}',$created),(Text 'settings'))|Out-Null}
    catch {[Windows.Forms.MessageBox]::Show((Text 'desktop_shortcut_failed'),(Text 'settings'))|Out-Null;Write-Log "Category shortcut creation failed: $($_.Exception.Message)" 'ERROR'}
})
$script:VersionLabel=New-Object Windows.Forms.Label; $script:VersionLabel.Text=(Text 'version_label').Replace('{0}',$script:CurrentVersion); $script:VersionLabel.Font=New-Object Drawing.Font('Segoe UI',8.5); $script:VersionLabel.AutoSize=$true; $script:VersionLabel.Location=New-Object Drawing.Point(18,($script:Form.ClientSize.Height-29)); $script:VersionLabel.Anchor='Bottom,Left'; $script:Form.Controls.Add($script:VersionLabel); $script:VersionLabel.BringToFront()
$centerCreateShortcutButton={
    $centerY=[Math]::Max(8,[Math]::Floor(($script:CreateShortcutPanel.ClientSize.Height-$script:CreateShortcutButton.Height)/2))
    if($script:CategoryShortcutButton.Visible){
        $script:CreateShortcutButton.Left=[Math]::Max(8,[Math]::Floor($script:CreateShortcutPanel.ClientSize.Width/4-$script:CreateShortcutButton.Width/2))
        $script:CategoryShortcutButton.Left=[Math]::Max(8,[Math]::Floor(3*$script:CreateShortcutPanel.ClientSize.Width/4-$script:CategoryShortcutButton.Width/2))
    }else{$script:CreateShortcutButton.Left=[Math]::Max(12,[Math]::Floor(($script:CreateShortcutPanel.ClientSize.Width-$script:CreateShortcutButton.Width)/2))}
    $script:CreateShortcutButton.Top=$centerY;$script:CategoryShortcutButton.Top=[Math]::Max(8,[Math]::Floor(($script:CreateShortcutPanel.ClientSize.Height-$script:CategoryShortcutButton.Height)/2))
}
$script:CreateShortcutPanel.Add_SizeChanged($centerCreateShortcutButton); $script:CreateShortcutButton.Add_SizeChanged($centerCreateShortcutButton); $script:CategoryShortcutButton.Add_SizeChanged($centerCreateShortcutButton); $centerCreateShortcutButton.Invoke()
$script:CreateShortcutPanel.Visible = -not [bool]$script:LauncherSettings.HideCreateShortcutButton
$script:Form.Add_SizeChanged({$flow.Height=[Math]::Max(80,$script:Form.ClientSize.Height-$flow.Top-$script:CreateShortcutPanel.Height);$flow.Width=[Math]::Max(300,$script:Form.ClientSize.Width-$flow.Left);$script:CategoryFlow.Height=[Math]::Max(80,$script:Form.ClientSize.Height-$script:CategoryFlow.Top-$script:CreateShortcutPanel.Height)})
function New-CardPath([int]$width,[int]$height,[int]$radius=14,[int]$inset=0) {
    $path=New-Object Drawing.Drawing2D.GraphicsPath
    $diameter=$radius*2
    $right=$width-$diameter-$inset-1
    $bottom=$height-$diameter-$inset-1
    $path.AddArc($inset,$inset,$diameter,$diameter,180,90)
    $path.AddArc($right,$inset,$diameter,$diameter,270,90)
    $path.AddArc($right,$bottom,$diameter,$diameter,0,90)
    $path.AddArc($inset,$bottom,$diameter,$diameter,90,90)
    $path.CloseFigure()
    return $path
}
function Update-CardLayout {
    if(-not $flow -or $flow.ClientSize.Width -le 0 -or $script:UpdatingCardLayout){return}
    $script:UpdatingCardLayout=$true
    try {
        $available=$flow.ClientSize.Width-$flow.Padding.Left-$flow.Padding.Right-18
        $cardWidth=[Math]::Max(210,[Math]::Floor(($available-72)/3))
        foreach($card in $flow.Controls){
            $card.Width=$cardWidth
            $pic=$card.Controls[0]; $pic.Left=[Math]::Floor(($cardWidth-$pic.Width)/2)
            $label=$card.Controls[1]; $label.Width=$cardWidth-26
            $open=$card.Controls[2]; $edit=$card.Controls[3]
            $open.Width=[Math]::Max(100,[Math]::Floor(($cardWidth-42)*0.62)); $edit.Left=$open.Right+8; $edit.Width=$cardWidth-$edit.Left-15
            $path=New-CardPath $card.Width $card.Height
            $newRegion=[Drawing.Region]::new($path)
            $oldRegion=$card.Region
            $card.Region=$newRegion
            if($oldRegion){try{$oldRegion.Dispose()}catch{}}
            $path.Dispose()
            $card.Invalidate($true)
        }
        $flow.Invalidate($true)
    } finally {$script:UpdatingCardLayout=$false}
}
function Refresh-CategoryButtons {
    if(-not $script:CategoryFlow){return}
    $script:CategoryFlow.SuspendLayout()
    $script:CategoryFlow.Controls.Clear()
    $categoryNames=@(Get-CategoryNames)
    if($script:CurrentCategory -ne 'All' -and $script:CurrentCategory -notin $categoryNames){
        $script:CurrentCategory='All'
        if($script:CategoryShortcutButton){$script:CategoryShortcutButton.Visible=$false}
        if($script:CreateShortcutPanel){$script:CreateShortcutPanel.Visible=-not [bool]$script:LauncherSettings.HideCreateShortcutButton}
    }
    $categories=@((Text 'all_categories'))+$categoryNames
    foreach($category in $categories){
        $button=New-Object Windows.Forms.Button
        $button.Text=[string]$category;$button.Width=132;$button.Height=36;$button.Margin=New-Object Windows.Forms.Padding(2,3,2,3);$button.Tag=if($category -eq (Text 'all_categories')){'All'}else{[string]$category}
        $button.Add_Click({Set-CurrentCategory ([string]$this.Tag)})
        $script:CategoryFlow.Controls.Add($button)
    }
    $script:CategoryFlow.ResumeLayout()
    Apply-Theme $script:CategoryFlow
}
function Refresh-Cards {
    Write-Log 'Refreshing profile cards.'
    Refresh-CategoryButtons
    $flow.SuspendLayout()
    foreach($oldCard in @($flow.Controls)){
        foreach($oldPicture in @($oldCard.Controls | Where-Object { $_ -is [Windows.Forms.PictureBox] })){
            if($oldPicture.Image){$oldPicture.Image.Dispose();$oldPicture.Image=$null}
        }
        $oldCard.Dispose()
    }
    $flow.Controls.Clear()
    $items=Get-ProfileItems
    if($script:CurrentCategory -ne 'All'){$items=@($items|Where-Object{$_.Category -ieq $script:CurrentCategory})}
    foreach($item in $items){
        $card=New-Object Windows.Forms.Panel; $card.Size='245,220'; $card.Margin=New-Object Windows.Forms.Padding(12); $card.BackColor=[Drawing.Color]::White; $card.Cursor='Hand'; $card.Tag=$item
        $card.Add_Paint({
            param($sender,$eventArgs)
            if($null -eq $eventArgs -or $null -eq $eventArgs.Graphics){return}
            $cardPath=New-CardPath $sender.Width $sender.Height 14 1
            $borderPen=New-Object Drawing.Pen($script:CardBorderColor,1.5)
            try {
                $eventArgs.Graphics.SmoothingMode=[Drawing.Drawing2D.SmoothingMode]::AntiAlias
                $eventArgs.Graphics.DrawPath($borderPen,$cardPath)
            } finally {
                $borderPen.Dispose()
                $cardPath.Dispose()
            }
        })
        $pic=New-Object Windows.Forms.PictureBox; $pic.Location='82,18'; $pic.Size='80,80'; $pic.SizeMode='Zoom'; $pic.BackColor=[Drawing.Color]::FromArgb(238,242,248)
        $logoFile=''; if($item.Logo){$logoFile=Join-Path $script:IconsDir $item.Logo}
        $imagePath=Select-LogoPath $item.File.Name $logoFile
        if($imagePath){try{$imageBytes=[IO.File]::ReadAllBytes($imagePath);$imageStream=[IO.MemoryStream]::new($imageBytes);try{$pic.Image=[Drawing.Image]::FromStream($imageStream)}finally{$imageStream.Dispose()}}catch{Write-Log "Could not load profile logo '$imagePath': $($_.Exception.Message)" 'WARN'}}
        $card.Controls.Add($pic)
        $label=New-Object Windows.Forms.Label; $label.Text=$item.Name; $label.Font=New-Object Drawing.Font('Segoe UI',11,[Drawing.FontStyle]::Bold); $label.Location='13,112'; $label.Size='219,36'; $label.TextAlign='MiddleCenter'; $label.AutoEllipsis=$true; $label.Cursor='Hand'; $card.Controls.Add($label)
        $open=New-Object Windows.Forms.Button; $open.Text=Text 'open_profile'; $open.Location='15,162'; $open.Size='128,36'; $open.Tag=$item.File.FullName
        $open.Add_Click({Open-Shortcut $this.Tag}); $card.Controls.Add($open)
        $edit=New-Object Windows.Forms.Button; $edit.Text=Text 'edit'; $edit.Location='151,162'; $edit.Size='78,36'; $edit.Tag=$item
        $edit.Add_Click({if(Show-ProfileDialog $this.Tag){Refresh-Cards}}); $card.Controls.Add($edit)
        $delete=New-Object Windows.Forms.Button; $delete.Name='DeleteProfileButton'; $delete.Text=''; $delete.Size='32,32'; $delete.Location='205,8'; $delete.Anchor='Top,Right'; $delete.FlatStyle='Flat'; $delete.FlatAppearance.BorderSize=0; $delete.AccessibleName=Text 'delete_profile'; $delete.AccessibleRole='PushButton'; $delete.Tag=$item
        $delete.Image=if($script:LauncherSettings.DarkMode){$script:DeleteDarkIcon}else{$script:DeleteLightIcon}; $delete.ImageAlign='MiddleCenter'
        $delete.Add_MouseEnter({Start-IconTransition $this $script:DeleteHoverIcon})
        $delete.Add_MouseLeave({$icon=if($script:LauncherSettings.DarkMode){$script:DeleteDarkIcon}else{$script:DeleteLightIcon};Start-IconTransition $this $icon})
        $script:ToolTips.SetToolTip($delete,(Text 'delete_profile')); $delete.Add_Click({Remove-Profile $this.Tag}); $card.Controls.Add($delete)
        $card.Add_Click({Open-Shortcut $this.Tag.File.FullName})
        $label.Add_Click({Open-Shortcut $this.Parent.Tag.File.FullName}); $pic.Add_Click({Open-Shortcut $this.Parent.Tag.File.FullName})
        $flow.Controls.Add($card)
        Apply-Theme $card
    }
    $flow.ResumeLayout()
    Update-CardLayout
}
$flow.Add_SizeChanged({Update-CardLayout})
$shortcutDragEnter={
    param($sender,$eventArgs)
    $files=$eventArgs.Data.GetData([Windows.Forms.DataFormats]::FileDrop)
    if(@($files|Where-Object { [IO.Path]::GetExtension($_).ToLowerInvariant() -in '.lnk','.url' }).Count -gt 0){$eventArgs.Effect=[Windows.Forms.DragDropEffects]::Copy}else{$eventArgs.Effect=[Windows.Forms.DragDropEffects]::None}
}
$shortcutDrop={
    param($sender,$eventArgs)
    $files=$eventArgs.Data.GetData([Windows.Forms.DataFormats]::FileDrop)
    $shortcut=$files|Where-Object { [IO.Path]::GetExtension($_).ToLowerInvariant() -in '.lnk','.url' -and (Test-Path -LiteralPath $_) }|Select-Object -First 1
    if($shortcut){if(Show-ProfileDialog $null $shortcut){Refresh-Cards}}
}
$dropZone.Add_DragEnter($shortcutDragEnter); $dropLabel.Add_DragEnter($shortcutDragEnter)
$dropZone.Add_DragDrop($shortcutDrop); $dropLabel.Add_DragDrop($shortcutDrop)
$script:SettingsButton.Add_Click({Show-SettingsDialog})
$script:CreateShortcutButton.Add_Click({
    try {
        $shortcutScript=Join-Path $script:Root 'Create-Desktop-Shortcut.ps1'
        if(-not (Test-Path -LiteralPath $shortcutScript)){throw 'Create-Desktop-Shortcut.ps1 is missing.'}
        & $shortcutScript
        if($LASTEXITCODE -eq 0){[Windows.Forms.MessageBox]::Show((Text 'desktop_shortcut_created'),(Text 'settings'))|Out-Null}
    } catch {
        Write-Log "Desktop shortcut creation failed: $($_.Exception.Message)" 'ERROR'
        [Windows.Forms.MessageBox]::Show(((Text 'desktop_shortcut_failed')+"`r`n"+$_.Exception.Message),(Text 'settings'))|Out-Null
    } finally {
        $script:LauncherSettings.HideCreateShortcutButton=$true
        Save-LauncherSettings
        $script:CreateShortcutPanel.Visible=($script:CurrentCategory -ne 'All')
    }
})
$script:ThemeButton.Add_Click({Set-DarkMode (-not [bool]$script:LauncherSettings.DarkMode)})
Refresh-CategoryButtons
foreach($category in (Get-CategoryNames)){if((ConvertTo-CategorySlug $category) -eq $script:RequestedCategorySlug){$script:CurrentCategory=$category;break}}
Set-CurrentCategory $script:CurrentCategory
Apply-Theme $script:Form
if($script:LauncherSettings.RunLauncherFullScreen){$script:Form.WindowState='Maximized';$script:Form.FormBorderStyle='None'}
$script:Form.Add_Shown({if($script:LauncherSettings.CheckForUpdatesAutomatically){Check-ForUpdates $false}})
Write-Log 'Showing main launcher window.'
[void]$script:Form.ShowDialog()
Write-Log 'Launcher closed.'
if($script:LogWriter){try{$script:LogWriter.Dispose()}catch{}}
} catch {
    $detail = ($_ | Out-String)
    Write-Log ("Unhandled launcher error:`r`n"+$detail) 'ERROR'
    try {[Windows.Forms.MessageBox]::Show($detail,'AnLauncher - fatal error',[Windows.Forms.MessageBoxButtons]::OK,[Windows.Forms.MessageBoxIcon]::Error)|Out-Null}catch{}
    if($script:LogWriter){try{$script:LogWriter.Dispose()}catch{}}
}





