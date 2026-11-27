#Requires -Version 7.0
[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ToolArguments
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $projectRoot 'backend'
$python = Join-Path $backend '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw '请先执行 scripts/Install-Dev.ps1。' }
Push-Location $backend
try {
    & $python -X utf8 -m app.data_tools @ToolArguments
    if ($LASTEXITCODE -ne 0) { throw "数据工具已停止，退出码 $LASTEXITCODE；请检查脱敏报告。" }
} finally { Pop-Location }
