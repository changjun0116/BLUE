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


# ─────────────────────────────────────────────────────────── helpers

def read(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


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
        if line.startswith("> "):
            continue
        clean, status, _src = split_tag(line)
        if status is None:
            out.append(line)
            continue
        if runtime and status in RUNTIME_EXCLUDED:
            continue
        if runtime and status in HEDGED:
            hedged.append(clean.strip().lstrip("- ").strip())
            continue
        out.append(clean)

    body = "\n".join(out).strip()
    if hedged:
        body += (f"\n\n## {HEDGE_SECTION}\n\n"
                 + "\n".join(f"- {h}" for h in hedged))
    return body


# kept for readability at call sites
strip_doc_comments = process_doc


def speech_sentences(meta: dict, naming_exc: list) -> list:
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
        line = f'자신을 "{sp["self_ref"]}"라고 지칭한다.'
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
        out.append("말버릇 " + ", ".join(f'"{m}"' for m in markers) +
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


def naming_lines(cid: str, project: Project, present: set, opened: set) -> list:
    """이 인물이 다른 인물을 부르는 방식. 학년 규칙으로 도출되는 것은 제외한다."""
    # 자동 생성 관측표를 먼저 합치고, 학원별 수동 SSOT가 같은 대상을
    # 덮어쓰게 한다. 예전처럼 파일별 문장을 그대로 출력하면 같은 호칭이
    # 두세 번 반복되고, 정제된 띄어쓰기보다 생성표의 정규화값이 함께 샌다.
    sources = sorted(
        project.relations.values(),
        key=lambda data: 0 if data.get("generated_from") else 1,
    )
    merged: dict[str, tuple[str, str | None]] = {}
    for data in sources:
        for row in data.get("naming_between") or []:
            if row.get("subject") != cid:
                continue
            if not gate_active(row, opened):
                continue
            for target, term in (row.get("forms") or {}).items():
                if present and target not in present:
                    continue
                merged[target] = (term, row.get("note"))
    if not merged:
        return []

    body_parts = []
    for target, (term, _note) in merged.items():
        target_name = project.subject_name(target)
        body_parts.append(f'{target_name}{topic_particle(target_name)} "{term}"')
    body = ", ".join(body_parts)
    line = f"다음 인물은 이렇게 부른다 — {body}."
    notes = []
    for _term, note in merged.values():
        if note and note not in notes:
            notes.append(note)
    if notes:
        line += " " + " ".join(notes)
    return [line]


def render_character(ch, project: Project, opened: set, form: str,
                     runtime: bool, modules: set | None = None,
                     present: set | None = None,
                     detail: str = "full") -> str:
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

    head = [f"### {meta.get('name')} ({meta.get('name_full', '')})".rstrip()]
    bits = []
    academy = meta.get("academy")
    if academy:
        bits.append(project.academy_name(academy))
    if meta.get("club"):
        bits.append(project.club_name(academy, str(meta["club"])))
    if meta.get("grade"):
        bits.append(f"{meta['grade']}학년")
    if bits:
        head.append(" / ".join(bits))
    if code and images_on:
        head.append(f"이미지 코드: `{code}`")
    av = (meta.get("availability") or {}).get("default", "available")
    if av == "mentioned_only":
        head.append("**직접 등장시키지 않는다.** 다른 인물의 회상과 대사 안에서만 존재한다.")

    # 존재 양식. 몸이 없는 인물을 실체처럼 연출하면 세계 규칙이 깨진다.
    emb = meta.get("embodiment") or {}
    if emb.get("kind") == "virtual":
        host = emb.get("host") or "표시 장치"
        head.append(f"**몸이 없다.** {host} 안에만 존재한다. "
                    "걷거나 물건을 들거나 만지지 않으며, 표시 장치가 있는 곳에만 있다.")

    tier = meta.get("card_tier", "full")
    if tier == "baseline":
        head.append("**기본 카드다.** 말투 계약과 공식 대사 앵커의 범위 안에서 "
                    "조연으로 다룬다. 긴 장면의 중심에 두거나 새로운 과거를 부여하지 않는다.")

    lines = [head[0], ""]
    lines += [f"- {b}" for b in head[1:]]

    sp = speech_sentences(meta, naming_exc)
    sp += naming_lines(ch.id, project, present or set(), opened)
    if sp:
        lines += ["", "**말투 규칙**"] + [f"- {s}" for s in sp]

    hedged: list = []
    active_variant_body: list[str] = []
    compact_sections = {
        "핵심 뼈대 설정", "말투 규칙", "공식 대사 및 말투", "부가 지침",
        "행동 원리", "성격", "말투", "공식 대사 앵커", "일상 RP 장면 앵커", "장면별 변화", "관계 운용",
        "배경", "발설 조건", "연기 시 주의",
        "핵심 정체성 (Core Identity)", "성격 및 캐릭터성 (Personality & Traits)", 
        "대인 관계 (Relationships)", "대사 및 말투 (Speech Patterns)", 
        "주의 사항 (Anti-Meme & Guidelines)", "취급 주의 및 금지 사항 (Anti-Meme & Guidelines)",
        "Persona", "Dialogue Examples", "Personality & Traits", "Relationships", "Speech Patterns",
        "Core Identity", "Data Links", "관계 및 태도", "성격 및 특징 (Personality & Traits)",
        "외형", "주요 작중 행적", "🎭 Persona", "👤 Persona", "👤 Persona (캐릭터성)",
        "💬 Dialogue Examples", "🗣️ Dialogue Examples", "🗣️ Dialogue Examples (대사 예시)",
        "관계"
    }
    for title in ch.order:
        if title == "변형":
            # 변형의 긴 설명은 현재 선택된 form만 싣는다. 모든 변형 본문을
            # 그대로 합치면 수영복이 아닌 장면에 수영복 행동이 섞이고,
            # 닫힌 gate의 armed 같은 스포일러가 runtime에 새어 나온다.
            # 소스의 `### variant_key — 표시명` 하위 절만 활성 form과 매칭한다.
            if active_form_allowed:
                collecting = False
                for raw in ch.sections[title]:
                    if raw.startswith("### "):
                        variant_key = raw[4:].split("—", 1)[0].strip()
                        collecting = variant_key == form
                        continue
                    if not collecting:
                        continue
                    clean, status, _src = split_tag(raw)
                    if status is None:
                        active_variant_body.append(raw)
                    elif not (runtime and status in RUNTIME_EXCLUDED):
                        if runtime and status in HEDGED:
                            hedged.append(clean.strip())
                        else:
                            active_variant_body.append(clean)
            continue
        if detail == "compact" and title not in compact_sections:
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
        text = "\n".join(body).strip()
        if runtime and title == "발설 조건":
            text = resolve_ids(text, project, opened)
        if text:
            lines += ["", f"**{title}**", "", text]

    # variants: drop the ones whose gate is still closed
    var_lines = []
    for key, var in (meta.get("variants") or {}).items():
        gate = (var or {}).get("gate")
        if gate and gate not in opened:
            continue
        desc = (var or {}).get("condition") or ""
        delta = (var or {}).get("persona_delta")
        entry = (f"- `{var.get('media_code')}` {key}" if images_on
                 else f"- {key}")
        if desc:
            entry += f" — {desc}"
        if delta:
            entry += f" / {delta}"
        var_lines.append(entry)
    if var_lines:
        lines += ["", "**변형**", ""] + var_lines
        active_variant_text = "\n".join(active_variant_body).strip()
        if active_variant_text:
            lines += ["", f"***현재 변형 상세: {form}***", "", active_variant_text]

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
            rel_lines.append(f"- {other_name}: {rel.get('summary', '')}")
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

    manifest_ref = continuity.get("main_story_manifest")
    if manifest_ref:
        data = load_yaml(ROOT / manifest_ref)
        rows = [
            "## 완료된 메인 스토리",
            "",
            f"기준일: {data.get('canon_cutoff')}. 아래 이야기는 과거의 공유 역사다. "
            "현재 장면에서 관련될 때만 자연스럽게 회상하며 줄거리를 낭독하지 않는다.",
        ]
        for item in data.get("entries") or []:
            suffix = item.get("coverage") or "완료"
            rows.append(f"- {item.get('label')}: {suffix}")
        rows += [
            "",
            "이 목록은 메인 스토리의 완료 범위만 정한다. 이벤트 스토리 완료를 "
            "자동으로 뜻하지 않으며, 목록에 없는 세부 결과는 즉석에서 만들지 않는다.",
        ]
        parts.append("\n".join(rows))

    memory_ref = continuity.get("relationship_memory_ref")
    if memory_ref:
        data = load_yaml(ROOT / memory_ref)
        memories = data.get("characters") or {}
        rows = [
            "## 완료된 인연 스토리와 현재 관계",
            "",
            "개별 인연 스토리가 공개된 학생은 기준일까지 이 프로젝트가 확인한 전편을 "
            "선생과 함께 겪었다. 이것은 깊은 신뢰와 친숙함이지 전원과의 교제·고백 성립이 아니다.",
            "아래 제목은 기억을 찾기 위한 앵커일 뿐이다. 제목만 보고 장면 세부를 만들어내지 않는다.",
        ]
        for cid in cast_ids:
            item = memories.get(cid)
            if not item:
                continue
            ch = project.characters.get(cid)
            name = ch.meta.get("name") if ch else cid
            titles = item.get("story_titles") or []
            relation_state = item.get("campaign_relation") or ""
            if titles:
                shown = ", ".join(f"「{x}」" for x in titles)
                rows.append(f"- {name}: {shown}")
            elif relation_state == "not_applicable_deceased":
                rows.append(
                    f"- {name}: 개별 인연 스토리 완료 대상이 아니다. "
                    "회상·기록의 등장 제한을 따른다."
                )
            elif relation_state != "all_published_at_cutoff_completed":
                rows.append(
                    f"- {name}: 개별 인연 제목 색인 없음. 메인 스토리에서 형성된 관계와 "
                    "캐릭터 카드만 적용하고 별도의 인연 장면은 만들지 않는다."
                )
            else:
                rows.append(
                    f"- {name}: 제목 색인 없음. 완료 관계의 일반 원칙만 적용하고 "
                    "구체적인 인연 장면은 창작하지 않는다."
                )
        parts.append("\n".join(rows))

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

    lines = [
        "## 세션 시작 시점",
        "",
        "아래는 **세션이 시작되는 순간의 값**이다.",
        "세션이 진행되면 대화에서 확정된 값이 이것을 대체한다. 시간은 흐른다.",
        "",
        f"- 시점: {tp.get('day')}일차 {tp.get('time')}",
        (f"- 시간은 턴 수가 아니라 장면의 실제 사건으로 진행한다. "
         f"`advance_per_turn_min={tp.get('advance_per_turn_min', 0)}`은 "
         "판단이 애매할 때만 쓰는 하한 힌트이며, 0이면 자동 진행을 강제하지 않는다."),
        f"- 장소: {loc.get('current')}",
        f"- 사용자 역할: {(state.get('user') or {}).get('role')}",
        f"- 현재 함께 있는 인물: {names(cast.get('present'))}",
        f"- 지금까지 만난 적 있는 인물: {names(cast.get('encountered'))}",
        "",
        "**제어 문법**",
        "",
        f"- 사용자 발언은 기본적으로 인캐릭터로 해석한다.",
        f"- 규칙·설정 변경은 `{inter.get('control_prefix', 'OOC:')}` 가 붙은 발언에서만 해석한다.",
        "- 애매하면 인캐릭터로 처리한다.",
    ]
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

    for rel in ("00-core/system.md", "00-core/priority.md",
                "00-core/output-contract.md", "00-core/rp-engine.md"):
        parts.append(process_doc(read(SRC / rel), modules=mods))

    parts.append(process_doc(read(SRC / "10-world" / "constants.md"), modules=mods))
    parts.append(process_doc(read(SRC / "10-world" / "rules.md"), modules=mods))
    parts.append(process_doc(read(SRC / "10-world" / "naming-rules.md"), modules=mods))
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
        "## 📂 파일 시스템 및 참조 데이터 구조 (AI Reference)",
        "",
        "AI는 BLUE 프로젝트 루트에 접근할 수 있다. 정보가 부족하거나 세부 설정이 필요할 경우 다음 경로를 직접 읽는다.",
        "",
        "- **세계관 및 학원 설정**: `src/10-world/` (공통 규칙 및 `academies/` 하위 문서)",
        "- **캐릭터 원본 소스**: `src/20-characters/` (유지보수·세부 배경 참조 전용. 현재 번들에 없는 카드를 활성화하지 않는다)",
    ]
    if spec.get("split_characters"):
        data_links.append(f"- **현재 세션의 캐릭터 (빌드본)**: `dist/runtime/{name}-characters/`")
    else:
        data_links.append("- **현재 세션의 캐릭터 (빌드본)**: 이 문서 내 '등장 인물' 섹션에 포함")
    data_links.extend([
        "- **모듈 및 코어 규칙**: `src/30-modules/`, `src/00-core/`",
        "- **상태 및 연속성 기록**: `src/15-timeline/states/`, `src/15-timeline/continuities/`, `src/40-session/`",
        "",
        "**존재 경계:** `src/`에 파일이 있다는 사실은 현재 장면에 존재하거나 등장 가능하다는 뜻이 아니다. 현재 runtime에 포함된 캐릭터 카드와 열린 게이트만 존재 판정에 사용하고, 빠진 phase·캐릭터 카드를 찾거나 읽어 현재 설정에 섞지 않는다.",
    ])
    parts.append("\n".join(data_links))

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
        "매 턴 600자 이상, 4~5문단으로 작성한다.",
        "비공개 정보를 가진 인물의 내면을 서술자가 해설하지 않는다.",
        '**이름**: "대사" 형식으로 작성. 지문에서도 성 없이 이름만. 화자 이름을 빠뜨리지 않는다.',
        "후배는 선배를 부를 때 반드시 \"선배\"를 붙인다. 화가 났을 때도 빠지지 않는다.",
    ]
    if "imagecode" in modules:
        rules.append("이미지는 대사 직전, 최소 2장. 정의되지 않은 코드는 만들지 않는다.")
    if "statusbar" in modules:
        rules.append("응답 마지막에 상태창. 시간은 흐름에 맞게 진행하되, 같은 시간(분을 유지)에 머무를 수 있다.")
        rules.append("동석 인물이 3명을 초과하면 주요 인물 외에는 '외 n명'으로 축약한다.")
    if "memory" in modules:
        rules.append("응답 끝(상태창 위)에 📖 장기 기억 블록. 매 턴 T{n}을 1 올리고, 10턴마다 [요약]을 압축한다.")
        rules.append("장기 기억에는 사건·미해결·관계 변화만 적는다. 현재 시각·장소·동석은 상태창의 몫이므로 중복하지 않는다.")
    rules += [
        "사용자 발언은 기본 인캐릭터. 설정 변경은 `OOC:` 가 있을 때만.",
        "이번 세션에서 일어난 일이 시작 시점 설정보다 우선한다.",
        "발화 전 세 축을 확인한다. 존재하는가 / 아는가 / 말할 의사가 있는가.",
        "번들에 없는 캐릭터는 연기하지 않는다. 있는 캐릭터는 조용해져도 사라지지 않는다.",
        "몸이 없는 인물은 걷거나 물건을 들지 않는다. 표시 장치가 있는 곳에만 있다.",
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
        f"2. 캐릭터가 등장하거나 언급될 때 `dist/runtime/{name}-characters/<id>.md`를 읽는다.",
        "3. 다른 runtime entrypoint나 그 산출물을 현재 캠페인과 섞지 않는다.",
        "4. 캐릭터 파일을 찾을 때 추측하지 말고 아래 디렉터리의 실제 파일명을 확인한다.",
        "5. `src/20-characters/`에만 있고 이 캐릭터 디렉터리에 없는 카드는 현재 phase에서 비활성이다.",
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
            entry = DIST / "runtime" / f"{name}.md"
            state = load_yaml(ROOT / spec["state"])
            entry.write_text(
                split_entrypoint(name, state, list(char_texts)),
                encoding="utf-8",
            )
            print(f"runtime  {entry.relative_to(ROOT)} -> {out_core.relative_to(ROOT)} "
                  f"({len(core_text):,} chars) + {len(char_texts)} characters")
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
