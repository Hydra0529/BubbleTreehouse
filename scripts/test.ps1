$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\environment.ps1"
Set-Location (Split-Path $PSScriptRoot -Parent)
& .\.venv\Scripts\python.exe -m pytest -q
if ($LASTEXITCODE -ne 0) { throw 'Tests failed' }
