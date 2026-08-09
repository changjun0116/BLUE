"""Normalize character cards and ground them in the official dialogue corpus.

This is a deterministic migration tool.  It does not invent personality prose:
it preserves the existing card claims, moves them into the rev.2 section order,
removes placeholder/example boilerplate, adds measured speech rhythms, and
selects short verbatim anchors from the user-supplied official corpus.

Usage:
    python build/refine_character_cards.py          # dry run
    python build/refine_character_cards.py --apply  # rewrite cards
"""
from __future__ import annotations

import argparse
import re
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import yaml

from common import ROOT, load_project
from index_official_dialogue import (
    CORPUS,
    SpeakerResolver,
    build_aliases,
    classify,
    normalize_label,
)


CARDS = ROOT / "src" / "20-characters"
EVIDENCE = ROOT / "corpus" / "index" / "official_dialogue_evidence.yaml"
OVERRIDES = ROOT / "build" / "character_section_overrides.yaml"

# These cards have already received a manual, corpus-led pass.  The bulk
# migration must never overwrite that higher quality work.
MANUALLY_REFINED = {
    "ayane", "hoshino", "nonomi", "serika", "shiroko", "shiroko_terror",
    "yume", "shiroko_terror_chroma", "saki", "miyako", "moe", "miyu", "yukino", "niko", "kurumi", "otogi", "kei",
    "momoi", "yuzu", "midori", "alice",
}

SECTION_ALIASES = {
    "핵심 정체성 (Core Identity)": "행동 원리",
    "핵심 뼈대 설정": "행동 원리",
    "성격 및 특징 (Personality & Traits)": "성격",
    "성격 및 캐릭터성 (Personality & Traits)": "성격",
    "Persona": "성격",
    "🎭 Persona": "성격",
    "👤 Persona": "성격",
    "👤 Persona (캐릭터성)": "성격",
    "대사 및 말투 (Speech Patterns)": "말투",
    "대사 대 말투 (Speech Patterns)": "말투",
    "Speech Patterns": "말투",
    "대인 관계 (Relationships)": "관계 운용",
    "Relationships": "관계 운용",
    "취급 주의 및 금지 사항 (Anti-Meme & Guidelines)": "연기 시 주의",
    "주의 사항 (Anti-Meme & Guidelines)": "연기 시 주의",
    "🔗 관련 데이터링크 (AI Reference)": "관련 데이터",
    "Data Links": "관련 데이터",
}

DISCARD_SECTIONS = {
    "Dialogue Examples", "💬 Dialogue Examples", "🗣️ Dialogue Examples",
    "🗣️ Dialogue Examples (대사 예시)", "검사용 예시",
}

STANDARD_ORDER = [
    "단계 경계", "행동 원리", "외형", "성격", "말투", "공식 대사 앵커",
    "일상 RP 장면 앵커", "장면별 변화", "배경", "발설 조건", "변형", "관계 운용", "연기 시 주의",
    "관련 데이터",
]

BOILERPLATE_RE = re.compile(
    r"^>\s*\[!(?:IMPORTANT|WARNING)\]|"
    r"^>\s*(?:아래 항목은|2차 창작 및 인터넷 밈에서 유래한)",
)
EXAMPLE_HEADING_RE = re.compile(r"^\*\*대사 예시(?:\s*\([^)]*\))?\*\*")
OLD_QUOTE_RE = re.compile(r"^\s*-\s*[\"“].+[\"”](?:\s*\([^)]*\))?\s*$")
ODD_TEXT_RE = re.compile(r"[@#$%^]|誦Ꝯ|\[popup")
DAILY_CATEGORIES = {"Favor", "Group", "Mini", "Event"}
DAILY_ROUTINE_RE = re.compile(
    r"안녕|좋은 아침|어서 오|다녀오|돌아가|내일 보|점심|저녁|간식|식사|"
    r"먹|마시|산책|쇼핑|카페|디저트|요리|연습|수업|공부|숙제|책|그림|"
    r"청소|약속|쉬|낮잠|자러|놀러|같이 놀|함께 걷|고마|잘 부탁"
)
HIGH_INTENSITY_RE = re.compile(
    r"죽|살해|공격|전투|폭발|비상|인질|배신|파멸|끝장|다칠|구출|구조|"
    r"숙청|심문|스파이|쓰러|비박|절대로|말도 안|타락했|으아아|꺄아|"
    r"그만해|용서 못|싫어|분노"
)
STUTTER_RE = re.compile(r"^(?:[가-힣]{1,2},\s*){1,3}[가-힣]")


@dataclass(frozen=True)
class DialogueLine:
    character_id: str
    text: str
    path: str
    category: str
    score: int = 0


def parse_frontmatter(text: str) -> tuple[str, dict, str]:
    match = re.match(r"\A---\s*\n(.*?)\n---\s*\n?", text, re.S)
    if not match:
        raise ValueError("missing YAML frontmatter")
    raw = match.group(1)
    return raw, yaml.safe_load(raw) or {}, text[match.end():]


def parse_sections(body: str) -> tuple[list[str], list[tuple[str, list[str]]]]:
    preamble: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    title: str | None = None
    lines: list[str] = []
    for raw in body.splitlines():
        match = re.match(r"^##\s+(.+?)\s*$", raw)
        if match:
            if title is None:
                preamble = lines
            else:
                sections.append((title, lines))
            title = match.group(1)
            lines = []
        else:
            lines.append(raw)
    if title is None:
        preamble = lines
    else:
        sections.append((title, lines))
    return preamble, sections


def clean_lines(lines: list[str], *, speech: bool = False) -> list[str]:
    out: list[str] = []
    skipping_examples = False
    for raw in lines:
        stripped = raw.strip()
        if EXAMPLE_HEADING_RE.match(stripped):
            skipping_examples = True
            continue
        if skipping_examples:
            # In the legacy format the examples subsection always runs to the
            # next H2, already split by parse_sections.
            continue
        if BOILERPLATE_RE.match(stripped):
            continue
        if "TBD (추가 예정)" in stripped:
            continue
        if speech and OLD_QUOTE_RE.match(raw):
            # Unverified handcrafted examples are replaced by corpus anchors.
            continue
        out.append(raw.rstrip())
    while out and not out[0].strip():
        out.pop(0)
    while out and not out[-1].strip():
        out.pop()
    # Collapse excessive blank lines without disturbing authored paragraphs.
    compact: list[str] = []
    for line in out:
        if not line.strip() and compact and not compact[-1].strip():
            continue
        compact.append(line)
    return compact


def split_identity(
    lines: list[str], known_names: set[str]
) -> tuple[list[str], list[str], list[str]]:
    identity: list[str] = []
    appearance: list[str] = []
    speech: list[str] = []
    for line in lines:
        stripped = line.strip()
        value = re.sub(r"^-\s*", "", stripped).strip()
        normalized = re.sub(r"[^0-9A-Za-z가-힣]", "", value).lower()
        if re.match(r"^\s*-\s*(?:\*\*)?외형(?:\*\*)?\s*:", line):
            appearance.append(re.sub(r"^\s*-\s*(?:\*\*)?외형(?:\*\*)?\s*:\s*", "", line))
        elif normalized in known_names:
            # Roster imports left bare character names among personality
            # bullets.  Identity and club membership already live in YAML.
            continue
        elif re.match(r"^[가-힣A-Za-z0-9_*]+(?:\s+(?:연구회|위원회|트룹|동아리|부))$", value):
            continue
        elif any(token in value for token in ("말투", "존댓말", "반말", "해요체", "합쇼체", "호칭")):
            speech.append(line)
        else:
            identity.append(line)
    return clean_lines(identity), clean_lines(appearance), clean_lines(speech)


def collect_dialogue(project) -> dict[str, list[DialogueLine]]:
    aliases, _display = build_aliases(project)
    resolver = SpeakerResolver(aliases)
    collected: dict[str, list[DialogueLine]] = defaultdict(list)
    seen: dict[str, set[str]] = defaultdict(set)
    for path in sorted(CORPUS.rglob("*.txt")):
        rel = path.relative_to(CORPUS).as_posix()
        category = rel.split("/", 1)[0]
        for raw in path.read_text(encoding="utf-8").splitlines():
            kind, speaker, payload = classify(raw)
            if kind != "dialogue" or not speaker or not payload:
                continue
            # Memorial-lobby timing markup can look like a dialogue colon to
            # the generic parser ("― [log=...][wa:400]...").  It is not a
            # speaker label and must never become a character quote.
            if speaker.lstrip().startswith("―") or "[log=" in speaker:
                continue
            match = resolver.resolve(speaker)
            cid = match.character_id
            if not cid:
                continue
            text = re.sub(r"\s+", " ", payload).strip()
            if not (5 <= len(text) <= 135):
                continue
            if (ODD_TEXT_RE.search(text) or "“" in text or "”" in text
                    or re.match(r"^\d+\]", text)):
                continue
            normalized = re.sub(r"[^0-9A-Za-z가-힣]", "", text)
            if len(normalized) < 4 or normalized in seen[cid]:
                continue
            seen[cid].add(normalized)
            collected[cid].append(DialogueLine(cid, text, rel, category))
    return collected


def score_line(
    line: DialogueLine,
    base_names: set[str],
    teacher_terms: set[str],
    frequent_words: list[str],
    markers: list[str],
) -> int:
    score = 0
    parts = Path(line.path).parts
    folder = normalize_label(parts[1]) if len(parts) > 1 else ""
    if line.category == "Favor" and folder in base_names:
        score += 28
    elif line.category == "Favor":
        score += 12
    elif line.category == "Main":
        score += 14
    elif line.category == "Event":
        score += 10
    elif line.category in {"Group", "Mini"}:
        score += 8
    if any(term in line.text for term in teacher_terms):
        score += 15
    score += min(12, sum(3 for word in frequent_words[:12] if word in line.text))
    for marker in markers:
        marker = re.sub(r"[~.!?…⋯\s]", "", str(marker))
        if len(marker) >= 2 and marker in re.sub(r"\s", "", line.text):
            score += 7
    if "!" in line.text or "?" in line.text:
        score += 4
    if "……" in line.text or "……." in line.text:
        score += 2
    if 14 <= len(line.text) <= 80:
        score += 8
    elif len(line.text) > 110:
        score -= 8
    if re.match(r"^(?:그|이|저)건[……,. ]", line.text):
        score -= 4
    return score


def daily_line_score(
    line: DialogueLine,
    teacher_terms: set[str],
    base_names: set[str],
) -> int | None:
    """Score a genuinely low-intensity everyday utterance.

    Category membership alone is not a tone label: Favor stories contain
    embarrassment, panic, and serious confessions.  This scorer intentionally
    prefers mundane actions and calm cadence while rejecting obvious peaks.
    """
    if line.category not in DAILY_CATEGORIES:
        return None
    text = line.text
    if not (6 <= len(text) <= 100):
        return None
    if "?!" in text or "!?" in text or text.count("!") >= 2:
        return None
    # Do not manufacture an everyday label from a merely calm sentence.
    # There must be a concrete routine cue in the utterance itself.
    if not DAILY_ROUTINE_RE.search(text):
        return None

    score = {"Favor": 42, "Group": 34, "Mini": 32, "Event": 24}[line.category]
    if line.category == "Favor":
        parts = Path(line.path).parts
        folder = normalize_label(parts[1]) if len(parts) > 1 else ""
        if folder in base_names:
            score += 28
    score += 22
    if re.match(r"^(?:안녕|어서|응[., ]|네[., ]|그럼|다녀)", text):
        score += 12
    if any(term in text for term in teacher_terms):
        score += 5
    if not HIGH_INTENSITY_RE.search(text):
        score += 12
    else:
        score -= 35
    if not STUTTER_RE.match(text):
        score += 10
    else:
        score -= 18
    score -= text.count("!") * 7
    score -= text.count("?") * 3
    score -= min(12, text.count("……") * 2)
    if 12 <= len(text) <= 65:
        score += 8
    return score


def choose_anchors(meta: dict, profile: dict, lines: list[DialogueLine]) -> list[tuple[str, DialogueLine]]:
    if not lines:
        return []
    base_names = {
        normalize_label(str(value))
        for value in [meta.get("id"), meta.get("name"), *(meta.get("aliases") or [])]
        if value
    }
    teacher_terms = set((profile.get("teacher_terms") or {}).keys())
    frequent_words = list((profile.get("frequent_words") or {}).keys())
    markers = list(((meta.get("speech") or {}).get("markers") or []))
    scored = [
        DialogueLine(x.character_id, x.text, x.path, x.category,
                     score_line(x, base_names, teacher_terms, frequent_words, markers))
        for x in lines
    ]
    scored.sort(key=lambda x: (-x.score, len(x.text), x.path, x.text))

    predicates = [
        ("선생님 상대", lambda x: x.category == "Favor" and any(t in x.text for t in teacher_terms)),
        ("반응·강조", lambda x: "!" in x.text or "?" in x.text),
        ("반복 어휘", lambda x: any(w in x.text for w in frequent_words[:10])),
        ("이벤트 표본", lambda x: x.category == "Event"),
        ("메인 스토리 표본", lambda x: x.category == "Main"),
    ]
    chosen: list[tuple[str, DialogueLine]] = []
    used_text: set[str] = set()
    used_docs: set[str] = set()

    def take(label: str, predicate) -> None:
        pool = [x for x in scored if x.text not in used_text and predicate(x)]
        if not pool:
            return
        # Prefer source diversity when the score difference is small.
        candidate = next((x for x in pool if x.path not in used_docs), pool[0])
        chosen.append((label, candidate))
        used_text.add(candidate.text)
        used_docs.add(candidate.path)

    neutral_pool = []
    for candidate in lines:
        neutral = daily_line_score(candidate, teacher_terms, base_names)
        if neutral is not None:
            neutral_pool.append((neutral, candidate))
    neutral_pool.sort(key=lambda item: (-item[0], len(item[1].text), item[1].path, item[1].text))
    if neutral_pool:
        candidate = neutral_pool[0][1]
        chosen.append(("저강도 일상", candidate))
        used_text.add(candidate.text)
        used_docs.add(candidate.path)

    for label, predicate in predicates:
        take(label, predicate)
    for candidate in scored:
        if len(chosen) >= 6:
            break
        if candidate.text in used_text:
            continue
        label = f"공식 대사 {len(chosen) + 1}"
        chosen.append((label, candidate))
        used_text.add(candidate.text)
    return chosen[:6]


def speech_measurement(profile: dict) -> list[str]:
    if not profile:
        return []
    openers = list((profile.get("frequent_openers") or {}).keys())[:4]
    endings = list((profile.get("frequent_endings") or {}).keys())[:4]
    teacher = list((profile.get("teacher_terms") or {}).keys())[:2]
    lines: list[str] = []
    if openers:
        rendered = ", ".join(f"`{x}`" for x in openers)
        lines.append(f"- 공식 대사에서 자주 확인되는 발화 시작: {rendered}. 장면에 맞을 때만 사용한다.")
    if endings:
        rendered = ", ".join(f"`{x}`" for x in endings)
        lines.append(f"- 자주 확인되는 문장 끝과 종결 리듬: {rendered}. 빈도표처럼 기계적으로 반복하지 않는다.")
    if teacher:
        rendered = " / ".join(f"`{x}`" for x in teacher)
        lines.append(f"- 공식 대사에서 확인되는 선생 호칭: {rendered}.")
    return lines


def anchor_section(anchors: list[tuple[str, DialogueLine]]) -> list[str]:
    if not anchors:
        return []
    lines = [
        "> 아래 문장은 공식 원문의 말투·관심사·감정 폭을 확인하기 위한 앵커다. 그대로 복창하지 말고 이 리듬으로 새 문장을 만든다.",
        "",
    ]
    for label, item in anchors:
        lines.append(f"- {label}: “{item.text}” — `{item.path}`")
    return lines


def merge_section(target: dict[str, list[str]], title: str, lines: list[str]) -> None:
    lines = clean_lines(lines, speech=(title == "말투"))
    if not lines:
        return
    if title in target and target[title]:
        target[title] += [""] + lines
    else:
        target[title] = lines


def write_card(path: Path, text: str) -> None:
    """Retry transient OneDrive reparse-point write failures."""
    last_error: OSError | None = None
    for attempt in range(6):
        try:
            path.write_text(text, encoding="utf-8", newline="\n")
            return
        except OSError as exc:
            last_error = exc
            path.read_bytes()
            time.sleep(0.2 * (attempt + 1))
    assert last_error is not None
    raise last_error


def normalize_card(
    path: Path,
    profiles: dict,
    dialogue: dict[str, list[DialogueLine]],
    known_names: set[str],
    overrides: dict,
) -> tuple[str, dict]:
    original = path.read_text(encoding="utf-8")
    fm_raw, meta, body = parse_frontmatter(original)
    cid = meta.get("entity_id") or meta.get("id")
    if cid in MANUALLY_REFINED:
        return original, {"status": "manual", "id": meta.get("id")}

    preamble, raw_sections = parse_sections(body)
    sections: dict[str, list[str]] = {}
    extras_order: list[str] = []
    appearance: list[str] = []

    for old_title, raw_lines in raw_sections:
        if old_title in DISCARD_SECTIONS:
            continue
        title = SECTION_ALIASES.get(old_title, old_title)
        if title == "부가 지침":
            cleaned = clean_lines(raw_lines)
            speech_bits = [x for x in cleaned if "말투 지침" in x]
            other_bits = [x for x in cleaned if "말투 지침" not in x and "**무기**" not in x]
            merge_section(sections, "말투", speech_bits)
            merge_section(sections, "배경", other_bits)
            continue
        cleaned = clean_lines(raw_lines, speech=(title == "말투"))
        if title == "행동 원리":
            cleaned, found_appearance, found_speech = split_identity(cleaned, known_names)
            appearance += found_appearance
            merge_section(sections, "말투", found_speech)
        merge_section(sections, title, cleaned)
        if title not in STANDARD_ORDER and title not in extras_order:
            extras_order.append(title)

    # H1 titles in the preamble duplicate frontmatter.  Preserve any actual
    # prose, but discard title-only and blank boilerplate.
    preamble = [x for x in preamble if not re.match(r"^#\s+", x) and x.strip()]
    if preamble:
        merge_section(sections, "배경", preamble)
    if appearance:
        merge_section(sections, "외형", appearance)

    card_id = meta.get("id")
    if not sections.get("성격"):
        merge_section(sections, "성격", (overrides.get("personality") or {}).get(card_id, []))
    if not sections.get("행동 원리"):
        merge_section(sections, "행동 원리", (overrides.get("action") or {}).get(card_id, []))

    profile = profiles.get(cid) or {}
    generated_speech_prefixes = (
        "- 공식 대사에서 자주 확인되는 발화 시작:",
        "- 자주 확인되는 문장 끝과 종결 리듬:",
        "- 공식 대사에서 확인되는 선생 호칭:",
    )
    if sections.get("말투"):
        sections["말투"] = [
            line for line in sections["말투"]
            if not line.strip().startswith(generated_speech_prefixes)
        ]
        sections["말투"] = clean_lines(sections["말투"], speech=True)
    measured = speech_measurement(profile)
    if measured:
        merge_section(sections, "말투", measured)
    anchors = choose_anchors(meta, profile, dialogue.get(cid, []))
    # Always replace a previously generated section, including when a parser
    # correction leaves the card with no valid candidates.
    sections.pop("공식 대사 앵커", None)
    if anchors:
        sections["공식 대사 앵커"] = anchor_section(anchors)

    caution = sections.setdefault("연기 시 주의", [])
    preservation = (
        "- 공식에서 반복되는 기행·집착·욕망·강한 감정과 능력을 현실적인 평균치로 "
        "낮추지 않는다. 과장된 2차 창작 밈만 분리하고 그 바탕이 된 공식 개성은 보존한다."
    )
    no_sample = (
        "- 현재 공식 대사 코퍼스에 이 인물의 발화 표본이 없다. frontmatter의 말버릇과 "
        "본문 설명은 잠정값으로 다루고, 근거 없는 고정 대사나 새로운 기행을 만들어 내지 않는다."
    )
    caution = [line for line in caution if line not in {preservation, no_sample}]
    caution = clean_lines(caution)
    caution += ([""] if caution else []) + [preservation]
    if not anchors:
        caution += ["", no_sample]
    sections["연기 시 주의"] = caution

    # The old relationship prose remains as migration evidence for now, but
    # the runtime authority is made explicit until it is moved into YAML.
    note = "- 구체적인 상호 호칭과 게이트는 `src/25-relations/`의 SSOT를 우선한다."
    relation_body = [line for line in sections.get("관계 운용", []) if line != note]
    relation_body = clean_lines(relation_body)
    sections["관계 운용"] = [note] + ([""] + relation_body if relation_body else [])

    ordered_titles = [x for x in STANDARD_ORDER if sections.get(x)]
    ordered_titles += [x for x in extras_order if sections.get(x) and x not in ordered_titles]
    # Preserve any aliased/merged section that was not encountered in the
    # original extras order.
    ordered_titles += [x for x in sections if sections.get(x) and x not in ordered_titles]

    rendered = ["---", fm_raw.rstrip(), "---", ""]
    for index, title in enumerate(ordered_titles):
        rendered.append(f"## {title}")
        rendered.append("")
        rendered.extend(sections[title])
        if index != len(ordered_titles) - 1:
            rendered.append("")
    text = "\n".join(rendered).rstrip() + "\n"
    report = {
        "status": "changed" if text != original.replace("\r\n", "\n") else "unchanged",
        "id": meta.get("id"),
        "entity_id": cid,
        "anchors": len(anchors),
        "official_lines": profile.get("line_count", 0),
        "placeholder_removed": "TBD (추가 예정)" in original,
    }
    return text, report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="rewrite character cards")
    args = parser.parse_args()

    project = load_project()
    evidence = yaml.safe_load(EVIDENCE.read_text(encoding="utf-8")) or {}
    profiles = evidence.get("characters") or {}
    overrides = yaml.safe_load(OVERRIDES.read_text(encoding="utf-8")) or {}
    dialogue = collect_dialogue(project)
    known_names: set[str] = set()
    for ch in project.characters.values():
        for value in [ch.meta.get("name"), ch.meta.get("name_full"), *(ch.meta.get("aliases") or [])]:
            if isinstance(value, str):
                normalized = re.sub(r"[^0-9A-Za-z가-힣]", "", value).lower()
                if normalized:
                    known_names.add(normalized)

    reports: list[dict] = []
    for path in sorted(CARDS.rglob("*.md")):
        if path.name == "_schema.md":
            continue
        try:
            text, report = normalize_card(path, profiles, dialogue, known_names, overrides)
        except Exception as exc:  # keep the dry run useful across all cards
            reports.append({"status": "error", "path": str(path), "error": str(exc)})
            continue
        report["path"] = path.relative_to(ROOT).as_posix()
        reports.append(report)
        if args.apply and report["status"] == "changed":
            write_card(path, text)

    counts: dict[str, int] = defaultdict(int)
    for item in reports:
        counts[item["status"]] += 1
    print("mode:", "apply" if args.apply else "dry-run")
    print("cards:", len(reports), dict(sorted(counts.items())))
    print("anchors:", sum(x.get("anchors", 0) for x in reports))
    print("placeholders removed:", sum(bool(x.get("placeholder_removed")) for x in reports))
    missing = [x for x in reports if x.get("status") != "manual" and not x.get("anchors")]
    if missing:
        print("without official anchors:")
        for item in missing:
            print(" -", item.get("path"), f"({item.get('official_lines', 0)} lines)")
    errors = [x for x in reports if x.get("status") == "error"]
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
