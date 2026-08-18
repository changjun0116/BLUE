"""Build `corpus/voice_lines/` from saved namuwiki pages.

The story corpus under `corpus/official_dialogue/` holds only scenario text, so
every quote a card took from in-game voice lines was unverifiable. That left a
permanent blind spot: 츠루기's `으아아!`, `덤벼!`, `크하하!` were fabricated and
only got caught because his screams in story text are all 키/캬/케. Thirty other
quotes across 칸나·카호·치세·니야 looked identical to those but turned out to be
real, and there was no way to tell them apart.

The pages carry the voice lines verbatim in a flat shape — a short label
(`잡담 2`, `EX 스킬 1`, `카페 3`) followed by the line itself:

    잡담 2
    커피를 내려오려 합니다만… 선생님께서도 드시겠습니까?
    잡담 3
    생활안전국의 아이들은 좋은 경찰이긴 합니다만…

So a line counts as dialogue when the line above it is a label. Article prose
has no such labels above it, which keeps the encyclopedia's own writing out.

Output goes to its own directory, not into `official_dialogue/`. Register and
pair measurements were all tuned against story text, and folding lobby voice
lines into that would silently move every number.

Usage:
    python build/extract_voice_lines.py            # 미리보기
    python build/extract_voice_lines.py --write    # corpus/voice_lines/ 생성
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from common import ROOT
from namuwiki_pages import (DEFAULT_SOURCE, card_names, match_documents,
                            page_text, report_unmatched)

OUT = ROOT / "corpus" / "voice_lines"

# 보이스 라벨에는 번호가 붙고 스탯 표의 라벨에는 붙지 않는다. 이 차이로 가른다.
# 번호를 요구하지 않았더니 `기본 스킬` 아래의 `30초`, `생일` 아래의 `9월 7일`,
# `메모리얼` 아래의 `해금 랭크` 가 전부 대사로 딸려 왔다.
LABEL = re.compile(
    r"^(로비|잡담|편성|기타|성장|인사|호감도|미션|카페|레벨|생일|"
    r"기본 스킬|EX 스킬|서브 스킬|노멀 스킬|전술|전투|부활|퇴각|관계|"
    r"타이틀|로그인|메모리얼|절대|승리|패배|스킬)"
    r"[가-힣 ()·]*\s*\d+\s*$")
# 번호가 없어도 보이스인 것들. `획득` 아래에 자기소개가 온다.
LABEL_BARE = re.compile(r"^(편성 선택 대사(\([^)]*\))?|획득|첫 인사|자기소개|"
                        r"메모리얼 로비)\s*$")
# 절 머리글 자체는 대사가 아니지만 앞 대사를 여기서 끊어야 한다. 끊지 않으면
# `…부르지 말아주셨으면 합니다. 편성` 처럼 머리글이 대사 끝에 붙는다.
TERMINATOR = re.compile(r"^(편성|전투|전략|기타|성장|로비|잡담|인사|미션|일상|"
                        r"대사|\[편집\]|전술 입장|전술 승리|스킬|메모리얼|"
                        r"프로필|기본 정보)\s*$")
# 문서 자체의 안내문·주석은 대사가 아니다.
NOISE = re.compile(r"(나무위키|편집|리다이렉트|문서의|출처|라이선스|토론|역사|"
                   r"분류:|파일:|링크|더 보기|접기|펼치기|^\d+\.$|^\[\d+\]$)")


def voice_rows(lines: list[str], variant: str) -> list[tuple[str, str, str]]:
    rows = []
    i = 0
    while i < len(lines):
        lab = lines[i]
        if not (LABEL.match(lab) or LABEL_BARE.match(lab)):
            i += 1
            continue
        # 한 대사가 여러 줄로 끊겨 있다. 다음 라벨까지 이어 붙인다. 붙이지
        # 않으면 `공안국의 출동에는 필요한 서류가 많다보니,` 처럼 문장이
        # 잘린 채로 남는다.
        chunk = []
        j = i + 1
        while j < len(lines) and not (LABEL.match(lines[j])
                                      or LABEL_BARE.match(lines[j])
                                      or TERMINATOR.match(lines[j])):
            b = lines[j]
            if not NOISE.search(b) and 2 <= len(b) <= 200:
                chunk.append(b)
            j += 1
            if len(chunk) >= 4:      # 라벨을 놓치면 본문까지 삼킨다
                break
        if chunk:
            rows.append((lab, variant, " ".join(chunk)))
        i = j if j > i else i + 1
    return rows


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
    for cid, files in sorted(by_cid.items()):
        nm = names[cid][0]
        rows = []
        for variant, f in files:
            rows += voice_rows(page_text(f), variant)
        if not rows:
            continue
        total += len(rows)
        written += 1
        if args.write:
            OUT.mkdir(parents=True, exist_ok=True)
            body = "\n".join(f"[{lab}|{var}] {nm}: {txt}" for lab, var, txt in rows)
            with open(OUT / f"{cid}.txt", "w", encoding="utf-8",
                      newline="\n") as fh:
                fh.write(body + "\n")

    print(f"■ 보이스 대사 {total:,}줄 / 인물 {written}명"
          f" ({'기록함' if args.write else '미리보기'})")
    report_unmatched(unmatched)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
