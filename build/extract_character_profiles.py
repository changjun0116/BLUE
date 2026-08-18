"""Build `corpus/character_profiles/` from saved namuwiki pages.

The dialogue corpus holds scenario text and `corpus/voice_lines/` holds lobby
and skill voices, so a fact that lives only in the in-game character profile was
unverifiable in both. That is how a sweep for non-canonical titles flagged
시로코's `행동반장`: it appears zero times in dialogue and zero times in voice
lines, yet the game's own profile blurb says
`스포츠를 좋아하는 아비도스 대책위원회의 행동반장.`

Profile text is where 직함 and 소속 concentrate — `정의실현부 부원`,
`현룡문의 회장, 혹은 문주`, `엔지니어부의 부원`, `FOX 소대의 부소대장. 콜사인은
<FOX 2>` — which is exactly what the dialogue corpus is weakest at.

Only the `기본 정보` block is taken. It sits just above the stat table and is
the game's own description. The neighbouring `인물 소개` and `개요` sections are
the encyclopedia's prose — 프라나's opens `모바일 게임 블루 아카이브의 등장
캐릭터` — so they stay out. Mixing the two would put community writing into a
corpus the build treats as official.

Output goes to its own directory for the same reason `voice_lines/` does:
register and pair measurements were tuned against dialogue, and folding profile
prose into that would move every number.

Usage:
    python build/extract_character_profiles.py          # 미리보기
    python build/extract_character_profiles.py --write  # 코퍼스 생성
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from common import ROOT
from namuwiki_pages import (DEFAULT_SOURCE, card_names, match_documents,
                            page_text, report_unmatched)

OUT = ROOT / "corpus" / "character_profiles"

# `기본 정보` 아래 문단이 끝나는 자리. 능력치 표와 스킬 절이 바로 이어진다.
STOP = re.compile(r"^(능력치|기본 능력치|프로필|기본 스킬|EX 스킬|서브 스킬|"
                  r"노멀 스킬|스탯|Lv\.|성장|무기|장비|코스튬|스킬|전용 장비|"
                  r"해방|\d|★|■|▲)")
# 스탯·스킬 수치가 프로필 문단으로 새어 든다. `T1 치명 대미지 2000 증가 T2` 가
# 시로코 항목에 통째로 하나 더 실렸다.
STATS = re.compile(r"(^T\d|\bT\d\b|대미지|명중치|회피치|사거리|코스트|"
                   r"공격력|방어력|치명|폭발|관통|신비|진동|경장갑|중장갑)")
# 문서 자체의 안내문·주석은 프로필이 아니다.
NOISE = re.compile(r"(나무위키|편집|리다이렉트|라이선스|토론|역사|분류:|파일:|"
                   r"더 보기|접기|펼치기|^\[\d+\]$)")


def blurbs(lines: list[str], full_name: str):
    """`기본 정보` 블록마다 그 아래 문단을 모은다."""
    for i, l in enumerate(lines):
        if l != "기본 정보":
            continue
        buf = []
        for nxt in lines[i + 1:i + 10]:
            if STOP.match(nxt) or NOISE.search(nxt) or STATS.search(nxt):
                break
            buf.append(nxt)
        text = re.sub(r"\s+", " ", " ".join(buf)).strip()
        # `[ 학생 소개 ]` 머리표와, 그 뒤에 한 번 더 붙는 이름을 떼어 낸다.
        text = re.sub(r"^\[\s*학생 소개\s*\]\s*", "", text)
        if full_name and text.startswith(full_name):
            text = text[len(full_name):].strip()
        # 문단 끝에 표 머리글이 붙어 오는 경우를 자른다.
        text = re.sub(r"\s*(기본 능력치|능력치|기본 정보)\s*$", "", text).strip()
        if 12 <= len(text) <= 400:
            yield text


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE,
                    help="내려받은 나무위키 문서 디렉터리")
    ap.add_argument("--write", action="store_true", help="코퍼스를 기록한다")
    args = ap.parse_args()
    if not args.source.exists():
        print(f"문서 디렉터리를 찾을 수 없다: {args.source}")
        return 1

    names = card_names()
    by_cid, unmatched = match_documents(args.source, names)

    total = written = 0
    empty = []
    for cid, files in sorted(by_cid.items()):
        nm, full = names[cid]
        rows: list[tuple[str, str]] = []      # (문서 제목, 프로필)
        seen: list[str] = []
        for variant, f in files:
            for text in blurbs(page_text(f), full):
                if text in seen:   # 같은 프로필이 한 문서에 두 번 실리기도 한다
                    continue
                seen.append(text)
                rows.append((variant, text))
        if not rows:
            # 아로나·프라나·린·유키노는 문서에 `기본 정보` 블록 자체가 없다.
            empty.append(cid)
            continue
        total += len(rows)
        written += 1
        if args.write:
            OUT.mkdir(parents=True, exist_ok=True)
            body = "\n".join(f"[기본 정보|{var}] {nm}: {t}" for var, t in rows)
            with open(OUT / f"{cid}.txt", "w", encoding="utf-8",
                      newline="\n") as fh:
                fh.write(body + "\n")

    print(f"■ 프로필 {total:,}건 / 인물 {written}명"
          f" ({'기록함' if args.write else '미리보기'})")
    if empty:
        print(f"\n  문서는 있으나 `기본 정보` 블록이 없는 인물 {len(empty)}명: "
              + ", ".join(sorted(empty)))
    report_unmatched(unmatched)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
