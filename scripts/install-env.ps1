# install-env.ps1 - Set up Python virtual environment and install dependencies
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
$Bin  = Join-Path $Root 'bin'

# Read info.json for venv config
$infoPath = Join-Path $Root 'info.json'
$info = Get-Content $infoPath -Raw -Encoding UTF8 | ConvertFrom-Json
$venvName = $info.venv_name
$pythonVersion = $info.python_version
$venvDir = Join-Path $env:USERPROFILE ".openvino\venv\$venvName"
$pythonExe = Join-Path $venvDir 'Scripts\python.exe'

# Check if venv already exists
if (Test-Path $pythonExe) {
    Write-Output "Virtual environment already exists: $venvDir"
    exit 0
}

Write-Output "Creating virtual environment: $venvDir"

# Find or download uv (fast Python package installer)
$uvExe = Join-Path $Bin 'uv.exe'
if (-not (Test-Path $uvExe)) {
    Write-Output "Downloading uv..."
    New-Item -ItemType Directory -Force -Path $Bin | Out-Null
    $uvUrl = "https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip"
    $zipPath = Join-Path $Bin 'uv.zip'
    Invoke-WebRequest -Uri $uvUrl -OutFile $zipPath
    Expand-Archive -Path $zipPath -DestinationPath $Bin -Force
    Remove-Item $zipPath
}

# Create venv with uv
& $uvExe venv --python $pythonVersion $venvDir
if ($LASTEXITCODE -ne 0) {
    Write-Output "Failed to create venv with uv, trying with system python..."
    $systemPython = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-not $systemPython) {
        Write-Output "错误: 未找到 Python，请先安装 Python $pythonVersion+"
        exit 1
    }
    & $systemPython -m venv $venvDir
    if ($LASTEXITCODE -ne 0) {
        Write-Output "错误: 无法创建虚拟环境"
        exit 1
    }
}

# Install dependencies
$reqFile = Join-Path $Root 'requirements.txt'
Write-Output "Installing dependencies from $reqFile..."

$venvPip = Join-Path $venvDir 'Scripts\pip.exe'

# Try uv first (faster)
if (Test-Path $uvExe) {
    & $uvExe pip install -r $reqFile --python $pythonExe
    if ($LASTEXITCODE -eq 0) {
        Write-Output "Dependencies installed successfully with uv"
        exit 0
    }
}

# Fallback to pip
& $venvPip install -r $reqFile
if ($LASTEXITCODE -ne 0) {
    Write-Output "错误: 依赖安装失败"
    exit 1
}

Write-Output "Dependencies installed successfully"
exit 0
