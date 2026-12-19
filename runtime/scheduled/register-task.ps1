# keder2 블로그 정기 작업을 Windows 작업 스케줄러에 등록 (매일 22:00, 놓치면 켜질 때 실행)
# 사용: powershell -NoProfile -ExecutionPolicy Bypass -File runtime\scheduled\register-task.ps1
$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot 'run-blog-digest.ps1'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$script`""
$trigger = New-ScheduledTaskTrigger -Daily -At '22:00'
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1)
Register-ScheduledTask -TaskName 'keder2-blog-digest' -Action $action -Trigger $trigger -Settings $settings -Description 'keder2 포트폴리오 블로그 글감·초안' -Force | Out-Null
Get-ScheduledTask -TaskName 'keder2-blog-digest' | Select-Object TaskName, State
