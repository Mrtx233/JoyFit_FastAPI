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
    & $python -X utf8 (Join-Path $backend 'run.py')
    if ($LASTEXITCODE -ne 0) { throw "后端启动失败，退出码 $LASTEXITCODE。" }
} finally { Pop-Location }
