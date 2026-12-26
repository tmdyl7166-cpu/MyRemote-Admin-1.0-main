# Windows PowerShell 启动脚本
param([string]$Config = "worker.yaml")
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$python = if ($env:PYTHON) { $env:PYTHON } else { "python" }
& $python -m worker_agent.main --config $Config
