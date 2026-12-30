param(
  [string]$Conda = 'conda',
  [string]$PgData = 'runtime/pgdata',
  [int]$Port = 55432,
  [string]$BinDir = ''
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$PgData = [System.IO.Path]::GetFullPath((Join-Path $root $PgData))
if ($BinDir) {
  $bin = $BinDir
} else {
  $bin = ((& $Conda run -n qiyu python -c "import os,sys;print(os.path.join(sys.prefix,'Library','bin'))") | Select-Object -First 1).Trim()
}
if ($LASTEXITCODE -ne 0 -or !(Test-Path $bin)) { throw 'Cannot locate PostgreSQL bin in qiyu env; run setup.ps1 first' }
$pgCtl = Join-Path $bin 'pg_ctl.exe'
$pgIsReady = Join-Path $bin 'pg_isready.exe'
& $pgIsReady -h 127.0.0.1 -p $Port | Out-Null
if ($LASTEXITCODE -eq 0) { Write-Output "Local PostgreSQL ready at 127.0.0.1:$Port"; exit 0 }
if (!(Test-Path (Join-Path $PgData 'PG_VERSION'))) { throw "Data directory not initialized: $PgData" }
& $pgCtl -D $PgData -l (Join-Path $root 'runtime/pg.log') -o "-p $Port -c listen_addresses=127.0.0.1" -w -t 180 start
if ($LASTEXITCODE -ne 0) { throw 'Local PostgreSQL failed to start' }
& $pgIsReady -h 127.0.0.1 -p $Port
Write-Output "Local PostgreSQL started (127.0.0.1:$Port, data: $PgData)"
