#requires -Version 7.0
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$repo = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$gitCommon = @('-c', "safe.directory=$($repo.Replace('\', '/'))", '-C', $repo)

function Invoke-ProjectGit {
    param([Parameter(Mandatory)][string[]]$Arguments)
    $output = & git @gitCommon @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Git command failed (exit $LASTEXITCODE): $($Arguments -join ' ')"
    }
    return $output
}

$root = Invoke-ProjectGit -Arguments @('rev-parse', '--show-toplevel')
if ([System.IO.Path]::GetFullPath($root.Trim()) -ne $repo) {
    throw 'The Git root does not match this project.'
}
if (-not (Get-Item -LiteralPath (Join-Path $repo '.git') -Force).PSIsContainer) {
    throw 'This baseline requires an independent repository with a .git directory.'
}
$branch = Invoke-ProjectGit -Arguments @('branch', '--show-current')

$requiredFiles = @(
    '.editorconfig', '.gitattributes', '.gitignore', 'AGENTS.md', 'README.md',
    'docs/功能迁移矩阵.md', 'docs/development/开发总日志.md',
    'docs/development/日志模板.md', 'docs/development/logs/STEP_00.md',
    'scripts/Test-Step00.ps1'
)
$utf8 = [System.Text.UTF8Encoding]::new($false, $true)
foreach ($relativePath in $requiredFiles) {
    $path = Join-Path $repo $relativePath
    $text = $utf8.GetString([System.IO.File]::ReadAllBytes($path))
    if ($text.Contains([char]0xFFFD)) {
        throw "Unexpected replacement character: $relativePath"
    }
    if ($text.Contains([char]13) -or -not $text.EndsWith("`n")) {
        throw "Expected LF line endings and a final newline: $relativePath"
    }
}

$ignored = @(
    '.env', '.env.local', 'backend/.env', 'backend/.env.production',
    'frontend/.env', 'frontend/.env.local', 'backend/.venv/pyvenv.cfg',
    'frontend/node_modules/vue/index.js', 'frontend/dist/index.html',
    'backend/app/__pycache__/main.cpython-312.pyc',
    'backend/.pytest_cache/v/cache/nodeids', 'runtime/data/joyfit.db',
    'runtime/uploads/avatar/test.png', 'runtime/backups/backup.zip',
    'runtime/logs/server.log', 'backend/test.db', 'backend/test.db-wal',
    'backend/test.db-shm', 'backend/test.db-journal', 'backend/test.sqlite',
    'backend/test.sqlite-wal', 'backend/test.sqlite-shm', 'backend/test.sqlite3',
    'backend/test.sqlite3-wal', 'backend/test.sqlite3-shm', 'uploads/avatar/a.png',
    'avatar/a.jpg', 'backups/demo.zip', 'backend/uploads/avatar/a.png',
    'frontend/public/uploads/a.png', 'tests/.credentials/accounts.json',
    'backend/tests/.credentials/accounts.json', 'tests/e2e/.auth/member.json',
    'local.credentials.local.json', 'local.secrets.local.json',
    'reports/private/import.json', 'backend/reports/private/import.json',
    'docs/migration/private/import.csv', 'playwright-report/index.html',
    'test-results/run/video.webm', 'frontend/coverage/lcov.info',
    'backend/.ruff_cache/cache'
)
$kept = @(
    'backend/.env.example', 'frontend/.env.example', '.env.example',
    'backend/uv.lock', 'backend/requirements.lock', 'frontend/package-lock.json',
    'backend/alembic/versions/0001_initial.py', 'backend/tests/fixtures/seed.sql',
    'backend/tests/fixtures/action.csv', 'backend/tests/fixtures/records.jsonl',
    'backend/tests/fixtures/image.png', 'frontend/tests/fixtures/users.json',
    'docs/测试与验收报告.md', 'docs/reports/sanitized-import.md',
    'backend/pyproject.toml', 'frontend/package.json', 'tests/e2e/login.spec.ts',
    'scripts/start.ps1'
)

# Pass paths as arguments. PowerShell's CRLF stdin can be literal path data to Git.
# The probes are strings only: this script never creates secrets or runtime files.
$matched = @(Invoke-ProjectGit -Arguments (@('check-ignore', '--no-index', '--') + $ignored + $kept))
$missing = @($ignored | Where-Object { $matched -notcontains $_ })
$unexpected = @($kept | Where-Object { $matched -contains $_ })
if ($missing.Count -gt 0 -or $unexpected.Count -gt 0) {
    throw "Ignore boundary failed. Not ignored: $($missing -join ', '); unexpectedly ignored: $($unexpected -join ', ')"
}

Invoke-ProjectGit -Arguments @('diff', '--check') | Out-Null
Invoke-ProjectGit -Arguments @('diff', '--cached', '--check') | Out-Null
[pscustomobject]@{
    Result = 'PASS'
    Root = $root.Trim()
    Branch = $branch.Trim()
    Utf8AndLfFiles = $requiredFiles.Count
    IgnoredProbes = $ignored.Count
    KeptProbes = $kept.Count
    TotalProbes = $ignored.Count + $kept.Count
} | ConvertTo-Json
