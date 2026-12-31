param([string]$Conda = 'conda')
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
if (!(& $Conda env list | Select-String -Pattern '\bqiyu\b')) {
  & $Conda env create -f environment.yml
  if ($LASTEXITCODE -ne 0) { throw 'Conda env creation failed' }
}
Push-Location apps/api
& $Conda run -n qiyu python -m pip install -r requirements.lock
if ($LASTEXITCODE -ne 0) { throw 'Python deps install failed' }
if (!(Test-Path .env)) { Copy-Item .env.example .env }
Pop-Location
# 本地 conda PostgreSQL 19 轨（默认）；Docker Compose 轨见 README，两轨端口相同不可并行。
& (Join-Path $PSScriptRoot 'start-pg.ps1') -Conda $Conda
Push-Location apps/api
& $Conda run -n qiyu python -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw 'DB migration failed' }
foreach ($module in 'app.db.seed','app.db.checkpoints','app.db.demo','app.db.brief_demo','app.db.people_demo','app.db.journey_demo','app.db.access_demo','app.db.accounts_demo') {
  & $Conda run -n qiyu python -m $module
  if ($LASTEXITCODE -ne 0) { throw "Synthetic data setup failed: $module" }
}
Pop-Location
Push-Location apps/web
npm ci
if ($LASTEXITCODE -ne 0) { throw 'Frontend deps install failed' }
Pop-Location
Write-Output 'Qiyu local dev env ready: run start-api.ps1 and start-web.ps1.'
