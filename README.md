# keder2 — 개인 업무 비서

- 대화형 비서 실행: `powershell -ExecutionPolicy Bypass -File runtime\channels\start-keder2.ps1` (Discord DM으로 요청)
- 블로그 정기 작업: 작업 스케줄러 `keder2-blog-digest` (매일 22:00), 수동 실행 `runtime\scheduled\run-blog-digest.ps1`
- 허용 폴더: `workspaces.json` / 규칙: `CLAUDE.md` / 권한: `.claude/settings.json`
- 테스트: `python -m pytest`
- 설계·계획 문서는 로컬에만 보관 (저장소 제외)
