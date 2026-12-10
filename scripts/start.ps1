# Local dev launcher (does NOT auto-publish; NOT production).
# Requires .env at project root with BOT_TOKEN, SECRET_KEY.
# Requires a PUBLIC HTTPS MINIAPP_URL for real Telegram Mini App.
# BOT_MODE=polling will call delete_webhook(drop_pending_updates=true).
param(
    [ValidateSet("polling","webhook")][string]$BotMode = "polling",
    [switch]$SkipBot,
    [switch]$SkipWorker
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "backend"
$py = Join-Path $root ".venv\Scripts\python.exe"
$uvicorn = Join-Path $root ".venv\Scripts\uvicorn.exe"

if (-not (Test-Path $py)) { throw "venv not found; python -m venv .venv; pip install -e backend[dev]" }
if (-not (Test-Path (Join-Path $root ".env"))) { throw ".env not found; cp .env.example .env and set BOT_TOKEN/SECRET_KEY" }

Write-Host "== migrate + seed =="
Push-Location $backend
& ..\.venv\Scripts\alembic.exe upgrade head
& $py -m app.cli seed
Pop-Location

Write-Host "== starting API on :8000 =="
Start-Process -FilePath $uvicorn -ArgumentList 'app.main:app','--app-dir',$backend,'--host','0.0.0.0','--port','8000' -WindowStyle Hidden

if (-not $SkipBot) {
    Write-Host "== starting bot (mode=$BotMode) =="
    $env:BOT_MODE = $BotMode
    Start-Process -FilePath $py -ArgumentList '-m','app.bot.runner' -WorkingDirectory $backend -WindowStyle Hidden
}
if (-not $SkipWorker) {
    Write-Host "== starting notification worker =="
    Start-Process -FilePath $py -ArgumentList '-m','app.worker.main' -WorkingDirectory $backend -WindowStyle Hidden
}

Write-Host "== starting frontend on :5173 =="
Start-Process -FilePath "npm.cmd" -ArgumentList 'run','dev' -WorkingDirectory (Join-Path $root "frontend") -WindowStyle Hidden

Write-Host ""
Write-Host "API:      http://localhost:8000  (docs /docs, health /health)"
Write-Host "MiniApp:  http://localhost:5173  (local only; real Telegram needs PUBLIC HTTPS MINIAPP_URL)"
Write-Host "NOTE: bot runs against your real @englishhelpernewbot; polling deletes webhook + drops pending."
