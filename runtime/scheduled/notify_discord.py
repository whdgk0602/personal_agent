"""blog-digest 결과를 Discord 웹훅으로 보낸다.

  python notify_discord.py --report <blog_contents>/.state/last-run.json --env runtime/scheduled/.env
보낼 초안·주간 요약이 없으면 아무것도 보내지 않는다.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import requests

MAX_CHARS = 2000
MAX_FILES = 10
ENV_KEY = "DISCORD_WEBHOOK_URL"


def load_webhook_url(env_file: Path) -> str:
    if os.environ.get(ENV_KEY):
        return os.environ[ENV_KEY]
    p = Path(env_file)
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition("=")
            if key.strip() == ENV_KEY and value.strip():
                return value.strip().strip('"').strip("'")
    raise RuntimeError(f"{ENV_KEY}가 없습니다. {p}에 넣어 주세요.")


def _title(path: Path) -> str:
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("# "):
                return line[2:].strip()
    except OSError:
        pass
    return path.stem


def build_message(report: dict) -> tuple[str, list[Path]]:
    drafts = [Path(p) for p in report.get("drafts", [])]
    weekly = [Path(p) for p in report.get("weekly", [])]
    if not drafts and not weekly:
        return "", []
    lines = ["📝 keder2 블로그 글감"]
    if report.get("summary"):
        lines.append(report["summary"])
    if drafts:
        lines.append("")
        lines.append(f"새 초안 {len(drafts)}편")
        lines += [f"- {_title(d)}" for d in drafts]
    if weekly:
        lines.append("")
        lines.append("이번 주 글감 후보 요약 첨부")
    return "\n".join(lines), drafts + weekly


def _chunks(text: str) -> list[str]:
    out, cur = [], ""
    for line in text.split("\n"):
        while len(line) > MAX_CHARS:
            if cur:
                out.append(cur)
                cur = ""
            out.append(line[:MAX_CHARS])
            line = line[MAX_CHARS:]
        candidate = f"{cur}\n{line}" if cur else line
        if len(candidate) > MAX_CHARS:
            out.append(cur)
            cur = line
        else:
            cur = candidate
    if cur:
        out.append(cur)
    return out or [""]


def _post(url: str, content: str, files: list[Path]) -> None:
    handles = [open(f, "rb") for f in files]
    try:
        payload = [(f"files[{i}]", (f.name, h)) for i, (f, h) in enumerate(zip(files, handles))]
        r = requests.post(url, data={"content": content}, files=payload or None, timeout=30)
    finally:
        for h in handles:
            h.close()
    if not 200 <= r.status_code < 300:
        raise RuntimeError(f"Discord 전송 실패: {r.status_code} {r.text[:200]}")


def send(url: str, content: str, files: list[Path]) -> None:
    chunks = _chunks(content)
    batches = [files[i:i + MAX_FILES] for i in range(0, len(files), MAX_FILES)]
    for i, chunk in enumerate(chunks):
        _post(url, chunk, batches[0] if i == 0 and batches else [])
    for batch in batches[1:]:
        _post(url, "", batch)


def send_reports(url: str, reports: list[Path]) -> list[Path]:
    """보고 파일들을 순서대로 보낸다. 성공한 것들을 돌려주고, 하나라도 실패하면 거기서 멈춘다."""
    sent = []
    for r in reports:
        content, files = build_message(json.loads(Path(r).read_text(encoding="utf-8")))
        if content:
            try:
                send(url, content, files)
            except (RuntimeError, requests.RequestException) as e:
                print(f"전송 실패: {r.name}: {e}")
                break
        sent.append(r)
    return sent


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", required=True)
    ap.add_argument("--pending-dir", default=None, help="이전에 못 보낸 보고를 모아 두는 폴더")
    ap.add_argument("--env", default=str(Path(__file__).with_name(".env")))
    a = ap.parse_args(argv)
    report = Path(a.report)
    pending_dir = Path(a.pending_dir) if a.pending_dir else report.parent / "pending"
    queue = sorted(pending_dir.glob("*.json")) if pending_dir.is_dir() else []
    if report.exists():
        queue.append(report)
    if not queue:
        print("보낼 보고 없음")
        return 0
    try:
        url = load_webhook_url(Path(a.env))
    except RuntimeError as e:
        print(e)
        sent = []
    else:
        sent = send_reports(url, queue)
    for r in sent:
        r.unlink()
    if report.exists():  # 이번 보고를 못 보냈으면 다음 실행 때 다시 보내도록 대기열로
        pending_dir.mkdir(parents=True, exist_ok=True)
        report.replace(pending_dir / f"{datetime.now():%Y%m%d-%H%M%S}.json")
    print(f"보고 {len(sent)}/{len(queue)}건 처리")
    return 0 if len(sent) == len(queue) else 1


if __name__ == "__main__":
    sys.exit(main())
