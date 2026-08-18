"""Shared plumbing for the two extractors that read saved namuwiki pages.

`extract_voice_lines.py` and `extract_character_profiles.py` both need the same
two things: the visible text of a saved page, and a way to decide which
character a page belongs to. Keeping that here stops the two from drifting
apart — the parenthesis rule below was fixed once and silently missing from the
other, which is how 케이 ended up with voice lines but no profile.

The pages are an input the repository does not own. They live wherever the user
saved them, so every entry point takes `--source`.
"""
from __future__ import annotations

import email
import html
import re
from pathlib import Path

from common import ROOT

# 내려받은 문서의 기본 위치. 저장소 밖이라 `--source` 로 바꿀 수 있다.
DEFAULT_SOURCE = Path.home() / "Downloads" / "나무위키"
CARDS = ROOT / "src" / "20-characters"


def page_text(path: Path) -> list[str]:
    """저장된 문서의 보이는 텍스트를 줄 단위로 돌려준다."""
    if path.suffix.lower() == ".mhtml":
        msg = email.message_from_bytes(path.read_bytes())
        raw = "".join(
            part.get_payload(decode=True).decode(
                part.get_content_charset() or "utf-8", errors="replace")
            for part in msg.walk() if part.get_content_type() == "text/html")
    else:
        raw = path.read_text(encoding="utf-8", errors="replace")
    raw = re.sub(r"<script.*?</script>|<style.*?</style>", "", raw, flags=re.S)
    text = html.unescape(re.sub(r"<[^>]+>", "\n", raw))
    return [l.strip() for l in text.split("\n") if l.strip()]


def card_names() -> dict[str, tuple[str, str]]:
    """cid -> (표시 이름, 전체 이름). 코퍼스의 화자 표기는 카드의 `name` 을 쓴다."""
    out = {}
    for p in sorted(CARDS.rglob("*.md")):
        if p.stem.startswith("_"):
            continue
        t = p.read_text(encoding="utf-8")
        nm = (re.search(r"^name:\s*(.+?)\s*(?:#.*)?$", t, re.M) or [None, None])[1]
        full = (re.search(r"^name_full:\s*(.+)$", t, re.M) or [None, None])[1]
        if nm:
            out[p.stem] = (nm.strip(), (full or nm).strip())
    return out


def documents(source: Path) -> list[Path]:
    return [f for f in sorted(source.glob("*"))
            if f.suffix.lower() in (".mhtml", ".html")]


def match_documents(source: Path, names: dict) -> tuple[dict, list[str]]:
    """문서를 인물별로 묶는다. 제목은 `오가타 칸나 - 나무위키` 꼴이다.

    `_수영복` 같은 변형 꼬리와, 동명이의를 가르는 괄호를 함께 떼어 낸다.
    괄호를 떼지 않으면 `케이(블루 아카이브)` 가 어떤 카드와도 맞지 않아
    통째로 빠진다.
    """
    by_cid: dict[str, list[tuple[str, Path]]] = {}
    unmatched: list[str] = []
    for f in documents(source):
        title = f.stem.split(" - ")[0].strip()
        base = re.sub(r"\([^)]*\)", "", title.split("_")[0]).strip()
        hit = next((cid for cid, (nm, full) in names.items()
                    if base == full or base == nm or base.endswith(" " + nm)),
                   None)
        if hit:
            by_cid.setdefault(hit, []).append((title, f))
        else:
            unmatched.append(title)
    return by_cid, unmatched


def report_unmatched(unmatched: list[str], limit: int = 40) -> None:
    print(f"\n  인물로 연결되지 않은 문서 {len(unmatched)}개"
          f" (동아리·학원 문서 포함):")
    for i in range(0, min(len(unmatched), limit), 4):
        print("   " + " · ".join(unmatched[i:i + 4]))
