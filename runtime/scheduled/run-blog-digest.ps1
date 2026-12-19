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
$Pending = Join-Path $BC '.state\pending'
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
function Send-Reports {
    $c = Invoke-Logged 'python' @("$Here\notify_discord.py", '--report', $Report, '--pending-dir', $Pending, '--env', "$Here\.env")
    if ($c -ne 0) { Write-Log "전송 실패 (코드 $c) - 보고는 대기열에 보관, 다음 실행 때 재전송" }
    return $c
}
if ($code -eq 3 -and -not $isSunday) {
    Write-Log '변경 없음'
    [void](Send-Reports)   # 이전에 못 보낸 보고가 있으면 보냄
    exit 0
}
if ($code -ne 0 -and $code -ne 3) { Write-Log "변경 수집 실패 (코드 $code)"; exit 1 }

# 2. 글감·초안 작성 (claude, 무인 모드)
if (Test-Path $Report) {   # 이전 실행이 보고만 남기고 중단된 경우: 지우지 않고 대기열로
    New-Item -ItemType Directory -Force -Path $Pending | Out-Null
    Move-Item $Report (Join-Path $Pending ((Get-Date -Format 'yyyyMMdd-HHmmss') + '-orphan.json'))
}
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

# 3. 글쓰기가 끝났으면 확인 지점 갱신 (보고는 파일로 남아 있으므로 전송 실패와 무관)
$code = Invoke-Logged 'python' @("$Here\collect_changes.py", 'commit-state', '--changes', $Changes, '--state', $State)
if ($code -ne 0) { Write-Log "상태 갱신 실패 (코드 $code)"; exit 1 }

# 4. Discord 전송 (실패하면 대기열에 남아 다음 실행 때 재전송)
$code = Send-Reports
Write-Log "=== 완료 (전송 코드 $code) ==="
exit $code
