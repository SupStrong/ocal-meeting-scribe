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
$info     = Get-Content $infoPath -Raw | ConvertFrom-Json
$venv     = Join-Path $env:USERPROFILE ".openvino\venv\$($info.venv_name)"
$python   = Join-Path $venv 'Scripts\python.exe'

# Fallback: if venv doesn't exist, try system python
if (-not (Test-Path $python)) {
    $python = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-not $python) {
        Write-Output '错误: 未找到 Python，请先安装 Python 3.11+'
        exit 1
    }
}

# --- 3. Launch client (forward all args) -----------------------------------
& $python (Join-Path $PSScriptRoot 'client.py') @args
exit $LASTEXITCODE
