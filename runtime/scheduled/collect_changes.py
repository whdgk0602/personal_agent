"""블로그 글감용 변경 수집기.

허용 폴더의 git 저장소에서 마지막 확인 지점 이후 기본 브랜치에 들어온 커밋을 모은다.
상태 파일은 scan에서 건드리지 않고, 글쓰기·전송이 끝난 뒤 commit-state로만 갱신한다.

  python collect_changes.py scan --workspaces W --state S --out O   (변경 없으면 종료 코드 3)
  python collect_changes.py commit-state --changes O --state S
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

FIRST_RUN_DAYS = 7
NO_CHANGES_EXIT = 3


@dataclass
class Commit:
    sha: str
    date: str
    subject: str
    body: str
    files: list[str]


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                          encoding="utf-8", errors="replace", check=check)


def _is_git_repo(path: Path) -> bool:
    return path.is_dir() and (path / ".git").exists()


def discover_repos(workspaces_file: Path) -> list[Path]:
    ws = json.loads(Path(workspaces_file).read_text(encoding="utf-8"))
    found: dict[str, Path] = {}
    for w in ws["workspaces"]:
        root = Path(w["path"])
        if w["kind"] == "repo":
            candidates = [root]
        elif w["kind"] == "container":
            candidates = sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")) if root.is_dir() else []
        else:
            continue
        for c in candidates:
            if _is_git_repo(c):
                found.setdefault(str(c.resolve()).lower(), c.resolve())
    return list(found.values())


def _branch_exists(repo: Path, name: str) -> bool:
    return _git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}", check=False).returncode == 0


def default_branch(repo: Path) -> str:
    r = _git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", check=False)
    if r.returncode == 0 and r.stdout.strip():
        name = r.stdout.strip().removeprefix("origin/")
        if _branch_exists(repo, name):
            return name
    for name in ("main", "master", "develop"):
        if _branch_exists(repo, name):
            return name
    return _git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()


def _valid_ancestor(repo: Path, sha: str, branch: str) -> bool:
    if _git(repo, "cat-file", "-e", f"{sha}^{{commit}}", check=False).returncode != 0:
        return False
    return _git(repo, "merge-base", "--is-ancestor", sha, branch, check=False).returncode == 0


def _commit_details(repo: Path, sha: str) -> Commit:
    out = _git(repo, "show", "-s", "--format=%H%x1f%cI%x1f%s%x1f%b", sha).stdout
    full, date, subject, body = (out.split("\x1f") + ["", "", "", ""])[:4]
    raw = _git(repo, "-c", "core.quotepath=off", "show", "--format=", "--name-only", "-z", sha).stdout
    files = [f for f in raw.split("\0") if f.strip()]
    return Commit(sha=full.strip(), date=date.strip(), subject=subject.strip(), body=body.strip(), files=files)


def new_commits(repo: Path, branch: str, since_sha: str | None, now: datetime) -> list[Commit]:
    if since_sha and _valid_ancestor(repo, since_sha, branch):
        args = ["rev-list", "--reverse", f"{since_sha}..{branch}"]
    else:
        since = (now - timedelta(days=FIRST_RUN_DAYS)).isoformat()
        args = ["rev-list", "--reverse", f"--since={since}", branch]
    shas = _git(repo, *args).stdout.split()
    return [_commit_details(repo, s) for s in shas]


def normalize_remote(url: str) -> str:
    """git 원격 주소를 브라우저용 https 주소로 바꾼다 (커밋 링크용)."""
    url = url.strip()
    m = re.match(r"^git@([^:]+):(.+)$", url)
    if m:
        url = f"https://{m.group(1)}/{m.group(2)}"
    return url.removesuffix(".git")


def _load_state(state_file: Path) -> dict[str, str]:
    p = Path(state_file)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def scan(workspaces_file: Path, state_file: Path, now: datetime) -> dict:
    state = _load_state(state_file)
    repos, warnings = [], []
    for repo in discover_repos(workspaces_file):
        try:
            entry = _scan_repo(repo, state.get(str(repo)), now)
        except subprocess.CalledProcessError as e:
            warnings.append(f"{repo}: 건너뜀 ({(e.stderr or '').strip()[:200]})")
            continue
        if entry:
            repos.append(entry)
    return {"scanned_at": now.isoformat(), "repos": repos, "warnings": warnings}


def _scan_repo(repo: Path, since_sha: str | None, now: datetime) -> dict | None:
    _git(repo, "rev-parse", "--verify", "HEAD")  # 커밋 없는 저장소는 여기서 예외 → 건너뜀
    branch = default_branch(repo)
    commits = new_commits(repo, branch, since_sha, now)
    if not commits:
        return None
    remote = _git(repo, "remote", "get-url", "origin", check=False)
    return {
        "path": str(repo),
        "branch": branch,
        "remote_url": normalize_remote(remote.stdout) if remote.returncode == 0 else "",
        "head": _git(repo, "rev-parse", branch).stdout.strip(),
        "commits": [asdict(c) for c in commits],
    }


def commit_state(changes: dict, state_file: Path) -> None:
    p = Path(state_file)
    state = _load_state(p)
    for r in changes["repos"]:
        state[r["path"]] = r["head"]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan")
    s.add_argument("--workspaces", required=True)
    s.add_argument("--state", required=True)
    s.add_argument("--out", required=True)
    c = sub.add_parser("commit-state")
    c.add_argument("--changes", required=True)
    c.add_argument("--state", required=True)
    a = ap.parse_args(argv)

    if a.cmd == "scan":
        changes = scan(Path(a.workspaces), Path(a.state), datetime.now(timezone.utc))
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(changes, ensure_ascii=False, indent=2), encoding="utf-8")
        n = sum(len(r["commits"]) for r in changes["repos"])
        for w in changes["warnings"]:
            print(f"경고: {w}")
        print(f"저장소 {len(changes['repos'])}개, 커밋 {n}개")
        return 0 if changes["repos"] else NO_CHANGES_EXIT
    changes = json.loads(Path(a.changes).read_text(encoding="utf-8"))
    commit_state(changes, Path(a.state))
    print("상태 갱신 완료")
    return 0


if __name__ == "__main__":
    sys.exit(main())
