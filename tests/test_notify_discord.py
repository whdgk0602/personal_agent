import json
from pathlib import Path

import pytest

import notify_discord as nd


class FakeResp:
    def __init__(self, status: int):
        self.status_code = status
        self.text = "err"


@pytest.fixture
def calls(monkeypatch):
    sent = []

    def fake_post(url, data=None, files=None, timeout=None):
        names = [f[1][0] for f in (files or [])]
        sent.append({"url": url, "content": data["content"], "files": names})
        return FakeResp(200)

    monkeypatch.setattr(nd.requests, "post", fake_post)
    return sent


def test_env_var_overrides_file(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("DISCORD_WEBHOOK_URL=https://file\n", encoding="utf-8")
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://envvar")
    assert nd.load_webhook_url(env) == "https://envvar"
    monkeypatch.delenv("DISCORD_WEBHOOK_URL")
    assert nd.load_webhook_url(env) == "https://file"


def test_missing_url_raises(tmp_path, monkeypatch):
    monkeypatch.delenv("DISCORD_WEBHOOK_URL", raising=False)
    with pytest.raises(RuntimeError):
        nd.load_webhook_url(tmp_path / "none.env")


def test_build_message_empty_when_no_drafts_or_weekly():
    assert nd.build_message({"summary": "노트만 갱신", "drafts": [], "weekly": [], "notes_updated": ["a"]}) == ("", [])


def test_build_message_lists_draft_titles_and_attaches_files(tmp_path):
    d = tmp_path / "2026-12-19-독서카드-리디자인.md"
    d.write_text("# 독서카드 리디자인\n본문", encoding="utf-8")
    w = tmp_path / "2026-W51.md"
    w.write_text("# 주간", encoding="utf-8")
    content, files = nd.build_message({"summary": "요약입니다", "drafts": [str(d)], "weekly": [str(w)],
                                       "notes_updated": []})
    assert "요약입니다" in content
    assert "독서카드 리디자인" in content
    assert files == [d, w]


def test_long_message_is_chunked(calls):
    text = "\n".join(["가" * 99] * 45)  # 45줄 * 100자 = 4500자
    nd.send("https://hook", text, [])
    assert len(calls) == 3
    assert all(len(c["content"]) <= 2000 for c in calls)
    assert "".join(c["content"] for c in calls).replace("\n", "") == text.replace("\n", "")


def test_more_than_10_files_split(calls, tmp_path):
    files = []
    for i in range(12):
        f = tmp_path / f"f{i}.md"
        f.write_text("x", encoding="utf-8")
        files.append(f)
    nd.send("https://hook", "짧은 메시지", files)
    assert [len(c["files"]) for c in calls] == [10, 2]
    assert calls[0]["content"] == "짧은 메시지"


def test_non_2xx_raises(monkeypatch):
    monkeypatch.setattr(nd.requests, "post", lambda *a, **k: FakeResp(400))
    with pytest.raises(RuntimeError):
        nd.send("https://hook", "x", [])


def _report(tmp_path, name, draft_title):
    d = tmp_path / f"{name}.md"
    d.write_text(f"# {draft_title}", encoding="utf-8")
    r = tmp_path / f"{name}.json"
    r.write_text(json.dumps({"summary": name, "drafts": [str(d)], "weekly": [], "notes_updated": []},
                            ensure_ascii=False), encoding="utf-8")
    return r


def test_send_reports_sends_pending_then_new_and_removes_sent(calls, tmp_path):
    pending = tmp_path / "pending"
    pending.mkdir()
    old = _report(pending, "old", "지난번 초안")
    new = _report(tmp_path, "new", "새 초안")
    sent = nd.send_reports("https://hook", [old, new])
    assert sent == [old, new]
    assert "지난번 초안" in calls[0]["content"] and "새 초안" in calls[1]["content"]


def test_cli_moves_failed_report_to_pending(tmp_path, monkeypatch):
    monkeypatch.setattr(nd.requests, "post", lambda *a, **k: FakeResp(500))
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://hook")
    state = tmp_path / ".state"
    state.mkdir()
    report = _report(state, "last-run", "실패할 초안")
    code = nd.main(["--report", str(report), "--pending-dir", str(state / "pending")])
    assert code == 1
    assert not report.exists()
    assert len(list((state / "pending").glob("*.json"))) == 1


def test_cli_success_clears_pending(calls, tmp_path, monkeypatch):
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://hook")
    state = tmp_path / ".state"
    (state / "pending").mkdir(parents=True)
    _report(state / "pending", "old", "지난번 초안")
    report = _report(state, "last-run", "새 초안")
    assert nd.main(["--report", str(report), "--pending-dir", str(state / "pending")]) == 0
    assert list((state / "pending").glob("*.json")) == []
    assert len(calls) == 2
