#Requires -Version 7.0
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $projectRoot 'backend'
$python = Join-Path $backend '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw '请先执行 scripts/Install-Dev.ps1。' }
Push-Location $backend
try {
    & $python -m ruff format --check app tests migrations run.py
    if ($LASTEXITCODE -ne 0) { throw '后端格式检查失败。' }
    & $python -m ruff check app tests migrations run.py
    if ($LASTEXITCODE -ne 0) { throw '后端静态检查失败。' }
    & $python -m mypy
    if ($LASTEXITCODE -ne 0) { throw '后端类型检查失败。' }
    & $python -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw '后端测试失败。' }
} finally { Pop-Location }
