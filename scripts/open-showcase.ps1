param([int]$Port = 8767)
$ErrorActionPreference = 'Stop'
if ($Port -lt 1024 -or $Port -gt 65535) { throw 'Invalid preview port' }
. "$PSScriptRoot\environment.ps1"
$projectRoot = Split-Path $PSScriptRoot -Parent
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
Set-Location $projectRoot
& $python (Join-Path $PSScriptRoot 'build_showcase.py')
if ($LASTEXITCODE -ne 0) { throw 'Showcase build failed' }
$siteRoot = Join-Path $projectRoot 'outputs\showcase'
$logRoot = Join-Path $projectRoot 'outputs\showcase-preview-logs'
New-Item -ItemType Directory -Path $logRoot -Force | Out-Null
$listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($listener) {
    $existing = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener[0].OwningProcess)"
    if (-not $existing -or $existing.CommandLine -notlike "*http.server*$Port*outputs*showcase*") {
        throw "Port $Port is used by another application; choose a different port"
    }
} else {
    $process = Start-Process -FilePath $python -ArgumentList @('-m','http.server',"$Port",'--bind','127.0.0.1','--directory',('"' + $siteRoot + '"')) -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logRoot 'stdout.log') -RedirectStandardError (Join-Path $logRoot 'stderr.log') -PassThru
    $process.Id | Set-Content -LiteralPath (Join-Path $logRoot 'server.pid')
}
Start-Process "http://127.0.0.1:$Port"
