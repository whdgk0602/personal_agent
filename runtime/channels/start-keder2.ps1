# keder2 대화형 세션 실행 (Claude Code Channels + Discord)
# 사용: powershell -ExecutionPolicy Bypass -File runtime\channels\start-keder2.ps1
$ErrorActionPreference = 'Stop'
$home008 = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $home008
# Bun 경로 보장 (플러그인 서버가 bun으로 실행됨)
$bunBin = Join-Path $env:USERPROFILE '.bun\bin'
if ((Test-Path $bunBin) -and ($env:PATH -notlike "*$bunBin*")) { $env:PATH = "$bunBin;$env:PATH" }
claude --channels plugin:discord@claude-plugins-official --permission-mode acceptEdits
