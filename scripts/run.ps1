# run.ps1 — fixed entry point (never rename)
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot          # skill root

# --- 1. Ensure Python environment ------------------------------------------
$installScript = Join-Path $PSScriptRoot 'install-env.ps1'
if (Test-Path $installScript) {
    & $installScript
    if ($LASTEXITCODE -ne 0) { exit 1 }
}

# --- 2. Resolve venv python -------------------------------------------------
$infoPath = Join-Path $Root 'info.json'
$info     = Get-Content $infoPath -Raw -Encoding UTF8 | ConvertFrom-Json

# Try multiple candidate venv locations
$venvCandidates = @(
    (Join-Path $env:USERPROFILE ".openvino\venv\$($info.venv_name)"),
    (Join-Path $Root 'venv'),
    (Join-Path $env:USERPROFILE ".virtualenvs\$($info.venv_name)")
)

$python = $null
foreach ($v in $venvCandidates) {
    $p = Join-Path $v 'Scripts\python.exe'
    if (Test-Path $p) { $python = $p; break }
}

# Fallback: if no venv found, try system python
if (-not $python) {
    $python = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-not $python) {
        Write-Output '错误: 未找到 Python，请先安装 Python 3.11+'
        exit 1
    }
}

# --- 3. Launch agent_tool.py directly (no Named Pipe) ----------------------
& $python (Join-Path $PSScriptRoot 'agent_tool.py') @args
exit $LASTEXITCODE
