---
name: handle-request
description: keder가 Discord로 전달한 업무 요청(코드·문서 수정 또는 생성)을 처리할 때 사용. 예) "부키부키 앱에 독서카드 디자인 수정해줘", "사이드프로젝트 project007에 ○○ 작업해줘"
---

# 업무 요청 처리

순서대로 진행한다. 각 단계를 건너뛰지 않는다.

## 1. 대상 확정
- 요청의 폴더/프로젝트 이름을 `workspaces.json`의 `alias`와 대조해 경로를 정한다.
  - 부키부키 "앱" 작업 → `E:/BookiiBookii/Bookii`, 랜딩페이지 → `LandingPage-v1`, 관리자 → `admin`.
  - "사이드프로젝트 X" → `E:/사이드프로젝트/X`.
- 별칭이 없거나 두 곳 이상에 걸리면 **작업 전에** Discord로 되묻고 답을 기다린다.
- 허용 폴더 밖이면 거절하고 이유를 답한다.

## 2. 작업 기록 시작
`logs/tasks/YYYY-MM-DD-<짧은제목>.md` 생성 (짧은제목: 영문 소문자·숫자·하이픈 3~5단어).
```
# <요청 한 줄 요약>
## 요청
<keder가 보낸 원문>
## 대상
<경로>
## 브랜치
<브랜치명, worktree 경로>
## 결과
(작업 후 작성)
```

## 3. 작업 공간 만들기
- git 저장소인지 확인: `git -C <경로> rev-parse --is-inside-work-tree`.
- **git이 아니면** 수정하지 말고 Discord로 "git 저장소가 아니라 되돌릴 수 없습니다. 그래도 진행할까요?"라고 묻는다. 허락하면 원본에서 작업하되 바꾼 파일 목록을 꼼꼼히 기록한다.
- 브랜치를 바꾸지 말 것: keder의 작업 사본에서 `git switch`/`checkout`을 하지 않는다.
- 기본 브랜치: `git -C <경로> symbolic-ref --short refs/remotes/origin/HEAD` (앞의 `origin/` 제거). 실패하면 `main` → `master` → `develop` 중 존재하는 것. keder가 브랜치를 명시하면 그것.
- worktree 생성 (keder의 작업 사본·미커밋 변경은 건드리지 않는다):
  `git -C <경로> worktree add "E:/사이드프로젝트/.keder2-worktrees/<저장소명>-<YYYYMMDD>-<짧은제목>" -b keder2/<YYYYMMDD>-<짧은제목> <기본브랜치>`
  (worktree 위치는 항상 `workspaces.json`의 `worktree_root` = `E:/사이드프로젝트/.keder2-worktrees`. 이 폴더만 쓰기 허용되어 있다.)
- 이후 모든 수정은 **worktree 안에서만** 한다.

## 4. 작업
- 요청을 수행한다. 기존 코드 스타일·구조를 따른다.
- 디자인 수정이면 관련 화면/컴포넌트를 먼저 찾아 현재 상태를 파악한 뒤 바꾼다.
- 요구가 불분명한 세부는 합리적으로 정하고 보고에 "제가 정한 것"으로 적는다.

## 5. 확인
- 프로젝트에 맞는 확인을 가능한 범위에서 실행 (예: `npm run lint`, `npm run build`, `flutter analyze`, `./gradlew assemble`). 의존성이 없어 못 돌리면 못 돌렸다고 보고한다.
- 승인이 필요한 명령이면 Discord로 승인 요청이 간다. 거부되면 그 확인은 건너뛰고 보고에 적는다.

## 6. 커밋
- worktree에서 `git add` → `git commit -m "<한국어 요약>"`.
- push·병합 금지.

## 7. 보고 (Discord reply)
```
✅ <요청 요약> 완료
- 한 일: <3~5줄>
- 바뀐 파일: <목록>
- 브랜치: keder2/... (worktree: <경로>)
- 확인: <실행한 확인과 결과 / 직접 확인 방법>
- 제가 정한 것·남은 의문: <있으면>
```
실패하거나 중단하면 무엇을 했고 어디서 멈췄는지 같은 형식으로 보고한다.

## 8. 기록 마감
작업 기록의 `## 결과`에 보고 내용을 붙인다.
