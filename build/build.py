"""Assemble runtime and project bundles for the BLUE framework.

  python3 build/build.py                 # build every bundle in config.yaml
  python3 build/build.py --bundle NAME
  python3 build/build.py --project       # also emit the full dev bundle

Runtime bundles honour the three axes:
  existence  -> closed gates remove characters, variants and gated facts
  knowledge  -> visibility policy is rendered per fact
  disclosure -> character `## 발설 조건` is carried through untouched
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

from common import (DIST, HEDGED, ROOT, RUNTIME_EXCLUDED, SRC, BuildError,
                    Project, character_available, load_project, load_yaml, open_gates,
                    resolve_character_ids, split_tag)

SPEECH_FORM = {"informal": "반말", "formal": "존댓말", "mixed": "존댓말과 반말"}
REGISTER = {
    "haeyo": ("존댓말은 해요체를 쓴다. ~해요, ~예요, ~인데요, ~죠 형태의 어미를 쓴다.",
              " ~합니다, ~입니다 같은 격식체는 쓰지 않는다."),
    "hapsyo": ("존댓말은 합니다체를 쓴다. ~합니다, ~입니다 형태의 어미를 쓴다.",
               " ~해요, ~예요 같은 부드러운 어미는 쓰지 않는다."),
    "mixed": ("존댓말은 해요체와 합니다체를 함께 쓴다.", ""),
}
# 산출물의 줄바꿈은 OS 가 아니라 빌드가 정한다.
#
# `write_text` 를 그냥 쓰면 파이썬이 개행을 플랫폼 기본값으로 번역한다.
# 윈도우에서 빌드하면 dist 전체가 CRLF 로 뒤집혀, 내용이 한 글자도 바뀌지
# 않아도 178 개 파일이 통째로 diff 에 잡혔다. 실제 변경이 그 안에 묻힌다.
NEWLINE = chr(10)
HEDGE_SECTION = "단정하지 않을 것"
# 카드마다 절 순서가 달라도 runtime 은 같은 순서로 낸다.
#
# `_schema.md` 3.1 이 순서를 정해 두었지만 소스 29 장이 `외형 → 행동 원리` 로
# 어긋나 있었고, 빌드가 소스 순서를 그대로 흘려보내 그 차이가 번들에 남았다.
# 한 번들 안에서 카드마다 뼈대가 다르면 모델이 절 이름으로 정보를 찾는 일관성이
# 떨어진다. 소스 179 장을 손으로 맞추는 대신 출력에서 정렬하면 앞으로 추가될
# 카드도 자동으로 맞는다.
#
# 같은 칸에 이름이 둘인 것은 게임개발부 네 장과 케이가 쓰는 확장 제목이다.
# 역할이 같으므로 같은 자리에 놓는다.
SECTION_ORDER = (
    ("단계 경계", "서사 단계 경계"),
    ("행동 원리", "핵심 정체성"),
    ("외형",),
    ("성격", "욕망과 행동 패턴"),
    ("말투",),
    ("공식 대사 앵커",),
    ("일상 RP 장면 앵커",),
    ("장면별 변화", "장면별 운용"),
    ("변형", "변형 레이어"),
    ("배경", "배경과 능력"),
    ("발설 조건",),
    ("연기 시 주의",),
    ("관련 데이터", "Data Links"),
)
SECTION_RANK = {title: rank
                for rank, group in enumerate(SECTION_ORDER)
                for title in group}


def ordered_sections(order: list) -> list:
    """규정된 순서로, 규정에 없는 제목은 원래 자리를 지키며 뒤에 둔다."""
    unknown = len(SECTION_ORDER)
    return sorted(order, key=lambda t: (SECTION_RANK.get(t, unknown),
                                        order.index(t)))
DYNAMIC_MODULE_HINTS = {
    "seasonal": "사용자가 특정 인물의 현재 복장·형태를 지정하거나 변경할 때",
    "momotalk": "동석하지 않은 인물과 모모톡 메시지를 실제로 주고받을 때",
    "sns": "사용자가 SNS 피드·게시물을 확인하거나 공개 게시물이 장면의 중심일 때",
    "community": "사용자가 익명 게시판을 열람하거나 공개 여론을 확인할 때",
    "schale_work": "샬레 결재·행정 문서 처리가 장면의 중심일 때",
    "kronos_news": "등장인물이 실제 방송을 보거나 사용자가 크로노스 보도를 확인할 때",
}


# ─────────────────────────────────────────────────────────── helpers

def read(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def render_dynamic_modules(available: list[str], active: set[str]) -> str:
    """Render a compact router; module bodies stay out of the core until needed."""
    dynamic = [mod for mod in dict.fromkeys(available)
               if mod not in active and mod in DYNAMIC_MODULE_HINTS]
    if not dynamic:
        return ""
    lines = [
        "## 필요할 때 읽는 모듈",
        "",
        "아래 기능은 상시 활성화하지 않는다. 해당 매체·기능이 실제 장면의 중심이 되거나 "
        "사용자가 `OOC: [모듈: 이름]`으로 요청했을 때, 응답 전에 지정 문서를 읽고 그 장면에만 적용한다.",
        "관계없는 무작위 팝업·사건·퀘스트를 만들기 위해 호출하지 않는다.",
        "",
    ]
    for mod in dynamic:
        lines.append(
            f"- `{mod}` — {DYNAMIC_MODULE_HINTS[mod]}: `src/30-modules/{mod}.md`"
        )
    lines.extend([
        "",
        "모듈을 써도 사용자 조종 금지, 정보 공개 범위, 캐릭터 카드와 현재 상태가 우선한다. "
        "화면·통신 속 인물은 실제로 같은 장소에 있지 않으면 상태창 동석에 넣지 않는다.",
    ])
    return "\n".join(lines)


SKIP_OPEN = "<!-- runtime:skip -->"
SKIP_CLOSE = "<!-- /runtime:skip -->"
IF_RE = re.compile(r"^<!--\s*if:module\s+(!?)([a-z_]+)\s*-->$")
ENDIF = "<!-- endif -->"


def process_doc(text: str, runtime: bool = True, modules: set | None = None) -> str:
    """Prepare a non-character markdown document for a bundle.

    - drops blockquote notes aimed at maintainers
    - drops runtime:skip blocks (framework internals the model needn't see)
    - resolves `<!-- if:module NAME -->` / `<!-- if:module !NAME -->` blocks
      so that turning a module off actually removes its rules everywhere
    - applies the canon tag rules: meta is removed, hedged lines are moved
      into a trailing '단정하지 않을 것' section
    """
    modules = modules if modules is not None else set()
    out: list = []
    hedged: list = []
    skipping = False
    cond_keep: list = []
    in_fence = False
    for line in text.splitlines():
        stripped = line.strip()
        m = IF_RE.match(stripped)
        if m:
            negate, mod = m.group(1) == "!", m.group(2)
            active = mod in modules
            cond_keep.append((not active) if negate else active)
            continue
        if stripped == ENDIF:
            if cond_keep:
                cond_keep.pop()
            continue
        if runtime and cond_keep and not all(cond_keep):
            continue
        if stripped == SKIP_OPEN:
            skipping = True
            continue
        if stripped == SKIP_CLOSE:
            skipping = False
            continue
        if runtime and skipping:
            continue
        # 유지보수 메모로 쓰는 바깥쪽 blockquote만 제거한다. 모듈 UI 예시처럼
        # fenced code 안에서 `> `로 시작하는 마크다운은 실제 출력 형식이므로
        # 보존해야 한다.
        if not in_fence and line.startswith("> "):
            continue
        clean, status, _src = split_tag(line)
        if status is None:
            out.append(line)
            if stripped.startswith("```") or stripped.startswith("~~~"):
                in_fence = not in_fence
            continue
        if runtime and status in RUNTIME_EXCLUDED:
            continue
        if runtime and status in HEDGED:
            hedged.append(clean.strip().lstrip("- ").strip())
            continue
        out.append(clean)
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence

    body = "\n".join(out).strip()
    if hedged:
        body += (f"\n\n## {HEDGE_SECTION}\n\n"
                 + "\n".join(f"- {h}" for h in hedged))
    return body


# kept for readability at call sites
strip_doc_comments = process_doc


def speech_sentences(meta: dict, naming_exc: list, compact: bool = False) -> list:
    sp = meta.get("speech") or {}
    name = meta.get("name", "")
    out = []
    form = SPEECH_FORM.get(sp.get("form"), sp.get("form"))
    to_teacher = SPEECH_FORM.get(sp.get("to_teacher"), sp.get("to_teacher"))
    to_student = SPEECH_FORM.get(sp.get("to_student"), sp.get("to_student"))
    if form:
        # `to_student` 는 오래 렌더링되지 않던 필드다. 그동안 학생에게 반말을
        # 쓴다고 적힌 카드까지 "상대에 따라 형식을 바꾸지 않는다"를 달고 나갔다.
        exceptions = []
        if to_teacher and to_teacher != form:
            exceptions.append(f"선생에게는 {to_teacher}")
        if to_student and to_student != form:
            exceptions.append(f"학생에게는 {to_student}")
        if exceptions:
            out.append(f"평소 {form}을 쓰고, " + ", ".join(exceptions) + "을 쓴다.")
        else:
            out.append(f"{form}을 쓴다. 상대에 따라 형식을 바꾸지 않는다.")
    reg = REGISTER.get(sp.get("register"))
    if reg:
        note = sp.get("register_note")
        # 배타절과 노트를 함께 적으면 카드가 자기 말을 뒤집는다. 코노카 카드는
        # "해요체는 쓰지 않는다" 뒤에 "해요체가 섞인다"를 붙이고 있었다.
        # 노트가 더 구체적인 진술이므로 노트가 있으면 배타절을 버린다.
        out.append(f"{reg[0]} {note}" if note else reg[0] + reg[1])
    term = sp.get("teacher_term")
    if term:
        out.append(f'선생을 "{term}"이라고 부른다.')
    if sp.get("self_ref"):
        self_ref = str(sp["self_ref"])
        line = f'자신을 "{self_ref}"{quote_particle(self_ref)} 지칭한다.'
        if sp.get("self_ref_performative"):
            line += (f' 능청을 떨 때만 "{sp["self_ref_performative"]}"라고 부르며, '
                     "이것은 연기이지 평소의 1인칭이 아니다.")
        out.append(line)
    if sp.get("third_person_self"):
        out.append("자기 자신을 3인칭으로 부른다.")
    for exc in naming_exc:
        if exc.get("subject") == meta.get("id") and exc.get("target") == "teacher":
            note = exc.get("note")
            if note:
                out.append(note)
    markers = sp.get("markers") or []
    if markers:
        marker_text = ", ".join(f'"{m}"' for m in markers)
        if compact:
            out.append(f"말버릇(가끔만): {marker_text}. 매 문장에 반복하지 않는다.")
        else:
            out.append("말버릇 " + marker_text +
                       " 를 **가끔** 쓴다. 말버릇은 인물을 식별하는 표지이지 "
                       "매 문장에 붙이는 접미사가 아니다. 매 발화에 넣으면 패러디가 된다.")
    if meta.get("weapon"):
        out.append(f"무기는 {meta['weapon']}.")
    return out


def gate_active(row: dict, opened: set) -> bool:
    """Return whether a gated relation or naming rule is active."""
    gate = row.get("gate")
    until_gate = row.get("until_gate")
    return (not gate or gate in opened) and (not until_gate or until_gate not in opened)


def topic_particle(text: str) -> str:
    """Return the Korean topic particle matching the final syllable."""
    if text:
        last = text[-1]
        if "가" <= last <= "힣":
            return "은" if (ord(last) - ord("가")) % 28 else "는"
    return "는"


def quote_particle(text: str) -> str:
    """Return 이라고/라고 after a quoted Korean self-reference."""
    if text:
        last = text[-1]
        if "가" <= last <= "힣":
            return "이라고" if (ord(last) - ord("가")) % 28 else "라고"
    return "라고"


# 긴 것부터 맞춰야 한다. `님` 이 먼저 걸리면 `루미회장님` 의 어간이
# `루미회장` 이 되어 이름과 맞지 않고, 붙은 채로 카드에 나간다.
ADDRESS_SUFFIX = tuple(sorted(
    ("선생님", "위원장님", "회장님", "부장님", "단장님", "교관님",
     "선배님", "문주님", "선배", "위원장", "부장", "회장", "단장",
     "교관", "문주", "언니", "누나", "오빠",
     "씨", "님", "양", "쨩", "공", "군"),
    key=len, reverse=True))


def space_address(term: str, target_names: set) -> str:
    """이름과 호칭 접미어 사이를 띄운다.

    접미어로 끝난다고 무조건 쪼개면 직함 합성어가 깨진다. `선도부장` 은
    이름 + `부장` 이 아니라 선도부의 장이고, `부부장`, `학생회장` 도 같다.
    그래서 접미어를 뗀 앞부분이 실제로 그 인물의 이름일 때만 띄운다.
    """
    if not term:
        return term
    for suf in ADDRESS_SUFFIX:
        if not term.endswith(suf) or len(term) <= len(suf):
            continue
        stem = term[: -len(suf)]
        if stem.endswith(" "):
            return term                 # 이미 띄어 놓았다
        if stem not in target_names:
            continue                    # 직함 합성어다
        return f"{stem} {suf}"
    return term


def naming_lines(cid: str, project: Project, present: set, opened: set,
                 compact: bool = False) -> list:
    """이 인물이 다른 인물을 부르는 방식. 학년 규칙으로 도출되는 것은 제외한다."""
    # 자동 생성 관측표를 먼저 합치고, 학원별 수동 SSOT가 같은 대상을
    # 덮어쓰게 한다. 예전처럼 파일별 문장을 그대로 출력하면 같은 호칭이
    # 두세 번 반복되고, 정제된 띄어쓰기보다 생성표의 정규화값이 함께 샌다.
    sources = sorted(
        project.relations.values(),
        key=lambda data: 0 if data.get("generated_from") else 1,
    )
    merged: dict[str, tuple[str, str | None, bool]] = {}
    for data in sources:
        generated = bool(data.get("generated_from"))
        for row in data.get("naming_between") or []:
            if row.get("subject") != cid:
                continue
            if not gate_active(row, opened):
                continue
            for target, term in (row.get("forms") or {}).items():
                # The teacher's address belongs to frontmatter `speech`, which
                # `speech_sentences` already renders and validate checks against
                # the corpus. Emitting it here too printed the same term twice
                # in one card. Conditions on when it changes live in
                # `naming_exceptions`, whose note is rendered without repeating
                # the term.
                if target in ("sensei", "teacher"):
                    continue
                if present and target not in present:
                    continue
                merged[target] = (term, row.get("note"), generated)
    if not merged:
        return []

    body_parts = []
    for target, (term, _note, _generated) in merged.items():
        target_name = project.subject_name(target)
        target_meta = (project.characters.get(target).meta
                       if project.characters.get(target) else {})
        names = {target_meta.get("name"), target_meta.get("name_full"), target_name}
        for alias in target_meta.get("aliases") or []:
            names.add(alias)
            names.update(alias.split())
        for whole in list(names):
            if whole:
                names.update(whole.split())
        names.discard(None)
        body_parts.append(
            f'{target_name}{topic_particle(target_name)} "{space_address(term, names)}"')
    body = ", ".join(body_parts)
    line = f"다음 인물은 이렇게 부른다 — {body}."
    notes = []
    for _term, note, generated in merged.values():
        # 관측 횟수와 데이터 출처는 검수용 정보다. 수동으로 정제한
        # 문맥 메모만 RP 카드에 남긴다.
        if note and not generated and note not in notes:
            notes.append(note)
    if notes and not compact:
        line += " " + " ".join(notes)
    return [line]


def register_lines(cid: str, project: Project, present: set, opened: set) -> list:
    """이 인물이 특정 상대에게만 다르게 쓰는 말투.

    `speech.to_student` 은 학생 전체에 값 하나여서 장면에서 필요한 것을 담지
    못한다. 호시노는 후배에게 반말을 쓰지만 유메에게는 존댓말이고, 노도카는
    반대로 대부분에게 존댓말이면서 시구레에게만 반말이다. 기본값과 어긋나는
    상대만 `src/25-relations/`의 `register_between` 에 적혀 있다.
    """
    merged: dict[str, str] = {}
    for data in project.relations.values():
        for row in data.get("register_between") or []:
            if row.get("subject") != cid or not gate_active(row, opened):
                continue
            for target, level in (row.get("forms") or {}).items():
                if target in ("sensei", "teacher"):
                    continue
                if present and target not in present:
                    continue
                merged[target] = level
    if not merged:
        return []
    out = []
    for level in ("존댓말", "반말"):
        names = [project.subject_name(t) for t, lv in merged.items() if lv == level]
        if names:
            out.append(f"{', '.join(names)}에게는 {level}을 쓴다.")
    return out


COMPACT_DROP_LINES = {
    "- 첫 만남, 초기 불신, 해결된 갈등과 성장 전 행동은 이미 지나간 일이다. 회상이 아니라면 그 단계로 되돌아가지 않는다. 성장 뒤에도 원래의 말투, 욕망, 기행, 약점과 강한 개성은 그대로 유지한다.",
    "- 다른 복장을 하고 있어도 그동안의 성장과 관계 변화는 유지한다. 복장과 장비는 현재 장면에 맞춘다.",
    "- 구체적인 상호 호칭과 게이트는 `src/25-relations/`의 SSOT를 우선한다.",
    "- 기행·집착·욕망·강한 감정과 능력을 현실적인 평균치로 낮추지 않는다.",
}


def compact_runtime_body(title: str, rows: list[str]) -> list[str]:
    """Remove maintenance citations and repeated guidance from runtime cards.

    The detailed source card remains untouched. Runtime cards keep character
    facts, voice examples and scene anchors, but shared instructions live once
    in the core instead of being copied into every character file.
    """
    out: list[str] = []
    for row in rows:
        stripped = row.strip()
        if stripped in COMPACT_DROP_LINES:
            continue
        if stripped.startswith("- 출처:"):
            continue
        if "src/25-relations/" in stripped:
            continue
        if stripped.startswith((
            "> 아래 문장은 공식 원문의",
            "> 아래는 공식 일상 장면",
            "> 아래 장면은 반응 순서",
            "> 새 RP에서는 현재 장소",
        )):
            continue
        if title == "공식 대사 앵커":
            row = re.sub(r"\s+—\s+`[^`]+`\s*$", "", row)
            row = re.sub(r"\s+—\s+공식 인게임 보이스.*$", "", row)
        out.append(row)

    while out and not out[0].strip():
        out.pop(0)
    while out and not out[-1].strip():
        out.pop()
    return out


VARIANT_LABELS = {
    "christmas": "크리스마스",
    "swimsuit": "수영복",
    "new_year": "새해",
    "hot_spring": "온천",
    "dress": "드레스",
    "maid": "메이드",
    "band": "밴드",
    "gymsuit": "체육복",
    "pajama": "파자마",
    "qipao": "치파오",
    "idol": "아이돌",
    "bunny": "바니걸",
    "school_uniform": "교복",
    "armed": "무장",
    "alt": "라이딩",
    "key": "케이",
    "magical": "마법소녀",
    "casual": "일상복",
    "first_year": "1학년",
    "second_year": "2학년",
    "young": "어린 시절",
    "pre_alliance": "합류 전",
}


def is_variant_suffix(rest: str) -> bool:
    """What the corpus appends to a speaker label when tagging a costume.

    A space or bracket (`아이리 밴드`, `키쿄(수영복)`), the `ND` marker
    (`나구사ND`), or a digit. Anything else means the longer label is a
    different character, not the same one in different clothes.
    """
    if not rest:
        return False
    return (rest[0].isspace() or rest[0] in "(（[" or rest[0].isdigit()
            or rest.startswith("ND"))


def speaker_aliases(project):
    """Every label a character can appear under, mapped to their card name.

    Aliases matter here, not just names: the corpus writes 시로코*테러 as
    `시로코 테러`, and matching on names alone would strip that to
    `시로코` — merging two separate characters into one.
    """
    out = {}
    for ch in project.characters.values():
        name = str(ch.meta.get("name") or "")
        if not name:
            continue
        out[name] = name
        for alias in ch.meta.get("aliases") or []:
            out.setdefault(str(alias), name)
    return out


def base_speaker(label, aliases):
    """`아이리 밴드` and `나구사ND` are the same student as `아이리`/`나구사`.

    Scene anchors quote the corpus verbatim and the corpus tags the costume
    onto the speaker label. Left alone one character reads as several, and the
    costume looks like the thing that unlocks the personality — the opposite
    of what the growth line above the anchors says. The longest matching label
    wins so a genuinely separate character is not absorbed by a shorter name.
    """
    if label in aliases:
        return aliases[label]
    for key in sorted(aliases, key=len, reverse=True):
        rest = label[len(key):]
        if label.startswith(key) and is_variant_suffix(rest):
            return aliases[key]
    return label


def unify_scene_speakers(line, aliases):
    m = re.match(r"^(>\s*)([^:\n]{1,24}):(.*)$", line, re.S)
    if not m:
        return line
    # 코퍼스에서 옮겨 온 줄에는 후행 공백이 섞여 있다. 인용의 뜻과 무관하고
    # 산출물에 그대로 남으면 diff 위생만 나빠진다.
    return (f"{m.group(1)}{base_speaker(m.group(2).strip(), aliases)}:"
            f"{m.group(3)}".rstrip())


def drop_variant_prefix(line, labels):
    """`밴드·숨은 고집` becomes `숨은 고집`.

    The label says what kind of moment the quote is. Prefixing it with a
    costume turns it into a condition, so the model saves the stubbornness for
    scenes where she happens to be dressed for the band.
    """
    m = re.match(r"^(- )([^:·・]{1,12})[·・]\s*(.+)$", line, re.S)
    if m and m.group(2).strip() in labels:
        return f"{m.group(1)}{m.group(3)}"
    return line


def resolved_character_variants(ch, opened: set) -> list[tuple[str, dict]]:
    """Return substantive, non-historical variants in source order.

    Variants describe characterization milestones, not the clothes currently worn.
    Flashback forms and pre-alliance phases therefore never replace the present-day
    personality even if their reference material remains bundled.
    """
    candidates: list[tuple[str, dict]] = []
    for key, raw in (ch.meta.get("variants") or {}).items():
        data = raw or {}
        if not gate_active(data, opened):
            continue
        condition = str(data.get("condition") or "")
        historical = (
            "회상" in condition
            or "합류 전" in condition
            or str(key).startswith("pre_")
        )
        if historical:
            continue
        candidates.append((str(key), data))
    return candidates


def post_story_character_lines(ch, project: Project, opened: set,
                               compact: bool = False) -> list[str]:
    """Render the fixed present-day characterization for post-story bundles."""
    manifest = project.story_completion or {}
    if manifest.get("mode") != "all_local_official_corpus_completed":
        return []

    memories = (project.relationship_memories.get("characters") or {})
    memory = memories.get(ch.id) or {}
    relation_state = memory.get("campaign_relation")
    if relation_state == "not_applicable_deceased":
        return [
            "**현재 상태**" if compact else
            "**현재 연기 기준 — 공식 스토리 전편 완료 후**",
            "",
            "- 현재는 사망 상태다. 회상이나 기록이 아닌 현재 장면에 직접 등장시키지 않는다.",
            "- 생전의 모습은 이 카드에 적힌 범위에서만 회상하고, 살아남은 현재로 바꾸지 않는다.",
        ]

    lines = ["**현재 상태**" if compact else
             "**현재 연기 기준 — 공식 스토리 전편 완료 후**", ""]
    if not compact:
        lines.append(
            "- 첫 만남, 초기 불신, 해결된 갈등과 성장 전 행동은 이미 지나간 일이다. "
            "회상이 아니라면 그 단계로 되돌아가지 않는다. 성장 뒤에도 원래의 말투, 욕망, 기행, "
            "약점과 강한 개성은 그대로 유지한다."
        )

    resolved_variants = resolved_character_variants(ch, opened)
    if resolved_variants:
        variant_key, variant = resolved_variants[-1]
        label = VARIANT_LABELS.get(variant_key, variant_key)
        sequence = " → ".join(
            ["통상"] + [VARIANT_LABELS.get(key, key) for key, _data in resolved_variants]
        )
        # 성장은 단계마다 쌓인다. 마지막 단계의 delta만 여기에 싣고 중간 단계를
        # 복장 목록에 남기면, 호시노의 수영복 인연에서 얻은 변화가 `수영복 착용
        # 시`라는 조건 뒤에 붙어 그 옷을 입어야 발휘되는 성격처럼 읽힌다.
        # 완료된 비회상 단계의 delta는 순서대로 전부 현재 상태에 눕힌다.
        steps = [(VARIANT_LABELS.get(key, key),
                  " ".join(str((data or {}).get("persona_delta") or "").split()))
                 for key, data in resolved_variants]
        deltas = [(name, text) for name, text in steps if text]
        if compact:
            growth = f"- 성장: {sequence}. 복장과 무관하게 {label}까지의 내면·관계를 유지한다."
            lines.append(growth)
            for name, text in deltas:
                lines.append(f"- {name} 단계에서 얻은 변화: {text}"
                             if len(deltas) > 1 else f"- 현재의 변화: {text}")
        else:
            lines.append(
                f"- 성장 경로: {sequence}. 현재 성격과 관계는 {label} 시점까지의 "
                "변화를 모두 이어받는다."
            )
            for name, text in deltas:
                lines.append(f"- {name} 단계에서 얻은 변화: {text}"
                             if len(deltas) > 1 else f"- 현재의 변화: {text}")
            if not deltas:
                lines.append(
                    f"- {label} 시점의 변화는 아래 대사와 카드에 적힌 범위만 "
                    "반영한다. 적혀 있지 않은 변화는 임의로 만들지 않는다."
                )
            lines.append(
                "- 다른 복장을 하고 있어도 그동안의 성장과 관계 변화는 유지한다. "
                "복장과 장비는 현재 장면에 맞춘다."
            )

    # The teacher relation has exactly one home. `teacher_relation.current` is
    # the migrated form; `relation_delta` is the pre-migration field and stays
    # readable until every character is moved over. The address term lives in
    # frontmatter `speech`, and what the character must not do lives in
    # `## 연기 시 주의` — neither is repeated here.
    #
    # `campaign_relation` records how the favour-story index was built, not
    # whether a relationship exists. Gating the text on it hid the written
    # relation for characters whose bond comes from the main story instead of a
    # favour route. The deceased case already returned above, so anyone still
    # here gets whatever was actually written for them.
    teacher_relation = memory.get("teacher_relation") or {}
    delta = str(teacher_relation.get("current")
                or memory.get("relation_delta") or "").strip()
    behavior = " ".join(str(teacher_relation.get("behavior") or "").split())
    # 실종·기록 속 인물은 선생과 마주친 적이 없다. 아야메 카드는 만난 적 없는
    # 상대를 두고 `선생과의 현재 관계`를 적고 있었다. 관계를 지우기만 하면
    # 모델이 빈자리를 채우므로, 아래의 "적힌 범위만" 안내로 떨어뜨린다.
    if (ch.meta.get("availability") or {}).get("default") == "mentioned_only":
        delta = behavior = ""
        relation_state = None
    # 교제·고백이 미확정이라는 안내는 카드에 붙이지 않는다. core 의 로맨스 절이
    # 이미 세 번 말하고 있고 core 는 매 턴 읽히는데, 카드 163장에 같은 문장을
    # 한 번씩 더 넣어 봐야 164회 반복될 뿐이다.
    if delta:
        lines.append("- 선생과의 현재 관계: " + " ".join(delta.split()))
        if behavior:
            lines.append(f"- 선생 앞에서의 태도: {behavior}")
    elif relation_state == "all_published_at_cutoff_completed":
        lines.append("- 선생과의 현재 관계: 처음 만나는 사이는 아니다. "
                     "이 카드에 적힌 친밀감과 신뢰를 유지한다.")
    else:
        lines.append(
            "- 선생과의 관계는 이 카드에 적힌 범위만 사용한다. "
            "적혀 있지 않은 개인적인 추억이나 연애 관계는 만들지 않는다."
        )

    titles = memory.get("story_titles") or []
    if titles and not compact:
        shown = ", ".join(f"「{title}」" for title in titles)
        lines += [
            f"- 이미 함께 겪은 공식 개인 이야기: {shown}",
            "- 제목만으로 세부 장면을 추측하지 않는다. 정확한 회상이 필요하면 해당 공식 대사 원문을 먼저 확인한다.",
        ]
    return lines


def render_character(ch, project: Project, opened: set, form: str,
                     runtime: bool, modules: set | None = None,
                     present: set | None = None,
                     detail: str = "full") -> str:
    compact = runtime and detail == "compact"
    images_on = (modules is None) or ("imagecode" in modules)
    meta = ch.meta
    naming_exc = []
    for data in project.relations.values():
        naming_exc += data.get("naming_exceptions") or []

    code = meta.get("media_code")
    active_var = ((meta.get("variants") or {}).get(form) or {}) if form and form != "base" else {}
    active_var_gate = active_var.get("gate")
    active_form_allowed = bool(active_var) and (not active_var_gate or active_var_gate in opened)
    if active_form_allowed:
        code = active_var.get("media_code", code)

    name = str(meta.get("name") or ch.id)
    name_full = str(meta.get("name_full") or "").strip()
    heading = f"### {name}"
    if name_full and name_full != name:
        heading += f" ({name_full})"
    head = [heading]
    bits = []
    academy = meta.get("academy")
    if academy:
        bits.append(project.academy_name(academy))
    if meta.get("club"):
        # 두 동아리에 함께 걸친 학생이 있다. 코하루는 성적 때문에 보충수업부에
        # 배정되었지만 스스로를 정의실현부라고 말하고 공식 대사에서도 그 이름으로
        # 불린다. 한쪽만 적으면 다른 쪽 소속이 카드에서 사라진다.
        names = [project.club_name(academy, str(meta["club"]))]
        if meta.get("club_secondary"):
            names.append(project.club_name(academy, str(meta["club_secondary"])))
        bits.append("·".join(names))
    if meta.get("grade"):
        grade = meta["grade"]
        bits.append("초등부" if grade == "elementary" else f"{grade}학년")
    if bits:
        head.append(" / ".join(bits))
    # aliases는 검색·화자 식별용 내부 데이터다. RP에 실제로 쓰는 이명은
    # epithets에 명시된 것만 노출해 영문 검색명이나 성씨가 별칭으로 새지 않게 한다.
    epithets = []
    for epithet in meta.get("epithets") or []:
        epithet = str(epithet).strip()
        if epithet and epithet not in epithets:
            epithets.append(epithet)
    if epithets:
        head.append("이명: " + ", ".join(epithets))
    if code and images_on:
        head.append(f"이미지 코드: `{code}`")
    av = (meta.get("availability") or {}).get("default", "available")
    if av == "mentioned_only":
        head.append("**직접 등장시키지 않는다.** 다른 인물의 회상과 대사 안에서만 존재한다.")

    # 존재 양식. 몸이 없는 인물을 실체처럼 연출하면 세계 규칙이 깨진다.
    emb = meta.get("embodiment") or {}
    if emb.get("kind") == "virtual":
        host = emb.get("host") or "표시 장치"
        head.append(f"**현실의 육체가 없다.** {host}의 표시 장치와 내부 가상공간에만 나타난다. "
                    "가상공간 안의 몸짓과 소품은 묘사할 수 있지만, 현실의 물건이나 사람을 직접 만지지 않는다.")

    tier = meta.get("card_tier", "full")
    if tier == "baseline":
        head.append("**기본 카드다.** 말투 계약과 공식 대사 앵커의 범위 안에서 "
                    "조연으로 다룬다. 긴 장면의 중심에 두거나 새로운 과거를 부여하지 않는다.")

    lines = [head[0], ""]
    lines += [f"- {b}" for b in head[1:]]

    sp = speech_sentences(meta, naming_exc, compact=compact)
    sp += naming_lines(ch.id, project, present or set(), opened,
                       compact=compact)
    reg = register_lines(ch.id, project, present or set(), opened)
    if reg:
        # 짝별 예외가 있으면 불변을 주장할 수 없다. 시즈코 카드가
        # `상대에 따라 형식을 바꾸지 않는다` 뒤에 곧바로 `우미카에게는 반말`을
        # 달고 나갔다.
        sp = [s.replace(" 상대에 따라 형식을 바꾸지 않는다.", "") for s in sp]
    sp += reg
    if sp:
        lines += ["", "**말투 규칙**"] + [f"- {s}" for s in sp]

    post_story = post_story_character_lines(
        ch, project, opened, compact=compact
    ) if runtime else []
    if post_story:
        lines += [""] + post_story
    post_story_mode = (
        runtime
        and (project.story_completion or {}).get("mode")
        == "all_local_official_corpus_completed"
    )
    resolved_variant_keys = [
        key for key, _data in resolved_character_variants(ch, opened)
    ] if post_story_mode else []
    final_resolved_key = resolved_variant_keys[-1] if resolved_variant_keys else None

    hedged: list = []
    variant_bodies: dict[str, list[str]] = {}
    # compact는 의미 있는 RP 섹션을 유지하되 유지보수 경로, 공통 안내문,
    # 비활성 형태의 상세 전문은 싣지 않는다. 새 섹션은 내용이 있으면 자동으로
    # 전달되므로 `배경과 능력`, `단계 경계` 같은 확장 제목도 보존된다.
    # 티어로 섹션을 잘라내지 않는다. 런타임 진입점과 core 는 이름만 언급될 때
    # 카드를 읽지 않는다고 지시하므로, 잘 안 쓰는 인물의 카드가 커도 턴 비용은
    # 0이다. 반대로 그 인물이 실제로 등장하면 잘라낸 장면 앵커와 배경이 바로
    # 그때 필요한 것들이다. 디스크 총량을 줄이려다 등장했을 때의 품질만 낮췄다.
    compact_excluded_sections = {"관련 데이터", "Data Links"}
    for title in ordered_sections(ch.order):
        if title == "변형":
            # 현재 형태의 상세만 활성화한다. compact 런타임에서는 비활성 형태의
            # 결과를 frontmatter의 persona_delta로만 보존한다.
            collecting_key = None
            for raw in ch.sections[title]:
                if raw.startswith("### "):
                    variant_key = raw[4:].split("—", 1)[0].strip()
                    var = (meta.get("variants") or {}).get(variant_key) or {}
                    gate = var.get("gate")
                    collecting_key = variant_key if (not gate or gate in opened) else None
                    if collecting_key:
                        variant_bodies.setdefault(collecting_key, [])
                    continue
                if not collecting_key:
                    continue
                clean, status, _src = split_tag(raw)
                if status is None:
                    variant_bodies[collecting_key].append(raw)
                elif not (runtime and status in RUNTIME_EXCLUDED):
                    if runtime and status in HEDGED:
                        hedged.append(clean.strip())
                    else:
                        variant_bodies[collecting_key].append(clean)
            continue
        if detail == "compact" and title in compact_excluded_sections:
            continue
        body = []
        for raw in ch.sections[title]:
            clean, status, _src = split_tag(raw)
            if status is None:
                body.append(raw)
                continue
            if runtime and status in RUNTIME_EXCLUDED:
                continue
            if runtime and status in HEDGED:
                hedged.append(clean.strip())
                continue
            body.append(clean)
        # 한 인물이 여러 인물로 읽히지 않게 한다. 앵커 라벨의 복장 접두어와
        # 장면 인용의 복장 접미 화자명은 원문 표기일 뿐, 성격이 그 복장에서만
        # 나온다는 뜻이 아니다.
        if title == "공식 대사 앵커":
            variant_names = {"통상"} | {
                VARIANT_LABELS.get(str(k), str(k))
                for k in (meta.get("variants") or {})
            }
            # 카드가 쓰는 표기가 VARIANT_LABELS 와 다를 수 있다. 세나의 `casual`
            # 은 카드에서 `사복`이고, 그 표기로만 앵커 라벨에 붙어 있었다.
            variant_names |= {
                raw[4:].split("—", 1)[1].strip()
                for raw in ch.sections.get("변형", [])
                if raw.startswith("### ") and "—" in raw
            }
            body = [drop_variant_prefix(b, variant_names) for b in body]
        elif title == "일상 RP 장면 앵커":
            body = [unify_scene_speakers(b, speaker_aliases(project))
                    for b in body]
        if compact:
            body = compact_runtime_body(title, body)
        text = "\n".join(body).strip()
        if runtime and title == "발설 조건":
            text = resolve_ids(text, project, opened)
        if text:
            lines += ["", f"**{title}**", "", text]

    # variants: drop the ones whose gate is still closed
    var_lines = []
    for key, var in (meta.get("variants") or {}).items():
        # 전편 완료 번들은 현재 인격에 누적되는 비역사적 변형만 노출한다.
        # 회상·어린 시절·합류 전 상태는 소스 근거로 남겨도 RP 카드에 다시
        # 활성 상태처럼 보이면 안 된다.
        if post_story_mode and str(key) not in resolved_variant_keys:
            continue
        gate = (var or {}).get("gate")
        if gate and gate not in opened:
            continue
        desc = (var or {}).get("condition") or ""
        delta = (var or {}).get("persona_delta")
        label = VARIANT_LABELS.get(str(key), str(key))
        entry = (f"- `{var.get('media_code')}` {label}" if images_on
                 else f"- {label}")
        if desc:
            entry += f" — {desc}"
        # 전편 완료 번들에서 persona_delta 는 전부 `현재 상태`가 가진다. 단계
        # 하나라도 복장 라벨 뒤에 붙이면 그 옷을 입어야 발휘되는 성격으로 읽힌다.
        if delta and not post_story_mode:
            entry += f" / {delta}"
        var_lines.append(entry)
    if var_lines:
        # 전편 완료 번들에서 남은 변형은 복장일 뿐이다. 제목과 안내문이
        # 그것을 말하지 않으면 모델은 목록을 인격 스위치로 읽는다.
        if post_story_mode:
            lines += ["", "**다른 복장**", "",
                      "> 아래는 겉모습 목록이다. 사용자가 지정할 때만 옷차림과 "
                      "눈에 보이는 장비를 바꿔 묘사한다. 성장·성격·관계·기억은 "
                      "위의 현재 상태를 그대로 유지하며 어떤 옷을 입고 있어도 "
                      "달라지지 않는다. 복장이 할 수 있는 일을 제한하지도 않는다 "
                      "— 평상복으로 그 활동을 할 수도, 그 복장으로 평범한 하루를 "
                      "보낼 수도 있다.", ""] + var_lines
        else:
            lines += ["", "**변형**", ""] + var_lines
        active_variant_rows = variant_bodies.get(form) or []
        if compact:
            active_variant_rows = compact_runtime_body("변형", active_variant_rows)
        active_variant_text = "\n".join(active_variant_rows).strip()
        if active_variant_text:
            active_label = VARIANT_LABELS.get(str(form), str(form))
            lines += ["", f"***현재 변형 상세: {active_label}***", "", active_variant_text]
        for key, body in variant_bodies.items():
            if active_form_allowed and key == form:
                continue
            # The compact card already carries every completed form's short
            # persona_delta above. Full inactive-form prose is source/reference
            # material and is loaded only when that form becomes active.
            if compact:
                continue
            inactive_text = "\n".join(body).strip()
            if not inactive_text:
                continue
            if key in resolved_variant_keys:
                status = (
                    "현재 외형 비활성·최종 심리 활성"
                    if key == final_resolved_key
                    else "현재 외형 비활성·성장 결과 누적"
                )
                guidance = (
                    "> 이 변형의 복장·장비와 상황 전용 행동은 현재 형태가 명시될 때만 적용한다. "
                    "그러나 공식 이야기에서 형성된 내면·성격·관계 변화는 현재에도 누적되어 있으며, "
                    "뒤 이격과 충돌하면 더 나중의 변화를 우선한다."
                )
            else:
                status = "현재 비활성"
                guidance = "> 현재 장면의 형태가 이 변형으로 명시되기 전에는 아래 차이를 적용하지 않는다."
            lines += [
                "",
                f"***변형 상세 참고: {VARIANT_LABELS.get(str(key), str(key))} ({status})***",
                "",
                guidance,
                "",
                inactive_text,
            ]

    if hedged:
        lines += ["", f"**{HEDGE_SECTION}**", ""] + [f"- {h}" for h in hedged]

    # relations are generated here, never authored in the source file
    rel_lines = []
    for data in project.relations.values():
        for rel in data.get("relations") or []:
            if not gate_active(rel, opened):
                continue
            pair = rel.get("between") or []
            if ch.id not in pair:
                continue
            other = [x for x in pair if x != ch.id]
            if present and other and other[0] not in present:
                continue
            other_ch = project.characters.get(other[0]) if other else None
            other_name = other_ch.meta.get("name") if other_ch else (other[0] if other else "?")
            line = f"- {other_name}: {rel.get('summary', '')}"
            detail_text = " ".join(str(rel.get("detail") or "").split())
            if detail_text and not compact:
                line += f" 상세: {detail_text}"
            rel_lines.append(line)
    if rel_lines:
        lines += ["", "**관계**", ""] + rel_lines

    # Stances are one-directional and render only into the subject's card.
    # `relations` above is symmetric: one summary is written into both cards,
    # so a sentence phrased from one side would show up as the other person's
    # self-description. Anything viewpoint-bound belongs here instead, which
    # makes the split structural rather than a naming convention.
    stance_lines = []
    for data in project.relations.values():
        for stance in data.get("stances") or []:
            if stance.get("subject") != ch.id or not gate_active(stance, opened):
                continue
            text = " ".join(str(stance.get("text") or "").split())
            if not text:
                continue
            target = stance.get("toward_character")
            if target:
                if present and target not in present:
                    continue
                label = project.subject_name(target)
            else:
                group = str(stance.get("toward_group") or "")
                if not group:
                    continue
                label = project.club_name(
                    str(stance.get("group_academy") or meta.get("academy") or ""),
                    group,
                )
            stance_lines.append(f"- {label}: {text}")
    if stance_lines:
        lines += ["", "**대인 태도**", ""] + stance_lines

    # 학생 간 호칭 예외도 relations가 단일 출처다. 기존 구현은 teacher 예외의
    # note만 말투 규칙에 반영하고 학생→학생 term은 버리고 있었기 때문에,
    # 실제 runtime에서 예외 호칭이 적용되지 않았다.
    address_lines = []
    for exc in naming_exc:
        if exc.get("subject") != ch.id or exc.get("target") == "teacher":
            continue
        target = project.characters.get(exc.get("target"))
        if not target:
            continue
        target_name = target.meta.get("name", exc.get("target"))
        line = f'- {target_name} 호칭: "{exc.get("term")}".'
        if exc.get("note"):
            line += f" {exc['note']}"
        address_lines.append(line)
    if address_lines:
        lines += ["", "**호칭 예외**", ""] + address_lines

    return "\n".join(lines).strip()


def render_completion_context(state: dict, project: Project,
                              cast_ids: list[str]) -> str:
    """Render post-story history without copying plot summaries into every card."""
    continuity = state.get("continuity") or {}
    parts: list[str] = []

    completion = project.story_completion or {}
    if completion.get("mode") == "all_local_official_corpus_completed":
        labels = [
            str(item.get("label") or key)
            for key, item in (completion.get("categories") or {}).items()
            if (item or {}).get("completion") == "all_present_and_future_files"
        ]
        scope = "·".join(labels) or "공식 이야기"
        rows = [
            "## 현재 시간대",
            "",
            f"{scope}에서 일어난 사건은 모두 현재보다 앞선 일이다.",
            "등장인물은 그 사건에서 생긴 성장, 화해, 합류와 관계 변화를 이어 간다. "
            "해결된 갈등이나 첫 만남을 현재 장면에서 다시 시작하지 않는다.",
            "각 인물은 자신이 직접 겪었거나 다른 인물에게 전해 들은 일만 안다. "
            "선생과 다른 학생 사이의 개인적인 일은 당사자 밖으로 저절로 공유되지 않는다.",
            "사망·실종·봉인과 같은 결과도 현재 상태에 그대로 반영한다.",
        ]
        parts.append("\n".join(rows))

    manifest_ref = continuity.get("main_story_manifest")
    if manifest_ref:
        data = load_yaml(ROOT / manifest_ref)
        rows = [
            "## 완료된 메인 스토리",
            "",
            "아래 사건은 모두 과거의 공유 역사다. 현재 상황과 관련될 때만 자연스럽게 회상하고, "
            "일상 장면에서 줄거리를 반복해 설명하지 않는다.",
        ]
        for item in data.get("entries") or []:
            suffix = item.get("coverage") or "완료"
            rows.append(f"- {item.get('label')}: {suffix}")
        parts.append("\n".join(rows))
    if continuity.get("relationship_memory_ref"):
        parts.append("\n".join([
            "## 선생과 각 학생의 인연",
            "",
            "공식 인연 이야기는 해당 학생과 선생이 이미 함께 겪은 개인적인 시간이다. "
            "그 친밀감은 이어지지만 교제나 고백이 일괄 성립한 것은 아니다.",
            "완료된 이야기의 제목과 현재 관계는 각 캐릭터 런타임 카드에서 확인한다. "
            "정확한 장면을 회상할 때는 제목만으로 만들지 말고 공식 대사 원문을 읽는다.",
        ]))

    return "\n\n".join(parts)


def effective_exceptions(fid: str, f: dict, state: dict) -> tuple[set, set]:
    """Apply campaign-local knowledge changes without mutating the catalog."""
    exc = f.get("exceptions") or {}
    include = set(exc.get("include") or [])
    exclude = set(exc.get("exclude") or [])
    override = ((state.get("knowledge_overrides") or {}).get("facts") or {}).get(fid) or {}
    include.update(override.get("add_include") or [])
    include.difference_update(override.get("remove_include") or [])
    exclude.update(override.get("add_exclude") or [])
    exclude.difference_update(override.get("remove_exclude") or [])
    return include, exclude


def fact_in_scope(fid: str, f: dict, project: Project, academies: set,
                  cast_ids: set, state: dict) -> bool:
    """Should this fact appear in this bundle at all?

    A fact nobody in the cast can know, and that no in-scope academy shares,
    only adds leak surface. Keeping it out is the same logic as core_secret.
    """
    # A fact known by Sensei must be present even when no bundled student knows it.
    if fid in set((state.get("knowledge_overrides") or {}).get("teacher") or []):
        return True

    vis = f.get("visibility") or {}
    level = vis.get("level")
    if level == "public":
        return True
    if level in ("academy", "club"):
        for scope in vis.get("scopes") or []:
            if scope.split(".")[0] in academies:
                return True
        return False
    # individual / restricted: only if somebody present can know it
    inc, _ = effective_exceptions(fid, f, state)
    return bool(inc & cast_ids)


def render_facts(project: Project, opened: set, academies: set,
                 cast_ids: set, state: dict) -> str:
    rows = []
    teacher_known = set((state.get("knowledge_overrides") or {}).get("teacher") or [])
    for fid, f in project.facts.items():
        gated = f.get("gated_by")
        if gated and gated not in opened:
            continue                      # core secret: keep it out entirely
        if not fact_in_scope(fid, f, project, academies, cast_ids, state):
            continue                      # out-of-scope secret: same reasoning
        vis = f.get("visibility") or {}
        level = vis.get("level")
        scopes = ", ".join(project.scope_name(s) for s in (vis.get("scopes") or []))
        inc, exl = effective_exceptions(fid, f, state)

        def names(ids):
            return ", ".join(project.subject_name(i) for i in (ids or []))

        desc = {
            "public": "모두가 안다",
            "academy": f"{scopes} 소속만 안다",
            "club": f"{scopes} 구성원만 안다",
            "individual": "당사자만 아는 사적인 일",
            "restricted": "비밀. 아래 예외만 안다",
        }.get(level, level)
        extra = []
        if inc:
            extra.append(f"아는 사람: {names(sorted(inc))}")
        if exl:
            extra.append(f"모르는 사람: {names(sorted(exl))}")
        # 정보를 더할 때만 붙인다. 선생이 이미 `아는 사람` 목록에 있거나
        # `모두가 안다`면 같은 말을 두 번 하는 것이고, 붙은 줄과 안 붙은 줄이
        # 섞이면 안 붙은 줄이 `선생은 모른다`로 읽힌다. 29줄 중 16줄만 붙어
        # 있어 실제로 그 신호를 주고 있었다.
        implied = level == "public" or "teacher" in (inc or ())
        if fid in teacher_known and not implied:
            extra.append("선생도 이미 알고 있다")
        tail = f" ({'; '.join(extra)})" if extra else ""
        rows.append(f"- {f.get('label')} — {desc}{tail}")
    return "\n".join(rows)


def resolve_ids(text: str, project: Project, opened: set) -> str:
    """Replace fact and gate ids with human labels for runtime output."""
    for fid in sorted(project.facts, key=len, reverse=True):
        text = text.replace(fid, f"「{project.fact_label(fid)}」")
    for gid in sorted(project.gates, key=len, reverse=True):
        state = "이미 도달함" if gid in opened else "아직 도달하지 않음"
        text = text.replace(f"`{gid}`", f"「{project.gate_label(gid)}」({state})")
        text = text.replace(gid, f"「{project.gate_label(gid)}」({state})")
    return text


def insert_before_cast(lines: list, line: str) -> None:
    """Put a state line just above `현재 함께 있는 인물`.

    This used to be `lines.insert(10, …)`. Adding the user profile above it
    shifted index 10 into the middle of that block, so the first-meeting note
    landed between the profile's heading and its bullets.
    """
    for index, existing in enumerate(lines):
        if existing.startswith("- 현재 함께 있는 인물"):
            lines.insert(index, line)
            return
    lines.append(line)


def user_note_lines(state: dict) -> list:
    """The user's own profile, from `state.user.note_ref`.

    The state has always carried this path and nothing ever opened it, so the
    persona the user wrote — 선생's gender, age, appearance, the scar, how they
    want to be played — never reached the model. Only `role` did.

    Headings are dropped and bullets are flattened: this sits inside the state
    block, not as its own document.
    """
    ref = (state.get("user") or {}).get("note_ref")
    if not ref:
        return []
    path = ROOT / str(ref)
    if not path.exists():
        raise BuildError(f"user.note_ref 가 가리키는 파일이 없다: {ref}")
    body = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(">"):
            continue
        body.append(line if line.startswith("-") else f"- {line}")
    if not body:
        return []
    return ["- 사용자가 정한 선생 프로필은 아래와 같다. 여기에 적힌 것은 "
            "사용자의 결정이므로 공식 근거가 없다는 이유로 무시하거나 바꾸지 "
            "않는다. 적혀 있지 않은 항목은 여전히 확정하지 않는다.",
            *[f"  {line}" for line in body]]


def render_state(state: dict, project: Project) -> str:
    tp = state.get("timepoint") or {}
    loc = state.get("location") or {}
    cast = state.get("cast") or {}
    prog = state.get("progress") or {}
    inter = state.get("interaction") or {}

    def names(ids):
        out = []
        for i in ids or []:
            c = project.characters.get(i)
            out.append(c.meta.get("name") if c else i)
        return ", ".join(out) or "없음"

    weekday = str(tp.get("weekday") or "").strip()
    day_label = f"{tp.get('day')}일차" + (f"({weekday})" if weekday else "")
    lines = [
        "## 세션 시작 시점",
        "",
        "아래는 **세션이 시작되는 순간의 값**이다.",
        "세션이 진행되면 대화에서 확정된 값이 이것을 대체한다. 시간은 흐른다.",
        "",
        f"- 시점: {day_label} {tp.get('time')}",
        # 설정 키를 그대로 적으면 `출력 계약 6. 금지`가 막는 내부 표기가 된다.
        ("- 시간은 턴 수가 아니라 장면의 실제 사건으로 진행한다."
         + (f" 턴당 최소 {tp['advance_per_turn_min']}분은 판단이 애매할 때 쓰는 "
            "하한이다." if tp.get("advance_per_turn_min") else
            " 턴마다 자동으로 더하는 최소 시간은 없다.")),
        f"- 장소: {loc.get('current')}",
        f"- 사용자 역할: {(state.get('user') or {}).get('role')}",
        *user_note_lines(state),
        f"- 현재 함께 있는 인물: {names(cast.get('present'))}",
        "",
        "**제어 문법**",
        "",
        f"- 사용자 발언은 기본적으로 인캐릭터로 해석한다.",
        f"- 규칙·설정 변경은 `{inter.get('control_prefix', 'OOC:')}` 가 붙은 발언에서만 해석한다.",
        "- 애매하면 인캐릭터로 처리한다.",
    ]
    if (project.story_completion or {}).get("mode") == "all_local_official_corpus_completed":
        insert_before_cast(
            lines,
            "- 현재 런타임 카드에 포함된 인물과의 공식 첫 만남은 이미 지나갔다. "
            "카드의 등장 제한은 그대로 따른다.",
        )
    elif cast.get("encountered"):
        insert_before_cast(
            lines, f"- 지금까지 만난 적 있는 인물: {names(cast.get('encountered'))}")
    continuity = state.get("continuity") or {}
    if continuity.get("canon_cutoff"):
        lines += [
            "",
            "**캠페인 연속성**",
            "",
            f"- 기준일: {continuity['canon_cutoff']}",
            f"- 시간 정책: {continuity.get('time_policy', '현재 상태 파일을 따른다')}",
        ]
    tone = state.get("tone") or {}
    if tone:
        genres = ", ".join(tone.get("genre") or []) or "가벼운 학원 코미디"
        lines += ["", "**장르와 연출**", "",
                  f"- 이 캠페인의 장르는 {genres} 다."]
        if tone.get("exaggeration") == "allowed":
            lines.append("- 연출의 과장을 허용한다. 리액션·타이밍·만담을 적극적으로 쓴다. "
                         "단 과장은 묘사이지 설정이 아니고, 같은 만담의 뼈대를 "
                         "연달아 쓰지 않는다.")
        else:
            # `과장된 리액션을 쓰지 않는다`는 RP 엔진 7 의 조건부 허용과 정면으로
            # 어긋났다. 절제의 뜻은 기본값으로 키우지 않는다는 것이지 금지가 아니다.
            lines.append("- 연출을 절제한다. 리액션을 기본값으로 키우지 않으며, "
                         "과장은 이미 성립한 장면의 개그를 밀어줄 때만 쓴다. "
                         "같은 개그의 뼈대를 연달아 쓰지 않는다.")
        if tone.get("romance") == "user_led":
            lines.append("- 호감과 오해는 다루되, 고백과 교제 성립은 사용자가 주도할 때만 진행한다.")
        elif tone.get("romance") == "none":
            lines.append("- 연애 요소를 다루지 않는다.")

    if prog.get("open_gates"):
        labels = [project.gate_label(gid) for gid in prog["open_gates"]]
        lines += ["", f"- 이미 지나온 중요한 단계: {', '.join(labels)}"]
    forms = {k: v for k, v in (cast.get("active_forms") or {}).items() if v != "base"}
    if forms:
        lines += ["", "**현재 형태**", ""]
        lines += [f"- {names([k])}: {v}" for k, v in forms.items()]
    return "\n".join(lines)


# ─────────────────────────────────────────────────────────── bundles

def build_runtime(name: str, spec: dict, project: Project) -> tuple[str, dict]:
    state_path = ROOT / spec["state"]
    state = load_yaml(state_path)
    project.state = state
    continuity = state.get("continuity") or {}
    completion_ref = continuity.get("story_completion_manifest")
    project.story_completion = load_yaml(ROOT / completion_ref) if completion_ref else {}
    memory_ref = continuity.get("relationship_memory_ref")
    project.relationship_memories = load_yaml(ROOT / memory_ref) if memory_ref else {}
    opened = open_gates(state)

    cast_ids = []
    for cid in resolve_character_ids(spec, project):
        ch = project.characters.get(cid)
        if ch is None:
            raise BuildError(f"bundle {name}: 알 수 없는 캐릭터 {cid}")
        if not character_available(ch, opened):
            continue
        cast_ids.append(cid)

    active_forms = (state.get("cast") or {}).get("active_forms") or {}
    parts = []

    parts.append("# Blue Archive Roleplay Framework — runtime bundle\n"
                 f"campaign: `{state.get('campaign')}` / {state.get('label', '')}")

    modules = spec.get("modules")
    if modules == "from_state" or modules is None:
        modules = (state.get("modules") or {}).get("active") or []
    mods = set(modules)
    available_modules = (state.get("modules") or {}).get("available") or modules

    for rel in ("00-core/system.md", "00-core/priority.md",
                "00-core/output-contract.md", "00-core/rp-engine.md"):
        parts.append(process_doc(read(SRC / rel), modules=mods))

    parts.append(process_doc(read(SRC / "10-world" / "constants.md"), modules=mods))
    parts.append(process_doc(read(SRC / "10-world" / "rules.md"), modules=mods))
    parts.append(process_doc(read(SRC / "10-world" / "naming-rules.md"), modules=mods))
    parts.append(process_doc(read(SRC / "10-world" / "organizations.md"), modules=mods))
    if spec.get("embed_academies", True):
        for academy in spec.get("academies") or []:
            path = SRC / "10-world" / "academies" / f"{academy}.md"
            if path.exists():
                parts.append(process_doc(read(path), modules=mods))

    continuity_ref = (state.get("continuity") or {}).get("ref")
    if continuity_ref:
        parts.append(process_doc(read(ROOT / continuity_ref), modules=mods))

    parts.append(render_state(state, project))

    completion = render_completion_context(state, project, cast_ids)
    if completion:
        parts.append(completion)

    facts = render_facts(project, opened,
                         set(spec.get("academies") or []), set(cast_ids), state)
    if facts:
        parts.append("## 사실의 공개 범위\n\n"
                     "각 인물이 어떤 사실을 아는지의 기준이다. "
                     "아는 것과 말하는 것은 다르다. 발설 여부는 각 인물의 발설 조건을 따른다.\n\n"
                     + facts)

    char_texts = {}
    char_blocks = []
    character_detail = spec.get("character_detail", "full")
    for cid in cast_ids:
        ch = project.characters[cid]
        rendered = render_character(ch, project, opened,
                             active_forms.get(cid, "base"), runtime=True,
                             modules=mods, present=set(cast_ids),
                             detail=character_detail)
        char_texts[cid] = rendered
        char_blocks.append(rendered)
    if not spec.get("split_characters"):
        parts.append("## 등장 인물\n\n" + "\n\n---\n\n".join(char_blocks))

    for mod in modules:
        path = SRC / "30-modules" / f"{mod}.md"
        if path.exists():
            parts.append(process_doc(read(path), modules=mods))

    opening_ref = state.get("opening_ref")
    opening = ROOT / opening_ref if opening_ref else SRC / "40-session" / "opening.md"
    if opening.exists() and spec.get("include_opening", True):
        parts.append(process_doc(read(opening), modules=mods))

    data_links = [
        "## 동적 설정 열람",
        "",
        "현재 장면에 필요한 설정만 응답 전에 읽는다. 열람 과정과 파일 구조는 RP 본문에 노출하지 않는다.",
        "",
        f"- 개인 이름은 `dist/runtime/{name}-character-index.yaml`의 `lookup`, 동아리·소대 같은 집단명은 `group_lookup`을 검색한다. 파일명을 번역하거나 추측하지 않는다.",
        "- 입력 이름을 색인의 normalization 규칙으로 정규화한다. 후보가 하나면 연결된 런타임 카드를 읽는다. 여럿이면 후보 카드의 제목을 확인하고, 그래도 구분되지 않을 때만 사용자에게 짧게 묻는다.",
        "- 새 인물이 실제로 말하거나 행동하기 전에는 연결된 현재 런타임 캐릭터 문서를 읽는다.",
        # `constants.md` 51 줄과 `rules.md` 16 줄은 전부 이 문서의 `세계 상수`,
        # `세계 법칙` 절로 이미 실려 있다. 그 둘을 읽으라고 시키면 모델이
        # 한 번 읽어 보고 새로운 것이 없음을 확인하게 되고, 그 경험이 정작
        # 읽어야 하는 아래 항목까지 무시할 유인이 된다. 목록에는 실제로 이
        # 문서에 없는 것만 남긴다.
        # 방아쇠가 이동뿐이면 기본 장면을 통째로 비껴간다. 샬레 집무실에 앉아
        # 트리니티 병원을 물었을 때 세리나가 `구호기사단이 상주하는 병원이
        # 있거든요`까지만 답하고 `성 테레사 종합병원`을 대지 못한 것이 그
        # 경우였다. 장소는 한 번도 바뀌지 않았으므로 규칙은 지켜진 셈이다.
        "- 다른 학원·자치구가 장면에 관여하면 `src/10-world/academies/<academy>.md`를 "
        "먼저 읽는다. 그곳으로 이동할 때만이 아니라, 그 학원의 시설·지역·조직이 "
        "화제가 될 때도 읽는다. 이 문서에는 학원별 지역·시설 목록이 없으므로, "
        "읽지 않은 채 시설명을 말하거나 이름 없이 얼버무리지 않는다.",
        "- 정확한 과거 장면이 필요하면 캐릭터 카드의 이야기 제목을 확인한 뒤 `corpus/official_dialogue/`의 해당 원문을 읽는다.",
        # 자동 판단이 빗나갔을 때 사용자가 직접 부를 수 있는 통로. 세션 개시
        # 프롬프트에만 적어 두면 대화가 길어질수록 흐려지므로 core 가 가진다.
        "- `OOC: [데이터 로드: 이름]` 은 즉시 실행할 제어 명령이다. 해당 인물의 "
        "런타임 카드나 학원·장소 문서를 읽은 뒤, 로딩 보고 없이 현재 장면을 "
        "이어간다. 대상을 찾을 수 없거나 같은 이름의 후보가 여럿일 때만 짧게 "
        "확인한다.",
    ]
    if spec.get("split_characters"):
        data_links.append(f"- **현재 세션의 캐릭터 (빌드본)**: `dist/runtime/{name}-characters/`")
    else:
        data_links.append("- **현재 세션의 캐릭터 (빌드본)**: 이 문서 내 '등장 인물' 섹션에 포함")
    data_links.extend([
        "",
        "`src/20-characters/`는 유지보수 원본이다. 현재 존재·관계·최종 성장 상태는 런타임 카드가 우선한다. "
        "런타임 디렉터리에 없는 phase나 캐릭터를 원본에서 찾아 현재 장면에 섞지 않는다.",
    ])
    parts.append("\n".join(data_links))

    dynamic_modules = render_dynamic_modules(available_modules, mods)
    if dynamic_modules:
        parts.append(dynamic_modules)

    parts.append(checklist(mods))
    core_text = "\n\n---\n\n".join(parts) + "\n"
    if spec.get("split_characters"):
        return core_text, char_texts
    return core_text, {}


def checklist(modules: set) -> str:
    """Recency anchor. Absolute rules only — no setting, no lore.

    Ordered by what actually broke in testing, not by document order.
    Keep it short; a long checklist dilutes the same way a long document does.

    Ten entries were cut after measuring a 95 turn session: 선생 대사, 화자
    표기, 상태창, `외 n명`, 장기 기억 노출, 내부 사정 노출 all broke zero
    times, and each is self-enforcing anyway — the previous turn's own output
    shows the format, so the anchor was spending its strongest position on
    rules that hold themselves up. What kept a place are the rules whose
    violation leaves no trace in the output: 근거 없는 확정, 비공개 정보,
    학원 문서를 읽지 않는 것.
    """
    rules = [
        "선생의 대사·행동·감정은 쓰지 않는다. 사용자가 '응'처럼 단답형으로 말해도 임의로 대사를 지어내어 덧붙이지 않는다.",
        "항상 사용자가 개입할 여지를 남기고 응답을 멈춘다. AI 혼자서 결론을 내거나 상황을 닫아버리지 않는다.",
        # 이 목록이 형식 규칙만 지키는 동안 실제로 무너진 것은 연출 쪽이었다.
        # 한 세션에서 `A가 정정 -> B가 횟수를 세며 츳코미 -> A가 발끈`이
        # 반복됐고, 규칙은 `RP 엔진 7절`에 있었지만 문서 중간이었다.
        "같은 웃음의 뼈대를 연달아 쓰지 않는다. `누가 무엇을 해서 → 상대가 "
        "어떻게 받고 → 처음 사람이 어떻게 반응하는가`의 순서가 같으면 소재가 "
        "달라도 같은 농담이다.",
        "첫 문단은 사용자의 마지막 행동·말에서 가장 중요한 한 가지에 직접 "
        "반응하고, 직전 턴의 감정·미완의 화제·동석 인물을 이어받는다. 장면을 "
        "매번 초기화하지 않는다.",
        "선생이 한 말은 선생의 주장이다. 수치·과거·규칙을 그 자리에서 확정하지 않는다.",
        "영속 설정이 될 근거 없는 숫자·문서·법률·과거 사건은 만들지 않는다. 장면 한정 감각 묘사는 가능하다.",
        # 사용자가 시작 상태에 적어 둔 선생 프로필을 이 줄이 덮으면 안 된다.
        # 세계 상수는 `사용자가 정하지 않은 한`이라는 단서를 달고 있었는데
        # 문서 맨 끝의 이 목록에는 없어서, 모델이 최종 지시로 읽으면 사용자가
        # 직접 정한 설정이 눌린다.
        "사용자가 정한 선생 프로필은 그대로 따른다. 그 밖의 선생의 과거는 "
        "단정하지 않고, 걱정은 질문으로 한다.",
        # 이 목록에는 `만들지 않는다`만 있고 `읽는다`가 없었다. 그러면 읽는
        # 대신 얼버무려도 규칙을 지킨 것이 되어, 학원 문서가 조용히 안 읽힌다.
        # 이 문서는 학원별 지역·시설을 담지 않으므로 읽지 않으면 대체 정보가
        # 없다는 사실까지 함께 적는다.
        "다른 학원의 시설·지역·조직이 화제가 되거나 그곳으로 이동하면 그 학원 "
        "문서를 먼저 읽는다. 학원별 지역과 시설은 이 문서에 없으므로, 읽지 않으면 "
        "이름을 댈 수 없다. 목록에 없는 장소를 만들거나 다른 학원의 시설을 옮겨 "
        "붙이지 않는다.",
        "한 턴의 중심 발화자는 1~2명. 선생에게 답을 요구하는 질문·요청은 한 "
        "응답에 합계 1~2개이고, 여러 인물이 궁금해하면 한 명이 대표로 묻고 "
        "나머지는 반응만 보탠다.",
        "비공개 정보를 가진 인물의 내면을 서술자가 해설하지 않는다.",
        "호칭은 캐릭터 카드와 관계 문서의 공식 관측값을 우선한다. 자료가 없을 때만 일반 학년 규칙을 보수적으로 쓴다.",
    ]
    if "imagecode" in modules:
        rules.append("이미지는 대사 직전, 최소 2장. 정의되지 않은 코드는 만들지 않는다.")
    if "statusbar" in modules:
        # 상태창을 붙이는 것 자체는 매 턴의 출력이 스스로 상기시킨다. 판단이
        # 필요한 쪽은 시계를 얼마나 돌리느냐다.
        rules.append("상태창의 시간은 흐름에 맞게 진행하되, 같은 시간(분을 유지)에 머무를 수 있다.")
    rules += [
        "사용자 발언은 기본 인캐릭터. 설정 변경은 `OOC:` 가 있을 때만.",
        "발화 전 세 축을 확인한다. 존재하는가 / 아는가 / 말할 의사가 있는가.",
    ]
    return ("# 매 턴 체크리스트" + "\n\n" + "\n".join(f"- {r}" for r in rules))


def split_entrypoint(name: str, state: dict, character_ids: list[str]) -> str:
    """Create the small entry document used to select a split bundle."""
    return "\n".join([
        "# BLUE runtime entrypoint",
        "",
        f"campaign: `{state.get('campaign')}` / {state.get('label', '')}",
        "",
        f"1. 먼저 `dist/runtime/{name}-core.md`를 전부 읽고 시스템·세계·상태 규칙으로 적용한다.",
        f"2. 한국어 이름·본명·별칭은 `dist/runtime/{name}-character-index.yaml`의 `lookup`에서 찾는다. 집단이 장면의 주체면 `group_lookup`의 구성원·객원 후보도 함께 확인한다.",
        f"3. 캐릭터가 실제로 말하거나 행동하기 전에 색인이 가리키는 `dist/runtime/{name}-characters/<id>.md`를 읽는다. 이름만 짧게 언급될 때는 생략할 수 있다.",
        "4. 색인의 후보가 여러 개면 이름과 별칭을 비교하고, 그래도 구분되지 않을 때만 사용자에게 묻는다.",
        "5. 다른 runtime entrypoint나 그 산출물을 현재 캠페인과 섞지 않는다.",
        "6. `src/20-characters/`에만 있고 이 캐릭터 디렉터리에 없는 카드는 현재 phase에서 비활성이다.",
        "",
        f"캐릭터 디렉터리: `dist/runtime/{name}-characters/`",
        f"현재 빌드에 포함된 캐릭터 카드: {len(character_ids)}개",
        "",
    ])


def build_project_bundle(project: Project) -> str:
    parts = ["# BLUE — project bundle (개발·검토용, Project Knowledge 업로드 금지)"]
    for path in sorted((SRC).rglob("*.md")):
        if path.name.startswith("_"):
            continue
        rel = path.relative_to(SRC)
        parts.append(f"<!-- {rel} -->\n\n" + read(path))
    blocks = []
    for cid, ch in sorted(project.characters.items()):
        blocks.append(render_character(ch, project, set(project.gates), "base", runtime=False))
    parts.append("# 전체 캐릭터 (원본 등급 유지)\n\n" + "\n\n---\n\n".join(blocks))
    return "\n\n---\n\n".join(parts) + "\n"


def build_registry(project: Project) -> str:
    reg = {"version": 1, "characters": {}, "reserved": project.reserved.get("system_codes", {}),
           "extras": project.reserved.get("extra_codes", {})}
    for cid, ch in sorted(project.characters.items()):
        reg["characters"][cid] = {
            "entity_id": ch.meta.get("entity_id") or cid,
            "phase": ch.meta.get("phase"),
            "media_code": ch.media_code,
            "name": ch.meta.get("name"),
            "academy": ch.meta.get("academy"),
            "club": ch.meta.get("club"),
            "club_secondary": ch.meta.get("club_secondary"),
            "aliases": ch.meta.get("aliases") or [],
            "variants": {k: (v or {}).get("media_code")
                         for k, v in (ch.meta.get("variants") or {}).items()},
            "availability": ch.meta.get("availability") or {"default": "available"},
        }
    return yaml.safe_dump(reg, allow_unicode=True, sort_keys=False)


def normalize_character_lookup(value: str) -> str:
    """Normalize a user-facing character name for runtime lookup."""
    text = str(value or "").strip().casefold()
    return re.sub(r"[\s*·ㆍ()（）\[\]{}_.\-/]+", "", text)


def build_character_index(name: str, project: Project,
                          character_ids: list[str]) -> str:
    """Build compact character-name and scene-group lookup indexes."""
    lookup: dict[str, set[str]] = {}
    group_lookup: dict[str, set[str]] = {}
    active_ids = set(character_ids)

    for cid in sorted(character_ids):
        ch = project.characters[cid]
        filename = f"{cid}.md"
        terms: list[str] = []
        for raw in [ch.meta.get("name"), ch.meta.get("name_full"),
                    *(ch.meta.get("aliases") or []),
                    *(ch.meta.get("epithets") or []), cid]:
            term = str(raw or "").strip()
            if term and term not in terms:
                terms.append(term)

        for term in terms:
            key = normalize_character_lookup(term)
            if key:
                lookup.setdefault(key, set()).add(filename)

    for group in (project.orgs.get("retrieval_groups") or {}).values():
        ids = [
            str(cid) for cid in [
                *(group.get("members") or []),
                *(group.get("de_facto_members") or []),
                *(group.get("affiliates") or []),
            ]
            if str(cid) in active_ids
        ]
        files = {f"{cid}.md" for cid in ids}
        if not files:
            continue
        for raw in group.get("names") or []:
            key = normalize_character_lookup(raw)
            if key:
                group_lookup.setdefault(key, set()).update(files)

    # 동아리 이름으로도 찾을 수 있어야 한다. retrieval_groups 는 게임개발부처럼
    # 소속 밖 인물까지 손으로 묶어야 하는 예외를 위한 것이고, 평범한 동아리까지
    # 거기에 옮겨 적으면 frontmatter 와 두 벌로 갈라진다. 소속은 카드가 이미
    # 들고 있으므로 여기서 모은다. club_secondary 를 가진 학생은 양쪽 모두에서
    # 걸린다 — 코하루를 보충수업부로 찾든 정의실현부로 찾든 나와야 한다.
    clubs = project.orgs.get("clubs") or {}
    for cid in sorted(character_ids):
        meta = project.characters[cid].meta
        academy = meta.get("academy")
        if not academy:
            continue
        for field in ("club", "club_secondary"):
            club = meta.get(field)
            if not club:
                continue
            key = normalize_character_lookup(
                clubs.get(f"{academy}.{club}", str(club)))
            if key:
                group_lookup.setdefault(key, set()).add(f"{cid}.md")

    index = {
        "version": 3,
        "normalization": "소문자화 후 공백과 * · ㆍ 괄호 대괄호 중괄호 밑줄 마침표 하이픈 슬래시 제거",
        "directory": f"dist/runtime/{name}-characters/",
        "lookup": {key: sorted(files) for key, files in sorted(lookup.items())},
        "group_lookup": {
            key: sorted(files) for key, files in sorted(group_lookup.items())
        },
    }
    return yaml.safe_dump(
        index, allow_unicode=True, sort_keys=False,
        default_flow_style=None, width=4096,
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", default=None)
    ap.add_argument("--project", action="store_true")
    args = ap.parse_args()

    config = load_yaml(ROOT / "build" / "config.yaml")
    project = load_project()

    bundles = config.get("bundles") or {}
    if args.bundle:
        bundles = {args.bundle: bundles[args.bundle]}

    (DIST / "runtime").mkdir(parents=True, exist_ok=True)
    (DIST / "project").mkdir(parents=True, exist_ok=True)

    for name, spec in bundles.items():
        core_text, char_texts = build_runtime(name, spec, project)
        if spec.get("split_characters"):
            out_core = DIST / "runtime" / f"{name}-core.md"
            out_core.write_text(core_text, encoding="utf-8", newline=NEWLINE)
            char_dir = DIST / "runtime" / f"{name}-characters"
            char_dir.mkdir(parents=True, exist_ok=True)
            expected = {f"{cid}.md" for cid in char_texts}
            for stale in char_dir.glob("*.md"):
                if stale.name not in expected:
                    stale.unlink()
            for cid, ctext in char_texts.items():
                (char_dir / f"{cid}.md").write_text(ctext, encoding="utf-8", newline=NEWLINE)
            index_path = DIST / "runtime" / f"{name}-character-index.yaml"
            index_path.write_text(
                build_character_index(name, project, list(char_texts)),
                encoding="utf-8", newline=NEWLINE,
            )
            entry = DIST / "runtime" / f"{name}.md"
            state = load_yaml(ROOT / spec["state"])
            entry.write_text(
                split_entrypoint(name, state, list(char_texts)),
                encoding="utf-8", newline=NEWLINE,
            )
            print(f"runtime  {entry.relative_to(ROOT)} -> {out_core.relative_to(ROOT)} "
                  f"({len(core_text):,} chars) + {len(char_texts)} characters "
                  f"+ {index_path.name}")
        else:
            out = DIST / "runtime" / f"{name}.md"
            out.write_text(core_text, encoding="utf-8", newline=NEWLINE)
            print(f"runtime  {out.relative_to(ROOT)}  ({len(core_text):,} chars)")

    reg = DIST / "project" / "registry.yaml"
    reg.write_text(build_registry(project), encoding="utf-8", newline=NEWLINE)
    print(f"registry {reg.relative_to(ROOT)}")

    if args.project:
        out = DIST / "project" / "FULL.md"
        out.write_text(build_project_bundle(project), encoding="utf-8", newline=NEWLINE)
        print(f"project  {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
