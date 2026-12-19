import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import collect_changes as cc

SCRIPT = Path(cc.__file__)
NOW = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)


def git(repo: Path, *args: str, date: datetime | None = None) -> str:
    env = dict(os.environ)
    env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    if date:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = date.isoformat()
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                          encoding="utf-8", env=env).stdout.strip()


def make_repo(path: Path, commits: list[tuple[str, datetime]], branch: str = "main") -> list[str]:
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", branch)
    shas = []
    for i, (msg, when) in enumerate(commits):
        (path / f"f{i}.txt").write_text(msg, encoding="utf-8")
        git(path, "add", ".")
        git(path, "commit", "-q", "-m", msg, date=when)
        shas.append(git(path, "rev-parse", "HEAD"))
    return shas


def write_ws(tmp: Path, workspaces: list[dict]) -> Path:
    f = tmp / "workspaces.json"
    f.write_text(json.dumps({"workspaces": workspaces, "blocked": [], "blog_contents": str(tmp / "bc")},
                            ensure_ascii=False), encoding="utf-8")
    return f


def test_discover_repos_expands_container_and_skips_non_git(tmp_path):
    make_repo(tmp_path / "side" / "a", [("x", NOW)])
    (tmp_path / "side" / "notgit").mkdir()
    make_repo(tmp_path / "solo", [("x", NOW)])
    (tmp_path / "plain").mkdir()
    ws = write_ws(tmp_path, [
        {"alias": ["s"], "path": str(tmp_path / "side"), "kind": "container"},
        {"alias": ["o"], "path": str(tmp_path / "solo"), "kind": "repo"},
        {"alias": ["p"], "path": str(tmp_path / "plain"), "kind": "repo"},
        {"alias": ["f"], "path": str(tmp_path / "solo"), "kind": "files"},
    ])
    names = sorted(p.name for p in cc.discover_repos(ws))
    assert names == ["a", "solo"]


def test_discover_repos_dedupes(tmp_path):
    make_repo(tmp_path / "side" / "a", [("x", NOW)])
    ws = write_ws(tmp_path, [
        {"alias": ["s"], "path": str(tmp_path / "side"), "kind": "container"},
        {"alias": ["a"], "path": str(tmp_path / "side" / "a"), "kind": "repo"},
    ])
    assert len(cc.discover_repos(ws)) == 1


def test_default_branch_prefers_main_over_master(tmp_path):
    repo = tmp_path / "r"
    make_repo(repo, [("x", NOW)], branch="master")
    git(repo, "branch", "main")
    git(repo, "switch", "-q", "-c", "feature")
    assert cc.default_branch(repo) == "main"


def test_first_run_limits_to_7_days(tmp_path):
    repo = tmp_path / "r"
    make_repo(repo, [("old", NOW - timedelta(days=10)), ("new", NOW - timedelta(days=3))])
    commits = cc.new_commits(repo, "main", None, NOW)
    assert [c.subject for c in commits] == ["new"]


def test_since_sha_returns_only_newer(tmp_path):
    repo = tmp_path / "r"
    a, b, c = make_repo(repo, [("A", NOW - timedelta(days=3)), ("B", NOW - timedelta(days=2)),
                               ("C", NOW - timedelta(days=1))])
    commits = cc.new_commits(repo, "main", a, NOW)
    assert [x.subject for x in commits] == ["B", "C"]
    assert commits[0].sha == b and commits[1].files == ["f2.txt"]


def test_unknown_since_sha_falls_back_to_7_days(tmp_path):
    repo = tmp_path / "r"
    make_repo(repo, [("old", NOW - timedelta(days=10)), ("new", NOW - timedelta(days=1))])
    commits = cc.new_commits(repo, "main", "0" * 40, NOW)
    assert [c.subject for c in commits] == ["new"]


def test_commits_on_other_branches_excluded(tmp_path):
    repo = tmp_path / "r"
    (base,) = make_repo(repo, [("base", NOW - timedelta(days=2))])
    git(repo, "switch", "-q", "-c", "keder2/x")
    (repo / "k.txt").write_text("k", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "keder2 work", date=NOW - timedelta(days=1))
    git(repo, "switch", "-q", "main")
    assert cc.new_commits(repo, "main", base, NOW) == []
    git(repo, "merge", "-q", "--ff-only", "keder2/x")
    assert [c.subject for c in cc.new_commits(repo, "main", base, NOW)] == ["keder2 work"]


def test_state_not_advanced_by_scan(tmp_path):
    repo = tmp_path / "r"
    (sha,) = make_repo(repo, [("A", NOW - timedelta(days=1))])
    ws = write_ws(tmp_path, [{"alias": ["r"], "path": str(repo), "kind": "repo"}])
    state = tmp_path / "state.json"
    changes = cc.scan(ws, state, NOW)
    assert not state.exists()
    assert changes["repos"][0]["head"] == sha
    assert [c["subject"] for c in changes["repos"][0]["commits"]] == ["A"]
    cc.commit_state(changes, state)
    saved = json.loads(state.read_text(encoding="utf-8"))
    assert list(saved.values()) == [sha]
    assert cc.scan(ws, state, NOW)["repos"] == []


def test_scan_cli_exit_code_3_when_no_changes(tmp_path):
    repo = tmp_path / "r"
    make_repo(repo, [("A", datetime.now(timezone.utc) - timedelta(days=30))])
    ws = write_ws(tmp_path, [{"alias": ["r"], "path": str(repo), "kind": "repo"}])
    out = tmp_path / "changes.json"
    r = subprocess.run([sys.executable, str(SCRIPT), "scan", "--workspaces", str(ws),
                        "--state", str(tmp_path / "s.json"), "--out", str(out)])
    assert r.returncode == 3
    assert json.loads(out.read_text(encoding="utf-8"))["repos"] == []


def test_normalize_remote_ssh_and_https():
    assert cc.normalize_remote("git@github.com:whdgk/repo.git\n") == "https://github.com/whdgk/repo"
    assert cc.normalize_remote("https://github.com/a/b.git") == "https://github.com/a/b"


def test_scan_skips_broken_repo_and_continues(tmp_path):
    good = tmp_path / "side" / "good"
    make_repo(good, [("A", NOW - timedelta(days=1))])
    unborn = tmp_path / "side" / "unborn"
    unborn.mkdir()
    git(unborn, "init", "-q")
    ws = write_ws(tmp_path, [{"alias": ["s"], "path": str(tmp_path / "side"), "kind": "container"}])
    changes = cc.scan(ws, tmp_path / "s.json", NOW)
    assert [Path(r["path"]).name for r in changes["repos"]] == ["good"]
    assert any("unborn" in w for w in changes["warnings"])


def test_container_skips_dot_directories(tmp_path):
    make_repo(tmp_path / "side" / ".keder2-worktrees", [("x", NOW)])
    make_repo(tmp_path / "side" / "real", [("x", NOW)])
    ws = write_ws(tmp_path, [{"alias": ["s"], "path": str(tmp_path / "side"), "kind": "container"}])
    assert [p.name for p in cc.discover_repos(ws)] == ["real"]


def test_files_with_korean_and_spaces(tmp_path):
    repo = tmp_path / "r"
    make_repo(repo, [("A", NOW - timedelta(days=2))])
    (repo / "독서 카드.md").write_text("x", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "B", date=NOW - timedelta(days=1))
    (c,) = cc.new_commits(repo, "main", git(repo, "rev-parse", "HEAD~1"), NOW)
    assert c.files == ["독서 카드.md"]
