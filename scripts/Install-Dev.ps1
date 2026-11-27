#Requires -Version 7.0
[CmdletBinding()]
param([string]$Python = 'python')

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$toolRoot = Join-Path $projectRoot 'runtime/tools/uv'
$uv = Join-Path $toolRoot '.venv/Scripts/uv.exe'
$version = & $Python -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")'
if ($LASTEXITCODE -ne 0 -or $version -ne '3.12') {
    throw '本步锁定并验证 Python 3.12，请通过 -Python 指定其可执行文件。'
}

$previousUvCache = $env:UV_CACHE_DIR
$previousPipCache = $env:PIP_CACHE_DIR
$previousLinkMode = $env:UV_LINK_MODE
try {
    $env:UV_CACHE_DIR = Join-Path $projectRoot 'runtime/cache/uv'
    $env:PIP_CACHE_DIR = Join-Path $projectRoot 'runtime/cache/pip'
    $env:UV_LINK_MODE = 'copy'
    if (-not (Test-Path -LiteralPath $uv)) {
        & $Python -m venv (Join-Path $toolRoot '.venv')
        if ($LASTEXITCODE -ne 0) { throw '创建项目内 uv 工具环境失败。' }
        & (Join-Path $toolRoot '.venv/Scripts/python.exe') -m pip install --disable-pip-version-check 'uv==0.13.10'
        if ($LASTEXITCODE -ne 0) { throw '安装固定 uv 工具版本失败。' }
    }
    & $uv sync --locked --project (Join-Path $projectRoot 'backend') --python $Python
    if ($LASTEXITCODE -ne 0) { throw '后端锁定安装失败。' }
    Push-Location (Join-Path $projectRoot 'frontend')
    try {
        & npm ci
        if ($LASTEXITCODE -ne 0) { throw '前端锁定安装失败。' }
    } finally { Pop-Location }
} finally {
    $env:UV_CACHE_DIR = $previousUvCache
    $env:PIP_CACHE_DIR = $previousPipCache
    $env:UV_LINK_MODE = $previousLinkMode
}
