[CmdletBinding()]
param(
    [switch]$Build
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$backendEnv = Join-Path $projectRoot "backend\.env"
$deployEnv = Join-Path $projectRoot "deploy\.env.production"

if (-not (Test-Path -LiteralPath $backendEnv)) {
    throw "缺少 backend/.env，请先从 .env.example 复制并填写本地配置。"
}
if (-not (Test-Path -LiteralPath $deployEnv)) {
    throw "缺少 deploy/.env.production；仅验证本地开发编排时也请从示例复制。"
}

Push-Location (Join-Path $projectRoot "deploy")
try {
    & docker compose -f docker-compose.dev.yml config --quiet
    if ($LASTEXITCODE -ne 0) { throw "开发 Compose 配置无效" }
    & docker compose --env-file .env.production -f docker-compose.prod.yml config --quiet
    if ($LASTEXITCODE -ne 0) { throw "生产 Compose 配置无效" }
    if ($Build) {
        & docker compose -f docker-compose.dev.yml build api worker beat
        if ($LASTEXITCODE -ne 0) { throw "Docker 镜像构建失败" }
    }
}
finally {
    Pop-Location
}

Write-Host "Docker 配置检查通过。" -ForegroundColor Green
