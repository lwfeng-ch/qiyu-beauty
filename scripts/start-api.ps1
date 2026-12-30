param([string]$Conda = 'conda')
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '../apps/api')
& $Conda run --no-capture-output -n qiyu python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
