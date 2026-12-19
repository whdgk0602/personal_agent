# keder2 블로그 글감 정기 작업
# 사용: powershell -NoProfile -ExecutionPolicy Bypass -File runtime\scheduled\run-blog-digest.ps1 [-ClaudeExe claude]
param([string]$ClaudeExe = 'claude')
$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONIOENCODING = 'utf-8'

$Here    = $PSScriptRoot
$Home008 = Split-Path -Parent (Split-Path -Parent $Here)
$BC      = 'E:\사이드프로젝트\blog_contents'
$State   = Join-Path $BC '.state\last-scan.json'
$Changes = Join-Path $BC '.state\changes.json'
$Report  = Join-Path $BC '.state\last-run.json'
$LogDir  = Join-Path $Here 'logs'
$Log     = Join-Path $LogDir ((Get-Date -Format 'yyyy-MM-dd') + '.log')

foreach ($d in @($LogDir, "$BC\notes", "$BC\drafts", "$BC\weekly", "$BC\.state")) {
    New-Item -ItemType Directory -Force -Path $d | Out-Null
}
function Write-Log([string]$msg) {
    ('[{0}] {1}' -f (Get-Date -Format 'HH:mm:ss'), $msg) | Out-File -FilePath $Log -Append -Encoding utf8
}
function Invoke-Logged([string]$exe, [string[]]$argList) {
    & $exe @argList 2>&1 | ForEach-Object { "$_" } | Out-File -FilePath $Log -Append -Encoding utf8
    return $LASTEXITCODE
}

Set-Location $Home008
Write-Log '=== 시작 ==='
$isSunday = (Get-Date).DayOfWeek -eq [DayOfWeek]::Sunday

# 1. 변경 수집 (상태는 아직 갱신하지 않음)
$code = Invoke-Logged 'python' @("$Here\collect_changes.py", 'scan', '--workspaces', "$Home008\workspaces.json", '--state', $State, '--out', $Changes)
if ($code -eq 3 -and -not $isSunday) { Write-Log '변경 없음, 종료'; exit 0 }
if ($code -ne 0 -and $code -ne 3) { Write-Log "변경 수집 실패 (코드 $code)"; exit 1 }

# 2. 글감·초안 작성 (claude, 무인 모드)
if (Test-Path $Report) { Remove-Item $Report }
$today = Get-Date -Format 'yyyy-MM-dd'
$prompt = "blog-digest 스킬을 실행해. changes.json: $Changes / 오늘: $today / 일요일: $isSunday"
$tools = @('Read', 'Grep', 'Glob',
           'Bash(git -C * log*)', 'Bash(git -C * show*)', 'Bash(git -C * diff*)',
           'Edit(//e/사이드프로젝트/blog_contents/**)')
try {
    $code = Invoke-Logged $ClaudeExe (@('-p', $prompt, '--permission-mode', 'dontAsk', '--allowedTools') + $tools)
} catch {
    Write-Log "claude 실행 불가: $_"; exit 1
}
if ($code -ne 0 -or -not (Test-Path $Report)) { Write-Log "글쓰기 실패 (코드 $code, 보고 파일 존재: $(Test-Path $Report))"; exit 1 }

# 3. Discord 전송
$code = Invoke-Logged 'python' @("$Here\notify_discord.py", '--report', $Report, '--env', "$Here\.env")
if ($code -ne 0) { Write-Log "전송 실패 (코드 $code), 상태 유지"; exit 1 }

# 4. 모두 성공했을 때만 확인 지점 갱신
$code = Invoke-Logged 'python' @("$Here\collect_changes.py", 'commit-state', '--changes', $Changes, '--state', $State)
Write-Log "=== 완료 (상태 갱신 코드 $code) ==="
exit $code
