param([string]$Conda = 'conda')
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
# 本地 conda PostgreSQL 19 轨（默认）
& (Join-Path $PSScriptRoot 'start-pg.ps1') -Conda $Conda
$bin = ((& $Conda run -n qiyu python -c "import os,sys;print(os.path.join(sys.prefix,'Library','bin'))") | Select-Object -First 1).Trim()
$psql = Join-Path $bin 'psql.exe'
$env:PGPASSWORD = 'qiyu_local_only'
$exists = & $psql -h 127.0.0.1 -p 55432 -U qiyu -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='qiyu_test'"
if ($exists.Trim() -ne '1') { & $psql -h 127.0.0.1 -p 55432 -U qiyu -d postgres -c 'CREATE DATABASE qiyu_test' }
Remove-Item Env:PGPASSWORD
$env:DATABASE_URL = 'postgresql+psycopg://qiyu:qiyu_local_only@127.0.0.1:55432/qiyu_test'
Push-Location apps/api
try {
  & $Conda run -n qiyu python -m alembic upgrade head
  & $Conda run -n qiyu python -m app.db.checkpoints
  & $Conda run --no-capture-output -n qiyu python -m pytest -q --tb=short --junitxml=../../runtime/pytest.xml
  if ($LASTEXITCODE -ne 0) { throw 'Tests failed' }
} finally { Pop-Location; Remove-Item Env:DATABASE_URL }
