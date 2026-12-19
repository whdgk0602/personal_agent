import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SETTINGS = ROOT / ".claude" / "settings.json"
WORKSPACES = ROOT / "workspaces.json"


def load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def to_rule_path(win_path: str) -> str:
    """'E:/foo/bar' -> '//e/foo/bar' (Claude Code 권한 규칙의 Windows 절대경로 표기)."""
    p = win_path.replace("\\", "/").rstrip("/")
    drive, rest = p.split(":", 1)
    return f"//{drive.lower()}{rest}"


def norm_dir(p: str) -> str:
    return p.replace("\\", "/").rstrip("/").lower()


def all_dirs(ws: dict) -> list[str]:
    return [w["path"] for w in ws["workspaces"]] + [ws["blog_contents"]]


def test_settings_is_valid_json():
    s = load(SETTINGS)
    assert "permissions" in s


def test_every_workspace_is_additional_directory():
    ws, s = load(WORKSPACES), load(SETTINGS)
    extra = {norm_dir(d) for d in s["permissions"]["additionalDirectories"]}
    for d in all_dirs(ws):
        assert norm_dir(d) in extra, d


def test_blocked_paths_denied_for_read_and_edit():
    ws, s = load(WORKSPACES), load(SETTINGS)
    deny = set(s["permissions"]["deny"])
    for b in ws["blocked"]:
        rp = to_rule_path(b)
        is_glob_or_file = "*" in rp or "." in rp.rsplit("/", 1)[-1]
        target = rp if is_glob_or_file else rp + "/**"
        assert f"Read({target})" in deny, b
        assert f"Edit({target})" in deny, b


def test_dangerous_commands_denied():
    deny = set(load(SETTINGS)["permissions"]["deny"])
    for rule in [
        "Bash(git push *)",
        "Bash(git -C * push *)",
        "Bash(git reset --hard *)",
        "Bash(git -C * reset --hard *)",
        "Bash(rm -rf *)",
        "Bash(Remove-Item *-Recurse*)",
        "Read(//**/.env)",
    ]:
        assert rule in deny, rule


def test_no_workspace_inside_blocked():
    ws = load(WORKSPACES)
    blocked = [norm_dir(b) for b in ws["blocked"]]
    for d in all_dirs(ws):
        nd = norm_dir(d)
        for b in blocked:
            assert not (nd == b or nd.startswith(b + "/")), (d, b)


def test_workspace_kinds_and_aliases():
    ws = load(WORKSPACES)
    by_path = {norm_dir(w["path"]): w for w in ws["workspaces"]}
    assert by_path["e:/bookiibookii/bookii"]["kind"] == "repo"
    assert "부키부키" in by_path["e:/bookiibookii/bookii"]["alias"]
    assert by_path["e:/사이드프로젝트"]["kind"] == "container"
    assert by_path["e:/bookiibookii"]["kind"] == "files"
    for w in ws["workspaces"]:
        assert w["kind"] in {"repo", "container", "files"}
        assert w["alias"], w


def test_powershell_tool_has_same_denies():
    deny = set(load(SETTINGS)["permissions"]["deny"])
    for rule in [
        "PowerShell(git push*)",
        "PowerShell(git -C * push*)",
        "PowerShell(git reset --hard*)",
        "PowerShell(git -C * reset --hard*)",
        "PowerShell(Remove-Item *-Recurse*)",
        "PowerShell(rm -r*)",
        "Bash(git push)",
        "Bash(git -C * push)",
    ]:
        assert rule in deny, rule


def test_powershell_tool_has_git_allows_without_switch():
    allow = load(SETTINGS)["permissions"]["allow"]
    assert "PowerShell(git status*)" in allow
    assert "PowerShell(git -C * commit*)" in allow
    assert not any("git switch" in r or "git -C * switch" in r for r in allow)


def test_worktree_root_is_allowed_and_used_by_skill():
    ws, s = load(WORKSPACES), load(SETTINGS)
    root = ws["worktree_root"]
    assert norm_dir(root) in {norm_dir(d) for d in s["permissions"]["additionalDirectories"]}
    skill = (ROOT / ".claude/skills/handle-request/SKILL.md").read_text(encoding="utf-8")
    assert root in skill
    assert "상위>/.keder2-worktrees" not in skill
