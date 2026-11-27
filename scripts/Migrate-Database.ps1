#Requires -Version 7.0
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $projectRoot 'backend'
$python = Join-Path $backend '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw '请先执行 scripts/Install-Dev.ps1。' }
# 目标只由明确的 JOYFIT_RUNTIME_DIR / backend/.env 决定；不会初始化业务种子。
& $python -X utf8 -m alembic -c (Join-Path $backend 'alembic.ini') upgrade head
if ($LASTEXITCODE -ne 0) { throw "数据库迁移失败，退出码 $LASTEXITCODE。" }
