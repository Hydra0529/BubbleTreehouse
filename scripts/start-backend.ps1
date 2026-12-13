param([int]$Port = 8000)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\environment.ps1"
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not $env:CHAT_MODE) { $env:CHAT_MODE = 'mock' }
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port $Port
