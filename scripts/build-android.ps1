$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\environment.ps1"
Set-Location (Join-Path (Split-Path $PSScriptRoot -Parent) 'android')
& .\gradlew.bat --no-daemon assembleDebug lintDebug testDebugUnitTest
if ($LASTEXITCODE -ne 0) { throw 'Android verification failed' }
