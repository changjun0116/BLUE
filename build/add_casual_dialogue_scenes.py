"""Add short, official multi-turn everyday dialogue scenes to character cards.

The one-line anchors in each card prove vocabulary and cadence, but they do not
show turn-taking.  This tool extracts compact exchanges from Favor, Group, and
Mini stories so the runtime can see how a character reacts to the teacher and
to other students in ordinary scenes.

The corpus is never modified.  Dry-run is the default.

Usage:
    python build/add_casual_dialogue_scenes.py
    python build/add_casual_dialogue_scenes.py --apply
"""
from __future__ import annotations

import argparse
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from common import ROOT, load_project
from index_official_dialogue import (
    CORPUS,
    SpeakerResolver,
    build_aliases,
    classify,
    clean_text,
    normalize_label,
)
from refine_character_cards import parse_frontmatter, parse_sections


CARDS = ROOT / "src" / "20-characters"
SECTION = "일상 RP 장면 앵커"
TEACHER_LINE_RE = re.compile(r'^\[s\]\s*["“](.+?)["”]\s*$')
SCENE_BREAK_RE = re.compile(r"^\[(?:Transition|BG:BG_Black)")
ODD_TEXT_RE = re.compile(r"\[|\]|#n|@|誦Ꝯ|popup")
MAIN_CRISIS_RE = re.compile(
    r"전투|공격|사격|발포|폭발|폭파|살해|죽(?:어|였|인|일)|사망|시체|적군|"
    r"구출|침입|체포|인질|탈출|비상|위험|응급|작전|임무|색채|크로마|"
    r"배신|쿠데타|테러|총력전|봉쇄|멸망|파괴|죽음|경고|에너지|출력|"
    r"다시는|잘못했|죄송|무서운|구금|납치|슬프|두렵|고통|절망|괴로|"
    r"눈물|울고|울었|흑……|용서"
)

# Main stories are normally excluded from an everyday teaching sample even
# when no explicit combat word occurs: exposition and hostile dialogue can be
# spoiler-heavy while looking superficially calm.  These documents were
# manually checked to contain a reusable low-stakes conversational beat.
MAIN_SAFE_PATHS = {
    "Main/0. 총학생회 편 1장/0편 1장 01화.txt",  # office workload conversation
    "Main/4. 카르바노그의 토끼 편 2장/4편 2장 07화.txt",  # long meeting and rice balls
    "Main/5. 백화요란 편 2장/5편 2장 09화.txt",  # an ordinary meal
    "Main/Ex. 로어추적 편 0장/EX편 0장 03화.txt",  # squad meal banter
    "Main/Ex. 로어추적 편 0장/EX편 0장 04화.txt",  # teacher teasing Yukino
    "Main/Ex. 로어추적 편 0장/EX편 0장 07화.txt",  # club folklore discussion
    "Main/Ex. 로어추적 편 0장/EX편 0장 02화.txt",  # routine visitor exchange
}


@dataclass(frozen=True)
class Turn:
    speaker_id: str
    speaker: str
    text: str
    line_number: int
    scene: int


@dataclass(frozen=True)
class Exchange:
    kind: str
    path: str
    category: str
    turns: tuple[Turn, ...]
    score: int


def clean_turn_text(value: str) -> str:
    value = clean_text(value).replace("#n", " ").replace("@", " ")
    value = value.strip().strip('"“”')
    return re.sub(r"\s+", " ", value).strip()


def collect_documents(project) -> list[tuple[str, str, list[Turn]]]:
    aliases, _display = build_aliases(project)
    resolver = SpeakerResolver(aliases)
    documents: list[tuple[str, str, list[Turn]]] = []

    for path in sorted(CORPUS.rglob("*.txt")):
        relative = path.relative_to(CORPUS).as_posix()
        category = relative.split("/", 1)[0]
        if category not in {"Favor", "Group", "Mini", "Event", "Main"}:
            continue
        turns: list[Turn] = []
        scene = 0
        for line_number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = raw.strip()
            if SCENE_BREAK_RE.match(stripped) or stripped.startswith("#"):
                scene += 1

            teacher = TEACHER_LINE_RE.match(stripped)
            if teacher:
                text = clean_turn_text(teacher.group(1))
                if 2 <= len(text) <= 120 and not ODD_TEXT_RE.search(text):
                    turns.append(Turn("teacher", "선생", text, line_number, scene))
                continue

            kind, raw_speaker, payload = classify(raw)
            if kind != "dialogue" or not raw_speaker or not payload:
                continue
            match = resolver.resolve(raw_speaker)
            if not match.character_id:
                continue
            text = clean_turn_text(payload)
            if not (2 <= len(text) <= 120) or ODD_TEXT_RE.search(text):
                continue
            turns.append(Turn(match.character_id, raw_speaker.strip(), text, line_number, scene))
        if turns:
            documents.append((relative, category, turns))
    return documents


def windows(turns: list[Turn], low: int = 3, high: int = 5):
    for size in range(low, high + 1):
        for start in range(0, len(turns) - size + 1):
            block = tuple(turns[start:start + size])
            if len({x.scene for x in block}) != 1:
                continue
            # Do not bridge a long narration, branch, or staging gap.
            if block[-1].line_number - block[0].line_number > size + 9:
                continue
            yield block


def liveliness(block: tuple[Turn, ...]) -> int:
    text = " ".join(x.text for x in block)
    score = min(12, text.count("?") * 2 + text.count("!") * 2)
    score += min(8, sum(text.count(x) for x in ("아하", "후후", "어라", "앗", "으", "하아")))
    score += 4 if len({x.speaker_id for x in block}) >= 3 else 0
    return score


def safe_main_block(block: tuple[Turn, ...]) -> bool:
    """Keep Main-story fallbacks conversational rather than dramatic."""
    text = " ".join(x.text for x in block)
    if MAIN_CRISIS_RE.search(text):
        return False
    # Long declarative runs are usually exposition even without crisis words.
    average = sum(len(x.text) for x in block) / len(block)
    return average <= 62 and any(mark in text for mark in ("?", "!", "…", "아", "응", "네"))


def candidates_for(
    character_id: str,
    documents: list[tuple[str, str, list[Turn]]],
    preferred_name: str,
) -> tuple[list[Exchange], list[Exchange]]:
    teacher: list[Exchange] = []
    peers: list[Exchange] = []
    for path, category, turns in documents:
        if category == "Main" and path not in MAIN_SAFE_PATHS:
            continue
        if not any(x.speaker_id == character_id for x in turns):
            continue
        for block in windows(turns):
            target_count = sum(x.speaker_id == character_id for x in block)
            if not target_count:
                continue
            speaker_ids = {x.speaker_id for x in block}
            base = liveliness(block) + target_count * 7
            alternations = sum(
                block[i].speaker_id != block[i + 1].speaker_id
                for i in range(len(block) - 1)
            )
            if category in {"Main", "Event"} and not safe_main_block(block):
                continue
            if "teacher" in speaker_ids:
                if category not in {"Favor", "Event", "Main"}:
                    continue
                # A target response after the teacher is more useful than an
                # exchange that stops on the user's prompt.
                reaction = any(
                    block[i].speaker_id == "teacher" and block[i + 1].speaker_id == character_id
                    for i in range(len(block) - 1)
                )
                direct_exchange = any(
                    {block[i].speaker_id, block[i + 1].speaker_id} == {"teacher", character_id}
                    for i in range(len(block) - 1)
                )
                if not direct_exchange:
                    continue
                if alternations < 2:
                    continue
                if not any(
                    x.speaker_id == "teacher" and re.search(r"[0-9A-Za-z가-힣]{2,}", x.text)
                    for x in block
                ):
                    continue
                category_score = {"Favor": 45, "Event": 28, "Main": 4}[category]
                folder = Path(path).parts[1] if len(Path(path).parts) > 1 else ""
                base_story = normalize_label(folder) == normalize_label(preferred_name)
                score = (
                    base + category_score + (35 if base_story else 0)
                    + (12 if reaction else 0) + (8 if target_count >= 2 else 0)
                )
                teacher.append(Exchange("teacher", path, category, block, score))
            else:
                other_students = speaker_ids - {character_id}
                if not other_students:
                    continue
                if alternations < 2:
                    continue
                target_transitions = sum(
                    block[i].speaker_id != block[i + 1].speaker_id
                    and character_id in {block[i].speaker_id, block[i + 1].speaker_id}
                    for i in range(len(block) - 1)
                )
                if target_transitions < 2:
                    continue
                category_score = {
                    "Group": 48, "Mini": 44, "Event": 40, "Favor": 20, "Main": 4,
                }.get(category, 0)
                score = base + category_score + (10 if target_count >= 2 else 0)
                peers.append(Exchange("peers", path, category, block, score))
    key = lambda x: (-x.score, x.path, x.turns[0].line_number)
    return sorted(teacher, key=key), sorted(peers, key=key)


def choose_exchanges(
    character_id: str,
    documents: list[tuple[str, str, list[Turn]]],
    preferred_name: str,
) -> list[Exchange]:
    teacher, peers = candidates_for(character_id, documents, preferred_name)
    chosen: list[Exchange] = []
    if teacher:
        chosen.append(teacher[0])
    primary_peers = [x for x in peers if x.category != "Event"]
    event_peers = [x for x in peers if x.category == "Event"]
    if primary_peers:
        candidate = next(
            (x for x in primary_peers if all(x.path != old.path for old in chosen)),
            primary_peers[0],
        )
        chosen.append(candidate)
    if event_peers:
        candidate = next(
            (x for x in event_peers if all(x.path != old.path for old in chosen)),
            None,
        )
        if candidate:
            chosen.append(candidate)
    if len(chosen) == 1 and len(teacher) > 1:
        candidate = next((x for x in teacher[1:] if x.path != teacher[0].path), None)
        if candidate:
            chosen.append(candidate)
    return chosen[:3]


def render_section(exchanges: list[Exchange]) -> list[str]:
    lines = [
        "> 아래는 공식 일상 장면에서 이어진 대화를 짧게 발췌한 것이다. 문장을 복사하는 예문이 아니라, 상대의 말에 반응하는 순서·관계의 온도·농담을 받아치는 강도를 잡는 앵커로 사용한다.",
        "> 새 RP에서는 현재 장소와 관계 단계에 맞는 새 대사를 만들며, 이 장면의 사건을 반복하지 않는다.",
    ]
    for exchange in exchanges:
        if exchange.category == "Main":
            label = "메인 스토리 속 비전투 대화 호흡"
        elif exchange.category == "Event" and exchange.kind == "peers":
            label = "이벤트 속 학생 간 일상 티키타카"
        elif exchange.kind == "teacher":
            label = "선생과의 일상 상호작용"
        else:
            label = "학생 간 일상 티키타카"
        lines += ["", f"**{label}**", "", f"- 출처: `{exchange.path}`", ""]
        for turn in exchange.turns:
            lines.append(f"> {turn.speaker}: {turn.text}")
    return lines


def rewrite_section(text: str, lines: list[str] | None) -> str:
    fm_raw, _meta, body = parse_frontmatter(text)
    preamble, sections = parse_sections(body)
    result: list[tuple[str, list[str]]] = []
    inserted = False
    for title, content in sections:
        if title == SECTION:
            if lines is not None and not inserted:
                result.append((SECTION, lines))
                inserted = True
            continue
        if lines is not None and not inserted and title in {"장면별 변화", "배경", "발설 조건", "변형", "관계 운용", "연기 시 주의"}:
            result.append((SECTION, lines))
            inserted = True
        result.append((title, content))
    if lines is not None and not inserted:
        result.append((SECTION, lines))

    def trimmed(content: list[str]) -> list[str]:
        content = list(content)
        while content and not content[0].strip():
            content.pop(0)
        while content and not content[-1].strip():
            content.pop()
        return content

    rendered = ["---", fm_raw.rstrip(), "---", ""]
    rendered.extend(preamble)
    if preamble and preamble[-1].strip():
        rendered.append("")
    for index, (title, content) in enumerate(result):
        rendered += [f"## {title}", ""]
        rendered.extend(trimmed(content))
        if index != len(result) - 1:
            rendered.append("")
    return "\n".join(rendered).rstrip() + "\n"


def write_card(path: Path, text: str) -> None:
    """Retry transient OneDrive reparse-point write failures."""
    last_error: OSError | None = None
    for attempt in range(6):
        try:
            path.write_text(text, encoding="utf-8", newline="\n")
            return
        except OSError as exc:
            last_error = exc
            # Reading forces an online-only placeholder to hydrate.  OneDrive
            # can still hold the reparse handle briefly, hence the short retry.
            path.read_bytes()
            time.sleep(0.2 * (attempt + 1))
    assert last_error is not None
    raise last_error


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="rewrite character cards")
    args = parser.parse_args()

    project = load_project()
    documents = collect_documents(project)
    counts = Counter()
    missing: list[str] = []

    for path in sorted(CARDS.rglob("*.md")):
        if path.name == "_schema.md":
            continue
        original = path.read_text(encoding="utf-8")
        _fm, meta, _body = parse_frontmatter(original)
        card_id = str(meta.get("id"))
        entity_id = str(meta.get("entity_id") or card_id)

        # The hostile phase has no ordinary social baseline.  Favor scenes for
        # the shared entity belong to the allied card and must not leak here.
        if card_id in {"shiroko_terror_chroma", "yume"}:
            exchanges: list[Exchange] = []
        else:
            character_documents = documents
            if card_id == "shiroko_terror":
                character_documents = [x for x in documents if x[1] == "Favor"]
            exchanges = choose_exchanges(
                entity_id,
                character_documents,
                str(meta.get("name") or card_id),
            )

        if not exchanges:
            counts["without_scene"] += 1
            missing.append(path.relative_to(ROOT).as_posix())
            updated = rewrite_section(original, None)
            if updated != original.replace("\r\n", "\n"):
                counts["removed"] += 1
                if args.apply:
                    write_card(path, updated)
            continue
        kinds = {x.kind for x in exchanges}
        counts["cards"] += 1
        counts["scenes"] += len(exchanges)
        counts["event_scenes"] += sum(x.category == "Event" for x in exchanges)
        counts["turns"] += sum(len(x.turns) for x in exchanges)
        counts["teacher"] += "teacher" in kinds
        counts["peers"] += "peers" in kinds

        updated = rewrite_section(original, render_section(exchanges))
        if updated == original.replace("\r\n", "\n"):
            counts["unchanged"] += 1
        else:
            counts["changed"] += 1
            if args.apply:
                write_card(path, updated)

    print("mode:", "apply" if args.apply else "dry-run")
    print("documents:", len(documents))
    print("result:", dict(sorted(counts.items())))
    if missing:
        print("without safe everyday exchange:")
        for item in missing:
            print(" -", item)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
