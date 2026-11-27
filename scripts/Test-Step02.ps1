#Requires -Version 7.4
[CmdletBinding()]
param(
    [ValidateRange(1, 65535)][int]$BackendPort = 18000,
    [ValidateRange(1, 65535)][int]$FrontendPort = 15173,
    [switch]$KeepRunning
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $projectRoot 'backend'
$python = Join-Path $backend '.venv/Scripts/python.exe'
$backendEntry = Join-Path $backend 'run.py'
$vite = Join-Path $projectRoot 'frontend/node_modules/vite/bin/vite.js'
$config = Join-Path $projectRoot 'frontend/vite.config.ts'
$node = (Get-Command node -ErrorAction Stop).Source
if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $vite)) {
    throw '请先执行 scripts/Install-Dev.ps1。'
}
if ($BackendPort -eq $FrontendPort) { throw '前后端端口不能相同。' }
foreach ($port in @($BackendPort, $FrontendPort)) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        throw "端口 $port 已被占用，请指定其他验收端口；不会结束占用进程。"
    }
}

$runId = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffffffZ')
$relativeRun = "runtime/step02-smoke/$runId"
$runRoot = Join-Path $projectRoot $relativeRun
$foreignCwd = Join-Path $runRoot '异地 工作目录'
New-Item -ItemType Directory -Path $foreignCwd -Force | Out-Null
$secret = [Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(48))
$ownedProcesses = [Collections.Generic.List[object]]::new()
$successful = $false

function Wait-Http([string]$Url, [Diagnostics.Process]$Process) {
    for ($attempt = 0; $attempt -lt 80; $attempt++) {
        $Process.Refresh()
        if ($Process.HasExited) { throw '本次验收服务提前退出，请检查本次runtime日志。' }
        try {
            $response = Invoke-WebRequest -Uri $Url -SkipHttpErrorCheck -TimeoutSec 2
            if ($response.StatusCode -eq 200) { return }
        } catch [System.Net.Http.HttpRequestException] {}
        catch [System.OperationCanceledException] {}
        Start-Sleep -Milliseconds 250
    }
    throw '等待本次验收服务超时。'
}

function Assert-Health([string]$Base, [string]$Kind, [int]$Code, [string]$Status) {
    $response = Invoke-WebRequest -Uri "$Base/api/health/$Kind" -SkipHttpErrorCheck -TimeoutSec 5
    $body = $response.Content | ConvertFrom-Json
    if ($response.StatusCode -ne $Code -or $body.code -ne $Code -or $body.data.status -ne $Status) {
        throw "真实健康接口验收失败：$Kind。"
    }
    if ($response.Content -notmatch '"timestamp"\s*:\s*"[0-9TZ:.+-]+Z"' -or $response.Content.Contains($projectRoot) -or $response.Content.Contains($secret)) {
        throw '健康响应时间格式或脱敏检查失败。'
    }
}

function Stop-OwnedProcess($Record) {
    $processInfo = Get-CimInstance Win32_Process -Filter "ProcessId=$($Record.pid)"
    if ($null -eq $processInfo) { return }
    if ($processInfo.CreationDate.ToUniversalTime().ToString('o') -ne $Record.createdAt -or
        $processInfo.ExecutablePath -ne $Record.executable -or
        -not $processInfo.CommandLine.Contains($Record.identity, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'PID身份不匹配，拒绝停止进程。'
    }
    try { Stop-Process -Id $Record.pid -ErrorAction Stop }
    catch {
        if (Get-CimInstance Win32_Process -Filter "ProcessId=$($Record.pid)") { throw }
    }
}

function Register-OwnedProcess([int]$ProcessId, [string]$Identity) {
    if ($ownedProcesses | Where-Object { $_.pid -eq $ProcessId }) { return }
    $info = $null
    # Windows 进程刚创建时 CIM 可能尚未填充可执行路径，不能登记不完整的清理凭据。
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        $info = Get-CimInstance Win32_Process -Filter "ProcessId=$ProcessId"
        if ($null -eq $info -or ($info.ExecutablePath -and $info.CommandLine)) { break }
        Start-Sleep -Milliseconds 100
    }
    if ($null -eq $info -or -not $info.ExecutablePath -or -not $info.CommandLine -or
        -not $info.CommandLine.Contains($Identity, [StringComparison]::OrdinalIgnoreCase)) {
        throw '无法确认本次启动的进程身份。'
    }
    $ownedProcesses.Add(@{pid = $ProcessId; identity = $Identity; executable = $info.ExecutablePath; createdAt = $info.CreationDate.ToUniversalTime().ToString('o')})
    $ownedProcesses.ToArray() | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath (Join-Path $runRoot 'processes.json') -Encoding utf8NoBOM
}

function Assert-ListenerOwned([int]$Port, [int]$LauncherId, [string]$Identity) {
    $listeners = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop | Select-Object -ExpandProperty OwningProcess -Unique)
    foreach ($listenerId in $listeners) {
        $ancestor = [int]$listenerId
        $matched = $false
        for ($depth = 0; $depth -lt 16; $depth++) {
            if ($ancestor -eq $LauncherId) { $matched = $true; break }
            $info = Get-CimInstance Win32_Process -Filter "ProcessId=$ancestor"
            if ($null -eq $info -or $info.ParentProcessId -eq $ancestor) { break }
            $ancestor = [int]$info.ParentProcessId
        }
        if (-not $matched) { throw '监听进程不属于本次启动链，拒绝采用其他服务的验收结果。' }
        Register-OwnedProcess $listenerId $Identity
    }
}

try {
    $back = Start-Process -FilePath $python -ArgumentList @('-X', 'utf8', ('"' + $backendEntry + '"')) `
        -WorkingDirectory $foreignCwd -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $runRoot 'backend.stdout.log') `
        -RedirectStandardError (Join-Path $runRoot 'backend.stderr.log') `
        -Environment @{
            PYTHONPATH = $backend
            PYTHONUTF8 = '1'
            JOYFIT_JWT_SECRET = $secret
            JOYFIT_HOST = '127.0.0.1'
            JOYFIT_PORT = [string]$BackendPort
            JOYFIT_RUNTIME_DIR = "$relativeRun/state"
            JOYFIT_CORS_ORIGINS = '[]'
            JOYFIT_LOG_LEVEL = 'INFO'
        }
    Register-OwnedProcess $back.Id $backendEntry
    Wait-Http "http://127.0.0.1:$BackendPort/api/health/live" $back
    Assert-ListenerOwned $BackendPort $back.Id $backendEntry
    $front = Start-Process -FilePath $node `
        -ArgumentList @(('"' + $vite + '"'), '--config', ('"' + $config + '"'), '--host', '127.0.0.1', '--port', [string]$FrontendPort, '--strictPort') `
        -WorkingDirectory $foreignCwd -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $runRoot 'frontend.stdout.log') `
        -RedirectStandardError (Join-Path $runRoot 'frontend.stderr.log') `
        -Environment @{JOYFIT_BACKEND_PROXY_TARGET = "http://127.0.0.1:$BackendPort"}
    Register-OwnedProcess $front.Id $vite
    Wait-Http "http://127.0.0.1:$FrontendPort/" $front
    Assert-ListenerOwned $FrontendPort $front.Id $vite
    foreach ($base in @("http://127.0.0.1:$BackendPort", "http://127.0.0.1:$FrontendPort")) {
        Assert-Health $base 'live' 200 'ok'
        Assert-Health $base 'ready' 503 'notReady'
    }
    foreach ($alias in @('/avatar/step02-missing.png', '/uploads/avatar/step02-missing.png', '/api/step02-missing')) {
        $response = Invoke-WebRequest -Uri "http://127.0.0.1:$FrontendPort$alias" -SkipHttpErrorCheck -TimeoutSec 5
        if ($response.StatusCode -ne 404 -or ($response.Content | ConvertFrom-Json).code -ne 404) {
            throw '代理404检查失败，可能被SPA回退吞掉。'
        }
    }
    $expectedState = Join-Path $runRoot 'state'
    foreach ($directory in @('data', 'uploads/avatar', 'logs', 'backups')) {
        if (-not (Test-Path -LiteralPath (Join-Path $expectedState $directory) -PathType Container)) {
            throw '异地cwd启动未创建预期的项目内运行目录。'
        }
    }
    if ((Test-Path -LiteralPath (Join-Path $foreignCwd 'runtime')) -or
        (Test-Path -LiteralPath (Join-Path $expectedState 'data/joyfit.db'))) {
        throw '路径漂移或错误创建数据库。'
    }
    $record = @{
        checkedAt = [DateTime]::UtcNow.ToString('o')
        backendPort = $BackendPort
        frontendPort = $FrontendPort
        live = 200
        ready = 503
        proxyPrefixes = @('/api', '/avatar', '/uploads/avatar')
        foreignCwd = $true
        databaseCreated = $false
        processes = $ownedProcesses.ToArray()
    }
    $record | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $runRoot 'smoke.json') -Encoding utf8NoBOM
    $successful = $true
    Write-Output "PASS：真实Uvicorn+Vite健康和三代理前缀、异地cwd、无数据库副作用。报告：$relativeRun/smoke.json"
    if ($KeepRunning) { Write-Output '服务保留供本次浏览器验收；结束后须按报告PID与identity逐一验证并停止。' }
} finally {
    try {
        $cleanupFailures = [Collections.Generic.List[string]]::new()
        if (-not ($successful -and $KeepRunning)) {
            $reverse = $ownedProcesses.ToArray()
            [array]::Reverse($reverse)
            foreach ($record in $reverse) {
                try { Stop-OwnedProcess $record }
                catch { $cleanupFailures.Add("PID $($record.pid)：$($_.Exception.Message)") }
            }
        }
        if ($cleanupFailures.Count -gt 0) { throw ($cleanupFailures -join '；') }
    } finally { $secret = $null }
}
