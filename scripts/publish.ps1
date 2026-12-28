param(
    [Parameter(Mandatory)][string]$RunRoot,
    [Parameter(Mandatory)][string]$Allocation
)
$ErrorActionPreference = 'Stop'
$siteRoot = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $siteRoot
try {
    if ((git branch --show-current) -ne 'main' -or (git status --porcelain)) {
        throw '发布需要干净的站点 main 工作树。'
    }
    git pull --ff-only origin main
    if ($LASTEXITCODE -ne 0) { throw '同步站点 main 失败。' }
    python -B scripts/sync.py --run-root $RunRoot --allocation $Allocation
    if ($LASTEXITCODE -ne 0) { throw '采集失败，保留已发布的快照。' }
    git diff --quiet -- data/status.json
    if ($LASTEXITCODE -eq 0) { return }
    git add -- data/status.json
    if ($LASTEXITCODE -ne 0) { throw '暂存快照失败。' }
    git commit -m 'Refresh FD-RUA progress snapshot' -- data/status.json
    if ($LASTEXITCODE -ne 0) { throw '提交快照失败。' }
    git -c http.version=HTTP/1.1 push origin main
    if ($LASTEXITCODE -ne 0) { throw '发布失败，本次快照提交已保留。' }
} finally {
    Pop-Location
}
