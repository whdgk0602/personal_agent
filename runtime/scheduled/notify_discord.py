"""blog-digest 결과를 Discord 웹훅으로 보낸다.

  python notify_discord.py --report <blog_contents>/.state/last-run.json --env runtime/scheduled/.env
보낼 초안·주간 요약이 없으면 아무것도 보내지 않는다.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", required=True)
    ap.add_argument("--env", default=str(Path(__file__).with_name(".env")))
    a = ap.parse_args(argv)
    report = json.loads(Path(a.report).read_text(encoding="utf-8"))
    content, files = build_message(report)
    if not content:
        print("보낼 초안·주간 요약 없음")
        return 0
    send(load_webhook_url(Path(a.env)), content, files)
    print(f"전송 완료: 파일 {len(files)}개")
    return 0


if __name__ == "__main__":
    sys.exit(main())
