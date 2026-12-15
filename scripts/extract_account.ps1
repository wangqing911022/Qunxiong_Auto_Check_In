param(
    [string]$AdbPath = "",
    [string]$Address = "127.0.0.1:7555",
    [string]$Package = "com.qfgame.boxapp",
    [string]$SrvId = "30010",
    [switch]$Copy
)

# adb writes informational lines (daemon start, "already connected") to stderr;
# keep native-command stderr non-terminating and validate state explicitly below.
$ErrorActionPreference = "Continue"

function Find-Adb {
    if ($AdbPath) {
        if (Test-Path -LiteralPath $AdbPath) { return $AdbPath }
        throw "ADB not found at: $AdbPath"
    }
    if ($env:MUMU_ADB -and (Test-Path -LiteralPath $env:MUMU_ADB)) {
        return $env:MUMU_ADB
    }

    $candidates = @()
    $roots = @($env:ProgramFiles, ${env:ProgramFiles(x86)}, "D:\Program Files", "C:\Program Files", "D:\Software1")
    foreach ($root in $roots) {
        if (-not $root) { continue }
        $candidates += (Join-Path $root "Netease\MuMuPlayer-12.0\shell\adb.exe")
        $candidates += (Join-Path $root "Netease\MuMuPlayer-12.0\nx_device\15.0\shell\adb.exe")
        $candidates += (Join-Path $root "Netease\MuMuPlayerGlobal-12.0\shell\adb.exe")
        $candidates += (Join-Path $root "Netease\MuMuPlayer-12.0\nx_main\adb.exe")
        $candidates += (Join-Path $root "MuMuPlayer\nx_device\15.0\shell\adb.exe")
        $candidates += (Join-Path $root "MuMu\MuMuPlayer\nx_device\15.0\shell\adb.exe")
    }
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate)) { return $candidate }
    }

    $cmd = Get-Command adb -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    throw "MuMu adb.exe not found. Pass -AdbPath <path-to-adb.exe>."
}

$explicitAddress = $PSBoundParameters.ContainsKey("Address")
$adb = Find-Adb
Write-Host "Using adb: $adb"

$candidates = @($Address)
if (-not $explicitAddress) {
    $candidates = @(
        "127.0.0.1:7555",
        "127.0.0.1:16384",
        "127.0.0.1:16385",
        "127.0.0.1:7556",
        "127.0.0.1:5555"
    )
}

$Address = $null
foreach ($candidate in $candidates) {
    & $adb connect $candidate 2>$null | Out-Null
    Start-Sleep -Milliseconds 400
    $state = (& $adb -s $candidate get-state 2>$null | Out-String).Trim()
    if ($state -eq "device") {
        $Address = $candidate
        break
    }
}
if (-not $Address) {
    throw "No MuMu device found (tried: $($candidates -join ', ')). Start MuMu and enable ADB debugging, or pass -Address."
}
Write-Host "Device: $Address"

# The app's WebView credentials are only readable as root.
& $adb -s $Address root | Out-Null
Start-Sleep -Seconds 2
& $adb -s $Address wait-for-device | Out-Null

$prefsPath = "/data/data/$Package/shared_prefs/FlutterSharedPreferences.xml"
$xmlLines = & $adb -s $Address shell "cat $prefsPath" 2>$null
if (-not $xmlLines) {
    throw "Cannot read $prefsPath. Is the app installed and logged in on this device?"
}
$xmlText = ($xmlLines -join "`n")

$match = [regex]::Match(
    $xmlText,
    '<string\s+name="flutter\.loginUserDataKey">(.*?)</string>',
    [System.Text.RegularExpressions.RegexOptions]::Singleline
)
if (-not $match.Success) {
    throw "flutter.loginUserDataKey not found. Open the app and log in first."
}

$jsonText = [System.Net.WebUtility]::HtmlDecode($match.Groups[1].Value)
$data = $jsonText | ConvertFrom-Json
if (-not $data.userid -or -not $data.base64st -or -not $data.unicodebase64username) {
    throw "Login data is incomplete. Open the app and log in again."
}

$label = "account"
if ($data.utf8username) {
    $label = [string]$data.utf8username
} else {
    $labelMatch = [regex]::Match($xmlText, '<string\s+name="flutter\.accountKey">(.*?)</string>')
    if ($labelMatch.Success) {
        $label = [System.Net.WebUtility]::HtmlDecode($labelMatch.Groups[1].Value)
    }
}

$entry = "user=$label; srv_id=$SrvId; uid=$($data.userid); userName=$($data.unicodebase64username); st=$($data.base64st);"

Write-Host ""
Write-Host "Copy the line below into GitHub Actions Secret QXBOX_ACCOUNT:"
Write-Host ""
Write-Output $entry

if ($Copy) {
    Set-Clipboard -Value $entry
    Write-Host ""
    Write-Host "Copied to clipboard."
}
param(
    [string]$AdbPath = "",
    [string]$Address = "127.0.0.1:7555",
    [string]$Package = "com.qfgame.boxapp",
    [string]$SrvId = "30010",
    [switch]$Copy
)

$ErrorActionPreference = "Stop"

function Find-Adb {
    if ($AdbPath) {
        if (Test-Path -LiteralPath $AdbPath) { return $AdbPath }
        throw "ADB not found at: $AdbPath"
    }
    if ($env:MUMU_ADB -and (Test-Path -LiteralPath $env:MUMU_ADB)) {
        return $env:MUMU_ADB
    }

    $candidates = @()
    $roots = @($env:ProgramFiles, ${env:ProgramFiles(x86)}, "D:\Program Files", "C:\Program Files", "D:\Software1")
    foreach ($root in $roots) {
        if (-not $root) { continue }
        $candidates += (Join-Path $root "Netease\MuMuPlayer-12.0\shell\adb.exe")
        $candidates += (Join-Path $root "Netease\MuMuPlayer-12.0\nx_device\15.0\shell\adb.exe")
        $candidates += (Join-Path $root "Netease\MuMuPlayerGlobal-12.0\shell\adb.exe")
        $candidates += (Join-Path $root "Netease\MuMuPlayer-12.0\nx_main\adb.exe")
        $candidates += (Join-Path $root "MuMuPlayer\nx_device\15.0\shell\adb.exe")
        $candidates += (Join-Path $root "MuMu\MuMuPlayer\nx_device\15.0\shell\adb.exe")
    }
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate)) { return $candidate }
    }

    $cmd = Get-Command adb -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    throw "MuMu adb.exe not found. Pass -AdbPath <path-to-adb.exe>."
}

$explicitAddress = $PSBoundParameters.ContainsKey("Address")
$adb = Find-Adb
Write-Host "Using adb: $adb"

$candidates = @($Address)
if (-not $explicitAddress) {
    $candidates = @(
        "127.0.0.1:7555",
        "127.0.0.1:16384",
        "127.0.0.1:16385",
        "127.0.0.1:7556",
        "127.0.0.1:5555"
    )
}

$Address = $null
foreach ($candidate in $candidates) {
    & $adb connect $candidate 2>$null | Out-Null
    Start-Sleep -Milliseconds 400
    $state = (& $adb -s $candidate get-state 2>$null | Out-String).Trim()
    if ($state -eq "device") {
        $Address = $candidate
        break
    }
}
if (-not $Address) {
    throw "No MuMu device found (tried: $($candidates -join ', ')). Start MuMu and enable ADB debugging, or pass -Address."
}
Write-Host "Device: $Address"

# The app's WebView credentials are only readable as root.
& $adb -s $Address root | Out-Null
Start-Sleep -Seconds 2
& $adb -s $Address wait-for-device | Out-Null

$prefsPath = "/data/data/$Package/shared_prefs/FlutterSharedPreferences.xml"
$xmlLines = & $adb -s $Address shell "cat $prefsPath" 2>$null
if (-not $xmlLines) {
    throw "Cannot read $prefsPath. Is the app installed and logged in on this device?"
}
$xmlText = ($xmlLines -join "`n")

$match = [regex]::Match(
    $xmlText,
    '<string\s+name="flutter\.loginUserDataKey">(.*?)</string>',
    [System.Text.RegularExpressions.RegexOptions]::Singleline
)
if (-not $match.Success) {
    throw "flutter.loginUserDataKey not found. Open the app and log in first."
}

$jsonText = [System.Net.WebUtility]::HtmlDecode($match.Groups[1].Value)
$data = $jsonText | ConvertFrom-Json
if (-not $data.userid -or -not $data.base64st -or -not $data.unicodebase64username) {
    throw "Login data is incomplete. Open the app and log in again."
}

$label = "account"
if ($data.utf8username) {
    $label = [string]$data.utf8username
} else {
    $labelMatch = [regex]::Match($xmlText, '<string\s+name="flutter\.accountKey">(.*?)</string>')
    if ($labelMatch.Success) {
        $label = [System.Net.WebUtility]::HtmlDecode($labelMatch.Groups[1].Value)
    }
}

$entry = "user=$label; srv_id=$SrvId; uid=$($data.userid); userName=$($data.unicodebase64username); st=$($data.base64st);"

Write-Host ""
Write-Host "Copy the line below into GitHub Actions Secret QXBOX_ACCOUNT:"
Write-Host ""
Write-Output $entry

if ($Copy) {
    Set-Clipboard -Value $entry
    Write-Host ""
    Write-Host "Copied to clipboard."
}
