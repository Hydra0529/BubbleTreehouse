$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\environment.ps1"
$adb = 'H:\BubbleTreehouseDev\sdk\platform-tools\adb.exe'
$serial = 'emulator-5556'
$connected = & $adb devices
if (-not ($connected -match '^emulator-5556\s')) {
    Start-Process -FilePath 'H:\BubbleTreehouseDev\sdk\emulator\emulator.exe' -ArgumentList @('-avd','BubbleTreehouseV1','-port','5556','-gpu','swiftshader','-feature','-Vulkan','-no-snapshot') -WindowStyle Normal
}
$ready = $false
for ($attempt = 0; $attempt -lt 180; $attempt++) {
    $booted = & $adb -s $serial shell getprop sys.boot_completed 2>$null
    if ($booted -match '^1') { $ready = $true; break }
    Start-Sleep -Milliseconds 500
}
if (-not $ready) { throw 'Emulator did not finish booting' }
$projectRoot = Split-Path $PSScriptRoot -Parent
$apk = Join-Path $projectRoot 'outputs\BubbleTreehouse-v1-debug.apk'
if (-not (Test-Path $apk)) { $apk = Join-Path $projectRoot 'android\app\build\outputs\apk\debug\app-debug.apk' }
if (-not (Test-Path $apk)) { throw 'Build the debug APK first' }
& $adb -s $serial install -r $apk
if ($LASTEXITCODE -ne 0) { throw 'APK installation failed' }
& $adb -s $serial shell am start -n com.bubbletreehouse.app/.MainActivity
