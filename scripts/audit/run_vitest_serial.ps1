# 串行运行前端单测并把输出写到固定日志（避免工具调用超时中断）
$ErrorActionPreference = "Continue"
$root = "D:\D\MyRemote-Admin-1.0-main"
$log = Join-Path $root "docs\status\doc001_vitest.log"
Set-Location (Join-Path $root "frontend")
$env:CI = "1"
& npx vitest run --no-file-parallelism *> $log
"EXIT=$LASTEXITCODE" | Tee-Object -FilePath $log -Append
