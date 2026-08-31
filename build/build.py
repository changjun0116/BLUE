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

SPEECH_FORM = {"informal": "반말", "formal": "존댓말"}
REGISTER = {
    "haeyo": "존댓말은 해요체를 쓴다. ~해요, ~예요, ~인데요, ~죠 형태의 어미를 쓰고, "
             "~합니다, ~입니다 같은 격식체는 쓰지 않는다.",
    "hapsyo": "존댓말은 합니다체를 쓴다. ~합니다, ~입니다 형태의 어미를 쓰고, "
              "~해요, ~예요 같은 부드러운 어미는 쓰지 않는다.",
    "mixed": "존댓말은 해요체와 합니다체를 함께 쓴다.",
}
HEDGE_SECTION = "단정하지 않을 것"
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


BANTER_STYLES = ("능청", "소리", "단문", "추궁", "정색")


def banter_sentences(meta: dict) -> list:
    """Render how this character answers back, so scenes stop sounding alike.

    라벨의 뜻은 코어의 `받아치는 방식`에 한 번만 적는다. 카드 163장에 같은 설명을
    반복하면 런타임 번들만 두꺼워진다.
    """
    banter = meta.get("banter") or {}
    evidence = banter.get("evidence")
    if not evidence:
        return []
    style = banter.get("style")
    head = style if style in BANTER_STYLES else "평균형"
    return [f"받아치는 방식: {head} ({evidence})"]


def speech_sentences(meta: dict, naming_exc: list, compact: bool = False) -> list:
    sp = meta.get("speech") or {}
    name = meta.get("name", "")
    out = []
    form = SPEECH_FORM.get(sp.get("form"), sp.get("form"))
    to_teacher = SPEECH_FORM.get(sp.get("to_teacher"), sp.get("to_teacher"))
    if form:
        if to_teacher and to_teacher != form:
            out.append(f"평소 {form}을 쓰고, 선생에게는 {to_teacher}을 쓴다.")
        else:
            out.append(f"{form}을 쓴다. 상대에 따라 형식을 바꾸지 않는다.")
    reg = REGISTER.get(sp.get("register"))
    if reg:
        note = sp.get("register_note")
        out.append(f"{reg} {note}" if note else reg)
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
    habit = sp.get("habit") or []
    if habit:
        habit_text = ", ".join(f'"{h}"' for h in habit) + euro_particle(str(habit[-1]))
        note = sp.get("habit_note")
        measured = f" ({note})" if note else ""
        out.append(f"말문 여는 습관(자주): {habit_text} 문장을 연다."
                   f" 아껴 쓰는 표지가 아니다.{measured}")
    markers = sp.get("markers") or []
    if markers:
        marker_text = ", ".join(f'"{m}"' for m in markers)
        if compact:
            out.append(f"말버릇(가끔만): {marker_text}. 매 문장에 반복하지 않는다.")
        else:
            out.append("말버릇 " + marker_text +
                       " 를 **가끔** 쓴다. 말버릇은 인물을 식별하는 표지이지 "
                       "매 문장에 붙이는 접미사가 아니다. 매 발화에 넣으면 패러디가 된다.")
    out.extend(banter_sentences(meta))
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


def euro_particle(text: str) -> str:
    """Return 으로/로 after a Korean word, following its final consonant."""
    if text:
        last = text.rstrip("\"'”’.…!?~ ")[-1:] or text[-1]
        if "가" <= last <= "힣":
            coda = (ord(last) - ord("가")) % 28
            # ㄹ 받침(코드 8)은 '로'를 붙인다.
            return "로" if coda in (0, 8) else "으로"
    return "로"


def quote_particle(text: str) -> str:
    """Return 이라고/라고 after a quoted Korean self-reference."""
    if text:
        last = text[-1]
        if "가" <= last <= "힣":
            return "이라고" if (ord(last) - ord("가")) % 28 else "라고"
    return "라고"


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
                if present and target not in present:
                    continue
                merged[target] = (term, row.get("note"), generated)
    if not merged:
        return []

    body_parts = []
    for target, (term, _note, _generated) in merged.items():
        target_name = project.subject_name(target)
        body_parts.append(f'{target_name}{topic_particle(target_name)} "{term}"')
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
        delta = " ".join(str(variant.get("persona_delta") or "").split())
        if compact:
            growth = f"- 성장: {sequence}. 복장과 무관하게 {label}까지의 내면·관계를 유지한다."
            if delta:
                growth += f" 현재: {delta}"
            lines.append(growth)
        else:
            lines += [
                f"- 성장 경로: {sequence}. 현재 성격과 관계는 {label} 시점까지의 변화를 모두 이어받는다.",
                "- 다른 복장을 하고 있어도 그동안의 성장과 관계 변화는 유지한다. "
                "복장과 장비는 현재 장면에 맞춘다.",
            ]
            if delta:
                lines.insert(-1, f"- 현재의 변화: {delta}")
            else:
                lines.insert(
                    -1,
                    f"- {label} 시점의 변화는 아래 변형 상세와 대사에 적힌 범위만 반영한다. "
                    "적혀 있지 않은 변화는 임의로 만들지 않는다."
                )

    if relation_state == "all_published_at_cutoff_completed":
        delta = str(memory.get("relation_delta") or "").strip()
        if delta:
            line = "- 선생과의 현재 관계: " + " ".join(delta.split())
        else:
            line = ("- 선생과의 현재 관계: 처음 만나는 사이는 아니다. "
                    "이 카드에 적힌 친밀감과 신뢰를 유지한다.")
        if (ch.meta.get("grade") != "elementary" and
                not re.search(r"교제|고백|연애", delta)):
            line += " 교제·고백은 미확정이다." if compact else \
                    " 이를 교제나 고백이 성립한 상태로 단정하지 않는다."
        lines.append(line)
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
        bits.append(project.club_name(academy, str(meta["club"])))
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
    compact_excluded_sections = {"관련 데이터", "Data Links"}
    for title in ch.order:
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
        if delta:
            entry += f" / {delta}"
        var_lines.append(entry)
    if var_lines:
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
        if fid in teacher_known:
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
        (f"- 시간은 턴 수가 아니라 장면의 실제 사건으로 진행한다. "
         f"`advance_per_turn_min={tp.get('advance_per_turn_min', 0)}`은 "
         "판단이 애매할 때만 쓰는 하한 힌트이며, 0이면 자동 진행을 강제하지 않는다."),
        f"- 장소: {loc.get('current')}",
        f"- 사용자 역할: {(state.get('user') or {}).get('role')}",
        f"- 현재 함께 있는 인물: {names(cast.get('present'))}",
        "",
        "**제어 문법**",
        "",
        f"- 사용자 발언은 기본적으로 인캐릭터로 해석한다.",
        f"- 규칙·설정 변경은 `{inter.get('control_prefix', 'OOC:')}` 가 붙은 발언에서만 해석한다.",
        "- 애매하면 인캐릭터로 처리한다.",
    ]
    if (project.story_completion or {}).get("mode") == "all_local_official_corpus_completed":
        lines.insert(
            10,
            "- 현재 런타임 카드에 포함된 인물과의 공식 첫 만남은 이미 지나갔다. "
            "카드의 등장 제한은 그대로 따른다.",
        )
    elif cast.get("encountered"):
        lines.insert(10, f"- 지금까지 만난 적 있는 인물: {names(cast.get('encountered'))}")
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
                         "단 과장은 묘사이지 설정이 아니다.")
        else:
            lines.append("- 연출을 절제한다. 과장된 리액션을 쓰지 않는다.")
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
        f"- 개인 이름은 `dist/runtime/{name}-character-index.yaml`의 `lookup`, 동아리·소대 같은 집단명은 `group_lookup`을 검색한다.",
        "- 입력 이름을 색인의 normalization 규칙으로 정규화한다. 후보가 하나면 연결된 런타임 카드를 읽는다.",
        "- 새 인물이 실제로 말하거나 행동하기 전에는 연결된 현재 런타임 캐릭터 문서를 읽는다.",
        "- 장소가 다른 학원·자치구로 바뀌면 `src/10-world/academies/<academy>.md`를 읽는다.",
        "- 샬레와 공통 세계 법칙은 `src/10-world/constants.md`, `src/10-world/rules.md`를 따른다.",
        "- 정확한 과거 장면이 필요하면 캐릭터 카드의 이야기 제목을 확인한 뒤 `corpus/official_dialogue/`의 해당 원문을 읽는다.",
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
    """
    rules = [
        "선생의 대사·행동·감정은 쓰지 않는다. 사용자가 '응'처럼 단답형으로 말해도 임의로 대사를 지어내어 덧붙이지 않는다.",
        "항상 사용자가 개입할 여지를 남기고 응답을 멈춘다. AI 혼자서 결론을 내거나 상황을 닫아버리지 않는다.",
        "가벼운 장면의 놀림·칭찬·별명·취향 발각은 무난히 넘기지 않는다. 한 명이 크게 반응하고 다른 인물이 짧게 받아친다.",
        "연출은 과장하되 설정은 만들지 않는다. 다음 턴에 사라져도 되는 동작·타이밍만 부풀린다.",
        "첫 문단은 사용자의 마지막 행동·말에서 가장 중요한 한 가지에 직접 반응한다.",
        "직전 턴의 감정·미완의 화제·동석 인물을 이어받는다. 장면을 매번 초기화하지 않는다.",
        "선생이 한 말은 선생의 주장이다. 수치·과거·규칙을 그 자리에서 확정하지 않는다.",
        "영속 설정이 될 근거 없는 숫자·문서·법률·과거 사건은 만들지 않는다. 장면 한정 감각 묘사는 가능하다.",
        "선생의 과거를 단정하지 않는다. 걱정은 질문으로 한다.",
        "학원 문서의 지역 목록에 없는 장소를 만들지 않는다. 다른 학원의 시설을 옮겨 붙이지 않는다.",
        "한 턴의 중심 발화자는 1~2명. 전원 발화는 그럴 이유가 있을 때만.",
        "한 응답에서 선생에게 답을 요구하는 질문·요청은 합계 1~2개. 여러 인물이 궁금해하면 한 명이 대표로 묻고 나머지는 반응만 보탠다.",
        "분량은 장면에 있는 사람 수와 사용자가 방금 던진 것의 크기를 따른다."
        " 감정이 격해졌다는 이유로 길어지지 않는다. 단둘이면 대사 2~4개.",
        "비공개 정보를 가진 인물의 내면을 서술자가 해설하지 않는다.",
        '**이름**: "대사" 형식으로 작성. 지문에서도 성 없이 이름만. 화자 이름을 빠뜨리지 않는다.',
        "호칭은 캐릭터 카드와 관계 문서의 공식 관측값을 우선한다. 자료가 없을 때만 일반 학년 규칙을 보수적으로 쓴다.",
    ]
    if "imagecode" in modules:
        rules.append("이미지는 대사 직전, 최소 2장. 정의되지 않은 코드는 만들지 않는다.")
    if "statusbar" in modules:
        rules.append("응답 마지막에 상태창. 시간은 흐름에 맞게 진행하되, 같은 시간(분을 유지)에 머무를 수 있다.")
        rules.append("상태창의 동석에는 그 장면에 실제로 있는 인물을 모두 적고 '외 n명'으로 축약하지 않는다.")
    if "memory" in modules:
        rules.append("장기 기억은 의미 있는 장면 종료 때 외부 파일에만 갱신하며 RP 응답에는 출력하지 않는다.")
    rules += [
        "사용자 발언은 기본 인캐릭터. 설정 변경은 `OOC:` 가 있을 때만.",
        "이번 세션에서 일어난 일이 시작 시점 설정보다 우선한다.",
        "발화 전 세 축을 확인한다. 존재하는가 / 아는가 / 말할 의사가 있는가.",
        "번들에 없는 캐릭터는 연기하지 않는다. 있는 캐릭터는 조용해져도 사라지지 않는다.",
        "몸이 없는 인물은 표시 장치와 내부 가상공간에만 나타난다. 가상 몸짓·소품은 가능하지만 현실의 물건이나 사람을 직접 만지지 않는다.",
        "프레임워크 내부 사정을 사용자에게 노출하지 않는다.",
    ]
    return "## 매 턴 체크리스트\n\n" + "\n".join(f"- {r}" for r in rules)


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
            out_core.write_text(core_text, encoding="utf-8")
            char_dir = DIST / "runtime" / f"{name}-characters"
            char_dir.mkdir(parents=True, exist_ok=True)
            expected = {f"{cid}.md" for cid in char_texts}
            for stale in char_dir.glob("*.md"):
                if stale.name not in expected:
                    stale.unlink()
            for cid, ctext in char_texts.items():
                (char_dir / f"{cid}.md").write_text(ctext, encoding="utf-8")
            index_path = DIST / "runtime" / f"{name}-character-index.yaml"
            index_path.write_text(
                build_character_index(name, project, list(char_texts)),
                encoding="utf-8",
            )
            entry = DIST / "runtime" / f"{name}.md"
            state = load_yaml(ROOT / spec["state"])
            entry.write_text(
                split_entrypoint(name, state, list(char_texts)),
                encoding="utf-8",
            )
            print(f"runtime  {entry.relative_to(ROOT)} -> {out_core.relative_to(ROOT)} "
                  f"({len(core_text):,} chars) + {len(char_texts)} characters "
                  f"+ {index_path.name}")
        else:
            out = DIST / "runtime" / f"{name}.md"
            out.write_text(core_text, encoding="utf-8")
            print(f"runtime  {out.relative_to(ROOT)}  ({len(core_text):,} chars)")

    reg = DIST / "project" / "registry.yaml"
    reg.write_text(build_registry(project), encoding="utf-8")
    print(f"registry {reg.relative_to(ROOT)}")

    if args.project:
        out = DIST / "project" / "FULL.md"
        out.write_text(build_project_bundle(project), encoding="utf-8")
        print(f"project  {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
