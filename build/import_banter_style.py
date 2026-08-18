"""Measure how each character opens a line and how they answer back, from the corpus.

Two things the cards did not carry before:

`speech.habit`
    A high-frequency opener such as Shiroko's "응." is a baseline habit, not a
    signature gag.  It was stored in `speech.markers`, which the runtime renders
    as "가끔만 ... 매 문장에 반복하지 않는다", so the build was actively telling
    the model to suppress the very thing that makes her sound like herself.
    Openers measured well above the corpus average move to `speech.habit`, which
    renders as a habit to keep rather than a gag to ration.

`banter`
    Every character used to banter with the same rhythm because nothing in the
    card said how *this* character answers back.  Reaction turns — a line that
    directly follows another student's line — are counted and reduced to a few
    surface numbers: how short the reply is, how often it carries an exclamation
    or a question, whether it opens with laughter.  Characters far from the
    corpus average get a style label; everyone with enough turns keeps the raw
    numbers, so even the middle of the distribution has its own texture.

Measurements land in `src/90-meta/banter-evidence.yaml`.  Cards are only touched
with `--apply`.

    python3 build/import_banter_style.py
    python3 build/import_banter_style.py --apply
"""

from __future__ import annotations

import argparse
import re
from collections import Counter, defaultdict
from pathlib import Path

import yaml

from common import ROOT, SRC, load_project
from index_official_dialogue import (
    CORPUS,
    SpeakerResolver,
    build_aliases,
    classify,
    clean_text,
)

CARDS = SRC / "20-characters"
EVIDENCE = SRC / "90-meta" / "banter-evidence.yaml"

# 발화 첫 마디. 한 어절 길이의 감탄·응답어만 본다.
OPENER_RE = re.compile(r"^([가-힣]{1,4})(?=[\s,.…!?~]|$)")
LAUGH_RE = re.compile(r"^(후후|후훗|후후후|아하하|하하|히히|헤헤|으헤|뉴후후|파햐햐|에헤)")

# 발화 표본이 이만큼은 있어야 비율을 신뢰한다.
MIN_LINES = 80
MIN_REACTIONS = 40

# 시작 습관 채택 기준. 편중도는 코퍼스 전체 평균 대비 배수다.
# 비율이 조금 낮아도 편중도가 압도적이면(호시노의 "으헤"처럼) 고유 습관으로 본다.
HABIT_MIN_COUNT = 15
HABIT_MIN_SHARE = 0.05
HABIT_MIN_LIFT = 2.5
HABIT_SIGNATURE_LIFT = 15
HABIT_SIGNATURE_SHARE = 0.03
HABIT_MAX = 2

# 이름·호칭으로 말을 여는 것은 감탄사 습관과 성격이 달라서 따로 다루지 않는다.
ADDRESS_WORDS = {"선생님", "선생", "선배", "언니", "누나", "오빠", "형", "회장", "부장"}

STYLES = {
    "능청": "웃음소리로 받아 넘기고 화제를 미끄러뜨린다. 정색하고 맞서지 않는다.",
    "소리": "목소리를 키우고 감탄사로 몰아붙인다. 반응이 즉각적이고 크다.",
    "단문": "짧은 사실 한 줄로 되받는다. 감탄사를 붙이지 않고 물러서지도 않는다.",
    "추궁": "되묻기로 파고든다. 상대가 얼버무린 지점을 다시 묻는다.",
    "정색": "감정 표시 없이 정확하게 지적한다. 목소리를 키우지 않는다.",
}


def measure() -> tuple[dict, dict]:
    project = load_project()
    aliases, _display = build_aliases(project)
    resolver = SpeakerResolver(aliases)

    totals: Counter[str] = Counter()
    openers: defaultdict[str, Counter[str]] = defaultdict(Counter)
    corpus_openers: Counter[str] = Counter()
    corpus_lines = 0
    reactions: defaultdict[str, Counter[str]] = defaultdict(Counter)

    for path in sorted(CORPUS.rglob("*.txt")):
        previous: str | None = None
        for raw in path.read_text(encoding="utf-8").splitlines():
            kind, speaker, payload = classify(raw)
            if kind != "dialogue" or not speaker or not payload:
                continue
            match = resolver.resolve(speaker)
            character_id = match.character_id
            if not character_id:
                previous = None
                continue
            text = clean_text(payload).strip()
            if not text:
                continue

            totals[character_id] += 1
            corpus_lines += 1
            head = OPENER_RE.match(text)
            if head:
                openers[character_id][head.group(1)] += 1
                corpus_openers[head.group(1)] += 1

            if previous and previous != character_id:
                row = reactions[character_id]
                row["turns"] += 1
                row["chars"] += len(text)
                row["short"] += len(text) <= 20
                row["exclaim"] += "!" in text
                row["question"] += "?" in text
                row["laugh"] += bool(LAUGH_RE.match(text))
            previous = character_id

    names = {word for word in aliases} | ADDRESS_WORDS

    habits: dict[str, list[dict]] = {}
    for character_id, total in totals.items():
        if total < MIN_LINES:
            continue
        found = []
        for word, count in openers[character_id].most_common(8):
            if word in names:
                continue
            share = count / total
            baseline = corpus_openers[word] / corpus_lines
            lift = share / baseline if baseline else 0.0
            signature = lift >= HABIT_SIGNATURE_LIFT and share >= HABIT_SIGNATURE_SHARE
            if (
                count >= HABIT_MIN_COUNT
                and lift >= HABIT_MIN_LIFT
                and (share >= HABIT_MIN_SHARE or signature)
            ):
                found.append(
                    {
                        "opener": word,
                        "count": count,
                        "lines": total,
                        "share": round(share, 4),
                        "lift": round(lift, 2),
                    }
                )
        if found:
            found.sort(key=lambda x: (-x["lift"], -x["share"]))
            habits[character_id] = found[:HABIT_MAX]

    banter: dict[str, dict] = {}
    for character_id, row in reactions.items():
        turns = row["turns"]
        if turns < MIN_REACTIONS:
            continue
        entry = {
            "turns": turns,
            "avg_len": round(row["chars"] / turns, 1),
            "short": round(row["short"] / turns, 3),
            "exclaim": round(row["exclaim"] / turns, 3),
            "question": round(row["question"] / turns, 3),
            "laugh": round(row["laugh"] / turns, 3),
        }
        entry["style"] = classify_style(entry)
        banter[character_id] = entry

    return habits, banter


def classify_style(row: dict) -> str | None:
    """Return a style label only when the numbers sit clearly off the average.

    Corpus averages: 단문 45%, 감탄 27%, 되묻기 28%, 웃음 시작 2%.
    """
    if row["laugh"] >= 0.05:
        return "능청"
    if row["exclaim"] >= 0.40:
        return "소리"
    if row["short"] >= 0.55 and row["exclaim"] <= 0.15:
        return "단문"
    if row["question"] >= 0.36:
        return "추궁"
    if row["exclaim"] <= 0.12:
        return "정색"
    return None


def habit_sentence(rows: list[dict]) -> str:
    lines = rows[0]["lines"]
    parts = ", ".join(f'{row["count"]}줄({row["share"]*100:.0f}%)' for row in rows)
    return f"공식 대사 {lines}줄 중 {parts}"


def evidence_sentence(row: dict) -> str:
    return (
        f"반응 턴 {row['turns']}회 · 단문 {row['short']*100:.0f}%"
        f" · 감탄 {row['exclaim']*100:.0f}% · 되묻기 {row['question']*100:.0f}%"
    )


def frontmatter_bounds(lines: list[str]) -> tuple[int, int]:
    if not lines or lines[0].strip() != "---":
        raise ValueError("frontmatter 가 --- 로 시작하지 않는다")
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            return 1, index
    raise ValueError("frontmatter 가 닫히지 않았다")


def block_bounds(lines: list[str], start: int, end: int, key: str) -> tuple[int, int] | None:
    """Return the [start, end) line span of a top-level frontmatter key."""
    for index in range(start, end):
        if lines[index].rstrip() == f"{key}:" or lines[index].startswith(f"{key}: "):
            stop = index + 1
            while stop < end and (not lines[stop].strip() or lines[stop].startswith((" ", "-"))):
                stop += 1
            return index, stop
    return None


LIST_ITEM_RE = re.compile(r"^(\s*)-\s")


def find_key(lines: list[str], start: int, end: int, key: str) -> int | None:
    """Return the line index of `key:` inside [start, end), any indentation."""
    pattern = re.compile(rf"^\s*{re.escape(key)}:\s*$")
    for index in range(start, end):
        if pattern.match(lines[index]):
            return index
    return None


def list_span(lines: list[str], key_index: int, end: int) -> tuple[int, str]:
    """Return (index after the list, item indentation) for the list under a key.

    카드마다 목록 들여쓰기가 2칸과 4칸으로 갈린다. YAML은 항목을 키와 같은
    깊이에 두는 것도 허용하므로, 키 이하로 내려가지 않는 `- ` 줄이면 항목으로 본다.
    """
    key_indent = len(lines[key_index]) - len(lines[key_index].lstrip())
    stop = key_index + 1
    indent = " " * key_indent
    while stop < end:
        match = LIST_ITEM_RE.match(lines[stop])
        if not match or len(match.group(1)) < key_indent:
            break
        if stop == key_index + 1:
            indent = match.group(1)
        stop += 1
    return stop, indent


def upsert_habit(lines: list[str], habits: list[str], note: str | None = None) -> list[str]:
    start, end = frontmatter_bounds(lines)
    speech = block_bounds(lines, start, end, "speech")
    if not speech:
        return lines
    speech_start, speech_end = speech

    # 기존 habit 블록을 걷어낸다.
    cleaned = list(lines)
    existing = find_key(cleaned, speech_start + 1, speech_end, "habit")
    if existing is not None:
        stop, _indent = list_span(cleaned, existing, speech_end)
        cleaned = cleaned[:existing] + cleaned[stop:]
    start, end = frontmatter_bounds(cleaned)
    speech_start, speech_end = block_bounds(cleaned, start, end, "speech")
    for index in range(speech_start + 1, speech_end):
        if cleaned[index].lstrip().startswith("habit_note:"):
            cleaned = cleaned[:index] + cleaned[index + 1:]
            break
    if not habits:
        return cleaned

    start, end = frontmatter_bounds(cleaned)
    speech_start, speech_end = block_bounds(cleaned, start, end, "speech")
    insert_at = speech_end
    item_indent = "  "
    for key in ("markers", "sources"):
        index = find_key(cleaned, speech_start + 1, speech_end, key)
        if index is None and key == "sources":
            # sources 는 흐름 스타일 한 줄로도 쓰인다.
            for probe in range(speech_start + 1, speech_end):
                if cleaned[probe].lstrip().startswith("sources:"):
                    index = probe
                    break
        if index is not None:
            insert_at = index
            if key == "markers":
                _stop, item_indent = list_span(cleaned, index, speech_end)
            break
    block = ["  habit:"] + [f"{item_indent}- {item}" for item in habits]
    if note:
        block.append(f"  habit_note: {note}")
    return cleaned[:insert_at] + block + cleaned[insert_at:]


def prune_markers(lines: list[str], habits: list[str]) -> list[str]:
    """Drop signature markers that the habit list now covers.

    Leaving "응." in `speech.markers` would make the runtime say both "자주 쓴다"
    and "가끔만 쓴다" about the same word.
    """
    if not habits:
        return lines
    promoted = {word.strip(".…!?~ ") for word in habits}
    start, end = frontmatter_bounds(lines)
    speech = block_bounds(lines, start, end, "speech")
    if not speech:
        return lines
    speech_start, speech_end = speech
    marker_start = find_key(lines, speech_start + 1, speech_end, "markers")
    if marker_start is None:
        return lines
    stop, _indent = list_span(lines, marker_start, speech_end)
    kept = [
        line
        for line in lines[marker_start + 1:stop]
        if line.split("-", 1)[1].strip().strip(".…!?~ ") not in promoted
    ]
    block = [lines[marker_start]] + kept if kept else []
    return lines[:marker_start] + block + lines[stop:]


def upsert_banter(lines: list[str], style: str | None, evidence: str | None) -> list[str]:
    start, end = frontmatter_bounds(lines)
    existing = block_bounds(lines, start, end, "banter")
    cleaned = lines[: existing[0]] + lines[existing[1]:] if existing else list(lines)
    if not evidence:
        return cleaned

    block = ["banter:"]
    if style:
        block.append(f"  style: {style}")
    block.append(f"  evidence: {evidence}")

    start, end = frontmatter_bounds(cleaned)
    speech = block_bounds(cleaned, start, end, "speech")
    insert_at = speech[1] if speech else end
    return cleaned[:insert_at] + block + cleaned[insert_at:]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="rewrite character cards")
    args = parser.parse_args()

    habits, banter = measure()

    evidence = {
        "version": 1,
        "_note": (
            "코퍼스에서 측정한 값만 담는다. build/import_banter_style.py 가 생성한다.\n"
            "habit 은 발화 시작어의 빈도와 코퍼스 평균 대비 편중도,\n"
            "banter 는 다른 학생의 말 바로 뒤에 오는 반응 턴의 표면 통계다.\n"
        ),
        "thresholds": {
            "min_lines": MIN_LINES,
            "min_reactions": MIN_REACTIONS,
            "habit_min_count": HABIT_MIN_COUNT,
            "habit_min_share": HABIT_MIN_SHARE,
            "habit_min_lift": HABIT_MIN_LIFT,
        },
        "habit": {key: habits[key] for key in sorted(habits)},
        "banter": {key: banter[key] for key in sorted(banter)},
    }
    EVIDENCE.write_text(
        yaml.safe_dump(evidence, allow_unicode=True, sort_keys=False, width=100),
        encoding="utf-8",
    )
    print(f"evidence: {EVIDENCE.relative_to(ROOT)}"
          f" (시작 습관 {len(habits)}명 / 받아치기 {len(banter)}명)")

    counts = Counter()
    for path in sorted(CARDS.rglob("*.md")):
        if path.name == "_schema.md":
            continue
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        match = re.search(r"^id:\s*(\S+)\s*$", text, re.MULTILINE)
        if not match:
            counts["no_id"] += 1
            continue
        card_id = match.group(1)
        entity = re.search(r"^entity_id:\s*(\S+)\s*$", text, re.MULTILINE)
        key = entity.group(1) if entity else card_id

        habit_rows = habits.get(key, [])
        habit_words = [row["opener"] for row in habit_rows]
        row = banter.get(key)
        updated = upsert_habit(
            lines, habit_words, habit_sentence(habit_rows) if habit_rows else None
        )
        updated = prune_markers(updated, habit_words)
        updated = upsert_banter(
            updated,
            row.get("style") if row else None,
            evidence_sentence(row) if row else None,
        )
        rendered = "\n".join(updated) + "\n"
        if rendered == text:
            counts["unchanged"] += 1
            continue
        counts["changed"] += 1
        if habit_words:
            counts["with_habit"] += 1
        if row and row.get("style"):
            counts["with_style"] += 1
        if args.apply:
            path.write_text(rendered, encoding="utf-8", newline="\n")

    print("mode:", "apply" if args.apply else "dry-run")
    print("cards:", dict(sorted(counts.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
