param(
  [string]$Conda = 'conda',
  [switch]$SkipFlow
)
# Qiyu one-command demo launcher (idempotent). ASCII-only for Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
New-Item -ItemType Directory -Force -Path (Join-Path $root 'runtime/logs') | Out-Null
# Resolve qiyu python directly to avoid conda-run console noise and encoding issues
$qiyuPy = ((& $Conda run -n qiyu python -c "import sys;print(sys.executable)") |
  Where-Object { $_ -is [string] -and $_.Trim() -match 'python\.exe$' } | Select-Object -First 1).Trim()
if (!$qiyuPy -or !(Test-Path $qiyuPy)) { throw "Cannot resolve qiyu python; run setup.ps1 first" }

function Test-Url([string]$url) {
  try {
    $code = & curl.exe -s --noproxy '*' -m 4 -o NUL -w '%{http_code}' $url
    return ($code -eq '200')
  } catch { return $false }
}

Write-Output '[1/5] Local PostgreSQL...'
$pgBin = Join-Path (Split-Path $qiyuPy -Parent) 'Library/bin'
& (Join-Path $PSScriptRoot 'start-pg.ps1') -Conda $Conda -BinDir $pgBin

Write-Output '[2/5] Migrations & synthetic seeds...'
$env:DATABASE_URL = 'postgresql+psycopg://qiyu:qiyu_local_only@127.0.0.1:55432/qiyu'
Push-Location (Join-Path $root 'apps/api')
try {
  & $qiyuPy -m alembic upgrade head
  foreach ($m in 'app.db.seed','app.db.checkpoints','app.db.demo','app.db.access_demo','app.db.accounts_demo') {
    & $qiyuPy -m $m | Out-Null
  }
} finally { Pop-Location; Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue }

# Windows env vars are case-insensitive; duplicate HTTP(S)_PROXY casings break Start-Process.
foreach ($name in @('HTTP_PROXY','HTTPS_PROXY','http_proxy','https_proxy','ALL_PROXY','all_proxy')) {
  Remove-Item Env:$name -ErrorAction SilentlyContinue
}

Write-Output '[3/5] Backend API (127.0.0.1:8000)...'
if (!(Test-Url 'http://127.0.0.1:8000/health')) {
  $apiLog = Join-Path $root 'runtime/logs/demo-api.log'
  $apiErr = Join-Path $root 'runtime/logs/demo-api.err.log'
  Start-Process -FilePath $qiyuPy -ArgumentList @('-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000') `
    -WorkingDirectory (Join-Path $root 'apps/api') -RedirectStandardOutput $apiLog -RedirectStandardError $apiErr -WindowStyle Hidden
  for ($i = 0; $i -lt 30; $i++) { Start-Sleep -Seconds 1; if (Test-Url 'http://127.0.0.1:8000/health') { break } }
}
if (!(Test-Url 'http://127.0.0.1:8000/health')) { throw 'Backend failed to become healthy; see runtime/logs/demo-api.log' }

Write-Output '[4/5] Web UI (127.0.0.1:5174)...'
if (!(Test-Url 'http://127.0.0.1:5174/')) {
  $webLog = Join-Path $root 'runtime/logs/demo-web.log'
  $webErr = Join-Path $root 'runtime/logs/demo-web.err.log'
  Start-Process -FilePath 'cmd.exe' -ArgumentList @('/c','npm run dev -- --port 5174 --host 127.0.0.1') `
    -WorkingDirectory (Join-Path $root 'apps/web') -RedirectStandardOutput $webLog -RedirectStandardError $webErr -WindowStyle Hidden
  for ($i = 0; $i -lt 30; $i++) { Start-Sleep -Seconds 1; if (Test-Url 'http://127.0.0.1:5174/') { break } }
}
if (!(Test-Url 'http://127.0.0.1:5174/')) { throw 'Web UI failed to become healthy; see runtime/logs/demo-web.log' }

$mode = (& curl.exe -s --noproxy '*' -m 4 http://127.0.0.1:8000/health)
Write-Output "[5/5] Health: $mode"
if (!$SkipFlow) {
  & $qiyuPy (Join-Path $PSScriptRoot 'demo-flow.py')
  if ($LASTEXITCODE -ne 0) { throw 'Demo flow reported failures; see runtime/e2e/demo-flow-report.json' }
}

Write-Output ''
Write-Output '================ QIYU DEMO READY ================'
Write-Output '  Web : http://127.0.0.1:5174/'
Write-Output '  API : http://127.0.0.1:8000/docs'
Write-Output '  Dev login password : qiyu-demo'
Write-Output '  Accounts: DEMO_M1 manager / DEMO_F1 front_desk /'
Write-Output '            DEMO_M2 readonly / DEMO_E1 beautician / DEMO_C1 customer'
Write-Output '  Password accounts  : demo.manager / demo.frontdesk / demo.staff / demo.customer'
Write-Output '  Password           : Qiyu-demo-2026!'
Write-Output '================================================='
