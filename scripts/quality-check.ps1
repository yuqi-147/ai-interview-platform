[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
$ruff = Join-Path $projectRoot ".venv\Scripts\ruff.exe"
$pytest = Join-Path $projectRoot ".venv\Scripts\pytest.exe"

if (-not (Test-Path -LiteralPath $python)) {
    throw "未找到本地虚拟环境：$python"
}

Push-Location (Join-Path $projectRoot "backend")
try {
    & $ruff check --no-cache app tests
    if ($LASTEXITCODE -ne 0) { throw "Ruff 检查失败" }
    & $pytest -p no:cacheprovider --cov=app --cov=evals --cov-report=term-missing
    if ($LASTEXITCODE -ne 0) { throw "后端测试失败" }
    & $python -m evals.runner --mode mock --strict
    if ($LASTEXITCODE -ne 0) { throw "AI Mock 质量评测失败" }
}
finally {
    Pop-Location
}

Push-Location (Join-Path $projectRoot "frontend")
try {
    & npm run lint
    if ($LASTEXITCODE -ne 0) { throw "前端 lint 失败" }
    & npm run check
    if ($LASTEXITCODE -ne 0) { throw "TypeScript 检查失败" }
    & npm run build
    if ($LASTEXITCODE -ne 0) { throw "前端构建失败" }
}
finally {
    Pop-Location
}

Write-Host "本地质量检查全部通过。" -ForegroundColor Green
