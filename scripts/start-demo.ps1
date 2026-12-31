param(
  [string]$Conda = 'conda',
  [switch]$SkipFlow,
  [switch]$Assistant
)
# This script is ASCII-only for Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path

function Get-QiyuLocalText([string]$url) {
  $content = & curl.exe -q -fs --noproxy '*' --max-time 4 $url
  if ($LASTEXITCODE -eq 0) { return $content -join [Environment]::NewLine }
}

function Test-QiyuApi([string]$base) {
  try {
    $health = Get-QiyuLocalText "$base/health" | ConvertFrom-Json
    $modeOk = ($health.mode -eq 'stub') -or ($Assistant -and $health.mode -eq 'live')
    if ($health.application -ne 'qiyu' -or !$modeOk) { return $false }
    if ($Assistant -and $health.assistant -ne 'live') { return $false }
    if (!$Assistant -and $health.assistant -eq 'live') { return $false }
    $spec = Get-QiyuLocalText "$base/openapi.json" | ConvertFrom-Json
    $requiredRoutes = @{
      '/business-brief' = 'post'
      '/concierge/guide' = 'post'
      '/publishing/studio/generate' = 'post'
      '/entry/register' = 'post'
      '/team-ops/scope' = 'post'
      '/journey/contact' = 'post'
      '/walkins' = 'post'
      '/copilot/turn' = 'post'
      '/copilot/tasks' = 'get'
      '/ai-quality/summary' = 'get'
      '/growth/events' = 'post'
      '/growth/attribution' = 'get'
    }
    foreach ($path in $requiredRoutes.Keys) {
      if (!$spec.paths.$path.($requiredRoutes[$path])) { return $false }
    }
    return $null -ne $spec.components.schemas.WorkInput.properties.offer
  } catch { return $false }
}

function Test-QiyuWeb([string]$base) {
  $html = Get-QiyuLocalText "$base/"
  # Verify both the Vite entry point and the actual API served through its proxy.
  return ($html -match '/src/main\.ts' -and $html -match '/@vite/client' -and (Test-QiyuApi "$base/api"))
}

function Get-QiyuPortPair {
  $ports = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port
  $pairs = @(@{Api=8000;Web=5174}, @{Api=8013;Web=5180}, @{Api=8021;Web=5188}, @{Api=8030;Web=5190})
  if ($Assistant) { [array]::Reverse($pairs) }
  foreach ($pair in $pairs) {
    if ($ports -contains $pair.Api -and !(Test-QiyuApi "http://127.0.0.1:$($pair.Api)")) { continue }
    if ($ports -contains $pair.Web -and !(Test-QiyuWeb "http://127.0.0.1:$($pair.Web)")) { continue }
    return $pair
  }
  throw 'Ports 8000/5174, 8013/5180, 8021/5188 and 8030/5190 are occupied by incompatible services. Free a pair or check the existing Qiyu demo. No service was stopped.'
}

function Wait-QiyuService([string]$base, [string]$kind, [Diagnostics.Process]$process, [string]$log) {
  for ($i = 0; $i -lt 40; $i++) {
    if ($process.HasExited) { break }
    if ($kind -eq 'API') {
      if (Test-QiyuApi $base) { return }
    } elseif (Test-QiyuWeb $base) { return }
    Start-Sleep -Seconds 1
  }
  throw "$kind did not pass Qiyu health and feature checks at $base. See $log"
}

$pair = Get-QiyuPortPair
$apiPort = $pair.Api
$webPort = $pair.Web
$apiBase = "http://127.0.0.1:$apiPort"
$webBase = "http://127.0.0.1:$webPort"
if ($apiPort -ne 8000) {
  Write-Output "Default ports are busy or incompatible. Using $apiPort/$webPort without interrupting running services."
}

$previous = @{}
Push-Location $root
try {
  New-Item -ItemType Directory -Force -Path (Join-Path $root 'runtime/logs') | Out-Null
  $qiyuPy = & $Conda run -n qiyu python -c "import sys;print(sys.executable)" |
    Where-Object { $_ -is [string] -and $_.Trim() -match 'python\.exe$' } | Select-Object -Last 1
  if ($LASTEXITCODE -ne 0 -or !$qiyuPy -or !(Test-Path -LiteralPath $qiyuPy.Trim())) {
    throw 'Cannot resolve qiyu python; run setup.ps1 first'
  }
  $qiyuPy = $qiyuPy.Trim()

  Write-Output '[1/5] Local PostgreSQL...'
  $pgBin = Join-Path (Split-Path $qiyuPy -Parent) 'Library/bin'
  & (Join-Path $PSScriptRoot 'start-pg.ps1') -Conda $Conda -BinDir $pgBin

  # Restrict this launcher and its children to local demo settings. Restore the caller below.
  $settings = @{
    DATABASE_URL = 'postgresql+psycopg://qiyu:qiyu_local_only@127.0.0.1:55432/qiyu'
    DEV_LOGIN = 'true'
    MODEL_MODE = 'stub'
    QIYU_DRAFT_ASSIST = 'false'
    QIYU_COPILOT_MODE = $(if ($Assistant) { 'live' } else { 'local' })
    QIYU_DOUYIN_LIVE = '0'
    QIYU_LOCAL_API_PORT = [string]$apiPort
    DEMO_BASE = $apiBase
    HTTP_PROXY = $null
    HTTPS_PROXY = $null
    ALL_PROXY = $null
  }
  foreach ($key in $settings.Keys) {
    $previous[$key] = [Environment]::GetEnvironmentVariable($key)
    [Environment]::SetEnvironmentVariable($key, $settings[$key])
  }

  Write-Output '[2/5] Migrations & synthetic seeds...'
  Push-Location (Join-Path $root 'apps/api')
  try {
    & $qiyuPy -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Database migration failed' }
    $seedModules = @('app.db.seed','app.db.checkpoints','app.db.demo','app.db.brief_demo','app.db.people_demo','app.db.journey_demo','app.db.access_demo','app.db.accounts_demo')
    foreach ($module in $seedModules) {
      & $qiyuPy -m $module | Out-Null
      if ($LASTEXITCODE -ne 0) { throw "Synthetic data setup failed: $module" }
    }
    $seedSummary = [ordered]@{
      generatedAt = (Get-Date).ToUniversalTime().ToString('o')
      dataMode = 'synthetic'
      sampleDataset = 'workbench-v1'
      seedModules = $seedModules
      roles = @('manager','front_desk','readonly','beautician','customer')
      accounts = @('DEMO_M1','DEMO_M3','DEMO_F1','DEMO_M2','DEMO_E1','DEMO_C1')
      idempotent = $true
      externalWrites = $false
    }
    $seedSummary | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $root 'runtime/demo-seed-summary.json') -Encoding UTF8
  } finally { Pop-Location }

  Write-Output "[3/5] Backend API ($apiBase)..."
  if (!(Test-QiyuApi $apiBase)) {
    $apiErr = Join-Path $root "runtime/logs/demo-api-$apiPort.err.log"
    $launch = @{
      FilePath = $qiyuPy
      ArgumentList = @('-m','uvicorn','app.main:app','--host','127.0.0.1','--port',[string]$apiPort)
      WorkingDirectory = Join-Path $root 'apps/api'
      RedirectStandardOutput = Join-Path $root "runtime/logs/demo-api-$apiPort.log"
      RedirectStandardError = $apiErr
      WindowStyle = 'Hidden'
      PassThru = $true
    }
    $apiProcess = Start-Process @launch
    Wait-QiyuService $apiBase 'API' $apiProcess $apiErr
  }

  Write-Output "[4/5] Web UI ($webBase)..."
  if (!(Test-QiyuWeb $webBase)) {
    $webErr = Join-Path $root "runtime/logs/demo-web-$webPort.err.log"
    $launch = @{
      FilePath = (Get-Command node.exe -ErrorAction Stop).Source
      ArgumentList = @('node_modules/vite/bin/vite.js','--host','127.0.0.1','--strictPort','--port',[string]$webPort)
      WorkingDirectory = Join-Path $root 'apps/web'
      RedirectStandardOutput = Join-Path $root "runtime/logs/demo-web-$webPort.log"
      RedirectStandardError = $webErr
      WindowStyle = 'Hidden'
      PassThru = $true
    }
    $webProcess = Start-Process @launch
    Wait-QiyuService $webBase 'Web' $webProcess $webErr
  }

  Write-Output "[5/5] Qiyu API and web proxy verified at $webBase"
  if (!$SkipFlow) {
    & $qiyuPy (Join-Path $PSScriptRoot 'demo-flow.py')
    if ($LASTEXITCODE -ne 0) { throw 'Demo flow reported failures; see runtime/e2e/demo-flow-report.json' }
  }
} finally {
  foreach ($key in $previous.Keys) { [Environment]::SetEnvironmentVariable($key, $previous[$key]) }
  Pop-Location
}

Write-Output ''
Write-Output '================ QIYU DEMO READY ================'
Write-Output "  Web : $webBase/"
Write-Output "  API : $apiBase/docs"
Write-Output '  Dev login password : qiyu-demo'
Write-Output '  Accounts: DEMO_M1 manager / DEMO_M3 branch / DEMO_F1 front_desk /'
Write-Output '            DEMO_M2 readonly / DEMO_E1 beautician / DEMO_C1 customer'
Write-Output '  Password accounts  : demo.manager / demo.frontdesk / demo.staff / demo.customer'
Write-Output '  Password           : Qiyu-demo-2026!'
Write-Output '================================================='
