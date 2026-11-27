#Requires -Version 7.0
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $projectRoot 'frontend')
try {
    & npm run dev
    if ($LASTEXITCODE -ne 0) { throw "前端启动失败，退出码 $LASTEXITCODE。" }
} finally { Pop-Location }
