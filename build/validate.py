"""Static validation for the BLUE framework.

Implements the checks defined in:
  src/15-timeline/_schema.md  section 6
  src/20-characters/_schema.md sections 5.2, 6

Usage:  python3 build/validate.py [--state src/15-timeline/states/<name>.yaml]
Exit code 1 if any error-level issue is found.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from common import (CANON_LEVELS, ROOT, SRC, BuildError, Issue, Project,
                    character_available, load_project, load_yaml, open_gates,
                    resolve_character_ids, split_tag)

REQUIRED_CHAR_FIELDS = ["id", "name", "academy", "card_tier", "canon_status", "provenance"]
VALID_AVAILABILITY = {"available", "gated", "mentioned_only", "forbidden"}

TEMPLATE_RESIDUE_PATTERNS = [
    "본연의 소임",
    "고유의 어조",
    "판단 실수",
    "차가운 경계심",
    "최우선 전술 제압",
    "장식적인 말을 내려놓고",
    "동아리 목표를 성실히 수행",
]

CHAR_TEXT_QUALITY_RULES = [
    ("error", r"가챠|과금|청휘석", "게임 메타/재화 표현은 캐릭터 카드 런타임에 넣지 않는다"),
    (
        "warn",
        r"정실\s*[·/ ]?\s*히로인|정실\s*[·/ ]?\s*아내|아내\s*속성|아내처럼",
        "선생과의 관계를 배우자/정실 포지션으로 기본 확정하지 않는다",
    ),
    (
        "warn",
        r"메가데레|얀데레|하라구로|갭모에|히로인|정절|스킨십|금수저|흙수저",
        "팬덤 해설어는 RP 본문보다 내부 메모나 정제 대상에 가깝다",
    ),
    (
        "warn",
        r"연모\s*대상|연모의\s*대상|절대적인\s*연모",
        "연애 관계를 기본값으로 고정하지 말고 신뢰/호감/각별함으로 낮춘다",
    ),
]


def check_roster_scope(p: Project) -> list:
    """Keep the explicit native-only roster policy enforceable."""
    issues = []
    where = "90-meta/roster-scope.yaml"
    scope_path = SRC / "90-meta" / "roster-scope.yaml"
    if not scope_path.exists():
        return [Issue("error", where, "캐릭터 수록 정책 파일이 없다")]

    scope = load_yaml(scope_path)
    expected_count = (scope.get("snapshot") or {}).get("card_count")
    if expected_count is not None and expected_count != len(p.characters):
        issues.append(Issue(
            "error", where,
            f"수록 정책의 card_count={expected_count} 이 실제 카드 수 {len(p.characters)}와 다르다"
        ))
    excluded = ((scope.get("exclude") or {}).get("characters") or [])
    for item in excluded:
        excluded_id = item.get("id")
        excluded_name = item.get("name")
        if excluded_id in p.characters:
            issues.append(Issue(
                "error", where,
                f"영구 제외한 외부 콜라보 캐릭터 카드가 존재한다: {excluded_id}"
            ))
        if not excluded_name:
            continue
        for cid, ch in p.characters.items():
            names = {
                ch.meta.get("name"),
                ch.meta.get("name_full"),
                *(ch.meta.get("aliases") or []),
            }
            if excluded_name in names:
                issues.append(Issue(
                    "error", ch.path.name,
                    f"영구 제외한 외부 콜라보 캐릭터 이름을 사용한다: {excluded_name}"
                ))
    return issues


def check_all_cast_bundle(p: Project) -> list:
    """Full bundles must track the character-card SSOT without copied lists."""
    issues = []
    where = "build/config.yaml"
    config = load_yaml(ROOT / "build" / "config.yaml")
    for name, bundle in (config.get("bundles") or {}).items():
        selector = bundle.get("characters") or []
        try:
            ids = resolve_character_ids(bundle, p)
        except BuildError as exc:
            issues.append(Issue("error", where, f"{name}: {exc}"))
            continue
        if len(ids) != len(set(ids)):
            issues.append(Issue("error", where, f"{name}: 캐릭터 id가 중복됐다"))
        unknown = sorted(set(ids) - set(p.characters))
        if unknown:
            issues.append(Issue(
                "error", where,
                f"{name}: 존재하지 않는 카드를 참조한다: {', '.join(unknown)}"
            ))
        if name.startswith("all-cast-") and selector != "all":
            issues.append(Issue(
                "error", where,
                f"{name}: 전 캐릭터 번들은 characters: all 을 사용해야 한다"
            ))

        for academy in bundle.get("academies") or []:
            path = SRC / "10-world" / "academies" / f"{academy}.md"
            if not path.exists():
                issues.append(Issue(
                    "error", where,
                    f"{name}: 학교 세계관 파일이 없다: {academy}.md"
                ))
    return issues


def collect_codes(p: Project) -> tuple[dict, list]:
    """Map every image code to its owner. Codes share one namespace."""
    owners: dict = {}
    issues: list = []

    def claim(code, owner, where):
        if not code:
            return
        if code in owners:
            issues.append(Issue("error", where,
                                f"이미지 코드 중복: {code} (이미 {owners[code]}가 사용)"))
        else:
            owners[code] = owner

    for group in ("system_codes", "extra_codes"):
        for code in (p.reserved.get(group) or {}):
            claim(code, f"reserved.{group}", "code-reserved.yaml")

    for cid, ch in p.characters.items():
        claim(ch.media_code, cid, ch.path.name)
        for key, var in (ch.meta.get("variants") or {}).items():
            claim((var or {}).get("media_code"), f"{cid}.{key}", ch.path.name)
    return owners, issues


def check_characters(p: Project) -> list:
    issues = []
    seen_ids = set()
    variant_types = set((p.reserved.get("variant_types") or {}).keys())

    academies = set((p.orgs.get("academies") or {}))
    clubs = set((p.orgs.get("clubs") or {}))

    for cid, ch in p.characters.items():
        where = ch.path.name
        raw_text = ch.path.read_text(encoding="utf-8")

        # academy/club are internal ids that the renderer maps to Korean display
        # names. An unregistered value — a display name, or the right id in the
        # wrong case — silently falls through and prints the raw id on the card.
        # `form`, `to_teacher` and `register` are rendered into 말투 규칙 through
        # a lookup table. An unregistered value falls through and prints the raw
        # English enum on a Korean card — `polite을 쓴다` — while the model gets
        # no actual register instruction.
        speech = ch.meta.get("speech") or {}
        for field in ("form", "to_teacher", "to_student"):
            value = speech.get(field)
            allowed = ("formal", "informal", "mixed")
            if field != "to_student":
                allowed = ("formal", "informal")
            if value and value not in allowed:
                issues.append(Issue(
                    "error", where,
                    f"speech.{field} 는 {'/'.join(allowed)} 만 쓴다: {value!r}"))
        register = speech.get("register")
        if register and register not in ("haeyo", "hapsyo", "mixed"):
            issues.append(Issue(
                "error", where,
                f"speech.register 는 haeyo/hapsyo/mixed 만 쓴다: {register!r}"))

        academy = str(ch.meta.get("academy") or "")
        club = str(ch.meta.get("club") or "")
        club2 = str(ch.meta.get("club_secondary") or "")
        if academy and academy not in academies:
            issues.append(Issue(
                "error", where,
                f"academy 가 orgs.yaml 에 없는 값이다: {academy!r}. "
                "표시명이 아니라 등록된 내부 ID를 쓴다"))
        else:
            for field, value in (("club", club), ("club_secondary", club2)):
                if academy and value and f"{academy}.{value}" not in clubs:
                    issues.append(Issue(
                        "error", where,
                        f"{field} 이 orgs.yaml 에 없는 조합이다: {academy}.{value}. "
                        "표시명이 아니라 등록된 내부 ID를 쓴다"))
        if club2 and not club:
            issues.append(Issue(
                "error", where,
                "club_secondary 만 있고 club 이 비어 있다. 소속이 하나면 club 에 쓴다"))
        if club2 and club2 == club:
            issues.append(Issue(
                "error", where,
                f"club 과 club_secondary 가 같다: {club}"))

        if ch.meta.get("card_tier") == "full":
            for pat in TEMPLATE_RESIDUE_PATTERNS:
                if pat in raw_text:
                    issues.append(Issue(
                        "error", where,
                        f"card_tier=full 카드에 템플릿 잔재가 남아 있다: {pat}"
                    ))
                    break

        if ch.meta.get("canon_status") == "official":
            for level, pat, msg in CHAR_TEXT_QUALITY_RULES:
                if re.search(pat, raw_text):
                    issues.append(Issue(level, where, msg))
                    break

        if re.search(r"\bTODO\b", raw_text):
            issues.append(Issue("error", where,
                                "캐릭터 카드에 TODO 임시 표식이 남아 있다"))
        
        if re.search(r"(?:file:///)?[A-Za-z]:[/\\]Users[/\\]", raw_text, re.IGNORECASE):
            issues.append(Issue("error", where,
                                "사용자 PC 절대경로가 포함되어 있다. BLUE 상대경로를 사용한다"))
            
        if "{{char}}" in raw_text:
            issues.append(Issue("error", where, "구형 전역 템플릿({{char}})이 남아 있다"))
            
        lines = raw_text.splitlines()
        if len(lines) > 300:
            issues.append(Issue("error", where, f"파일 길이가 비정상적으로 길다 ({len(lines)}줄)"))
            
        if sum(1 for line in lines if line.startswith("# ")) > 1:
            issues.append(Issue("error", where, "캐릭터 카드 내에 최상위 제목(#)이 여러 개 있다"))

        for fld in REQUIRED_CHAR_FIELDS:
            if fld not in ch.meta or ch.meta[fld] in (None, ""):
                issues.append(Issue("error", where, f"필수 필드 누락: {fld}"))

        if cid in seen_ids:
            issues.append(Issue("error", where, f"id 중복: {cid}"))
        seen_ids.add(cid)

        # A deliberate phase card may keep the stable entity filename while
        # using a phase-specific card id (for example Shiroko*Terror).
        if (cid and ch.path.stem != cid
                and ch.meta.get("entity_id") != ch.path.stem):
            issues.append(Issue("warn", where, f"파일명({ch.path.stem})과 id({cid}) 불일치"))

        # canon status / provenance
        status = ch.meta.get("canon_status")
        if status and status not in CANON_LEVELS:
            issues.append(Issue("error", where, f"알 수 없는 canon_status: {status}"))
        prov = ch.meta.get("provenance") or {}
        if not isinstance(prov, dict):
            issues.append(Issue("error", where, "provenance 는 매핑이어야 한다"))
            prov = {}
        srcs = prov.get("canon_sources") or []
        if not isinstance(srcs, list):
            issues.append(Issue("error", where,
                                "provenance.canon_sources 는 source id 목록이어야 한다"))
            srcs = []
        if status == "official" and not srcs:
            issues.append(Issue("error", where,
                                "canon_status=official 인데 provenance.canon_sources 가 비어 있다"))
        for sid in srcs:
            if not isinstance(sid, str):
                issues.append(Issue(
                    "error", where,
                    f"canon_sources 항목은 문자열 source id여야 한다: {sid!r}"
                ))
                continue
            entry = p.sources.get(sid)
            if entry is None:
                issues.append(Issue("error", where, f"sources.yaml 에 없는 출처 id: {sid}"))
            elif entry.get("kind") != "canon":
                issues.append(Issue("error", where,
                                    f"canon_sources 에 canon 이 아닌 출처: {sid} (kind={entry.get('kind')})"))
        refs = prov.get("reference_sources") or []
        if not isinstance(refs, list):
            issues.append(Issue("error", where,
                                "provenance.reference_sources 는 source id 목록이어야 한다"))
            refs = []
        for sid in refs:
            if not isinstance(sid, str):
                issues.append(Issue(
                    "error", where,
                    f"reference_sources 항목은 문자열 source id여야 한다: {sid!r}"
                ))
                continue
            entry = p.sources.get(sid)
            if entry is None:
                issues.append(Issue("error", where,
                                    f"reference_sources 가 sources.yaml 에 없는 출처를 참조: {sid}"))
            elif entry.get("kind") != "reference":
                issues.append(Issue(
                    "error", where,
                    f"reference_sources 에 reference 가 아닌 출처: {sid} (kind={entry.get('kind')})"
                ))
        mig = prov.get("migrated_from")
        if mig is not None and not isinstance(mig, dict):
            issues.append(Issue("error", where, "provenance.migrated_from 은 매핑 또는 null이어야 한다"))
        elif isinstance(mig, dict) and mig.get("file") and mig["file"] not in p.sources:
            issues.append(Issue("error", where, f"sources.yaml 에 없는 출처 id: {mig['file']}"))

        # speech register: 존댓말은 해요체/합쇼체를 반드시 지정한다.
        # 비워 두면 모델이 합쇼체를 기본으로 택해 원작보다 딱딱해진다.
        sp = ch.meta.get("speech") or {}
        forms = {sp.get("form"), sp.get("to_teacher"), sp.get("to_student")} - {None}
        if "formal" in forms and sp.get("register") not in ("haeyo", "hapsyo", "mixed"):
            issues.append(Issue("error", where,
                                "speech.form 이 formal 인데 register 가 없다 (haeyo | hapsyo | mixed)"))
        if sp.get("register") == "mixed" and not sp.get("register_note"):
            issues.append(Issue("error", where,
                                "register: mixed 는 register_note 로 구분 조건을 적어야 한다"))
        for sid in sp.get("sources") or []:
            if sid not in p.sources:
                issues.append(Issue("error", where, f"speech.sources 에 없는 출처 id: {sid}"))
        if sp.get("register") and "formal" not in forms:
            issues.append(Issue("warn", where,
                                "register 가 지정됐으나 존댓말을 쓰지 않는 캐릭터다"))

        # 선생 호칭을 보이스 표본의 측정값과 대조한다.
        # 기존 프롬프트의 기호표는 실제 보이스와 어긋난 사례가 확인됐으므로
        # 측정값이 있으면 그쪽이 이긴다.
        ev = p.evidence.get(ch.media_code)
        if ev and sp.get("teacher_term"):
            dom = ev.get("measured_dominant")
            term = sp["teacher_term"]
            if dom and term != dom and term in (ev.get("measured_terms") or
                                                ["선생님", "선생", "주인님", "트레이너"]):
                issues.append(Issue("error", where,
                                    f"선생 호칭이 측정값과 다르다: 설정={term} / "
                                    f"보이스 표본 최빈={dom} {ev.get('measured_counts')}"))
            elif ev.get("unverifiable"):
                issues.append(Issue("warn", where,
                                    f"선생 호칭 '{term}' 은 측정으로 확인되지 않았다. "
                                    f"{ev['unverifiable']}"))
            if (ev.get("sample_lines") or 0) == 0:
                issues.append(Issue("warn", where,
                                    "보이스 표본이 없는 인물이다. 말투 계약을 보수적 임시값으로 다룬다"))

        # availability
        av = ch.meta.get("availability") or {}
        default = av.get("default", "available")
        if default not in VALID_AVAILABILITY:
            issues.append(Issue("error", where, f"알 수 없는 availability.default: {default}"))
        if default == "gated":
            gate = av.get("gate")
            if not gate:
                issues.append(Issue("error", where, "availability.default=gated 인데 gate 가 없다"))
            elif gate not in p.gates:
                issues.append(Issue("error", where, f"정의되지 않은 게이트 참조: {gate}"))
            elif cid not in (((p.gates[gate].get("unlocks") or {})
                              .get("characters") or [])):
                issues.append(Issue(
                    "error", where,
                    f"availability.gate={gate} 이 이 카드 id를 unlocks.characters에 포함하지 않는다"
                ))
        until_gate = av.get("until_gate")
        if until_gate and until_gate not in p.gates:
            issues.append(Issue("error", where,
                                f"availability.until_gate 가 정의되지 않은 게이트를 참조: {until_gate}"))
        if until_gate and until_gate == av.get("gate"):
            issues.append(Issue("error", where,
                                "availability.gate 와 until_gate 는 같을 수 없다"))

        # variants
        for key, var in (ch.meta.get("variants") or {}).items():
            if variant_types and key not in variant_types:
                issues.append(Issue("error", where,
                                    f"code-reserved.yaml 의 variant_types 에 없는 변형 키: {key}"))
            gate = (var or {}).get("gate")
            if gate and gate not in p.gates:
                issues.append(Issue("error", where, f"변형 {key} 가 정의되지 않은 게이트 참조: {gate}"))

        # 관계 섹션은 소스에 두지 않는다 (빌드 생성물)
        if "관계" in ch.sections:
            issues.append(Issue("error", where,
                                "## 관계 섹션은 소스에 작성하지 않는다. 25-relations/ 가 SSOT"))

        # 발설 조건이 참조하는 사실 id
        for line in ch.sections.get("발설 조건", []):
            stripped = line.strip()
            if not stripped.startswith("- "):
                continue
            fact = stripped[2:].split(":")[0].strip()
            if fact and fact not in p.facts:
                issues.append(Issue("error", where,
                                    f"발설 조건이 정의되지 않은 사실을 참조: {fact}"))

        # 인라인 태그 문법
        for title, lines in ch.sections.items():
            for line in lines:
                if "[status" not in line:
                    continue
                _, st, src = split_tag(line)
                if st is None:
                    issues.append(Issue("error", where,
                                        f"canon 태그 문법 오류 (## {title}): {line.strip()[:60]}"))
                elif st not in CANON_LEVELS:
                    issues.append(Issue("error", where, f"알 수 없는 태그 등급: {st}"))
                elif src and src not in p.sources:
                    issues.append(Issue("error", where, f"태그의 src 가 sources.yaml 에 없다: {src}"))
    return issues


GRADE_RANK = {"1": 1, "2": 2, "3": 3, 1: 1, 2: 2, 3: 3}

# 이름 앞뒤에 한글이 붙어 있으면 다른 낱말의 일부다.
# "장난 아니야"의 '니야', "트레이너"의 '레이', "히나타"의 '히나' 같은
# 부분 문자열 오탐을 막는다. 오탐이 많은 검증기는 무시당하고,
# 무시당하는 검증기는 없는 것보다 나쁘다.
HANGUL = re.compile(r"[가-힣]")

# 이름 뒤에 붙는 경칭·직함. 호칭표는 관측 목록이라 완전하지 않으므로
# (limitations: "등장하지 않은 조합은 사용례가 없다는 뜻") 형태 선택의 차이와
# 호칭 자체의 누락을 구분한다. 전자는 사람 판단, 후자는 지난 테스트에서
# 실제로 깨진 유형이라 에러로 막는다.
HONORIFICS = ["쨩", "님", "씨", "선배", "양", "공", "군", "누님", "언니", "형", "오빠",
              "부장", "단장", "회장", "위원장", "선생", "국장님"]


def mentions_name(line: str, name: str) -> bool:
    """이 문장이 이 인물을 실제로 호명하는가."""
    i = 0
    while True:
        i = line.find(name, i)
        if i < 0:
            return False
        before = line[i - 1] if i > 0 else ""
        after = line[i + len(name):i + len(name) + 1]
        if not HANGUL.match(before or " ") and not HANGUL.match(after or " "):
            return True
        i += 1


def allowed_terms(subject, target, project: Project) -> list:
    """이 화자가 이 대상을 부를 수 있는 형태. 빈 리스트면 판정하지 않는다."""
    # 1) relations 의 명시적 예외
    for data in project.relations.values():
        for row in data.get("naming_between") or []:
            if row.get("subject") == subject.id:
                term = (row.get("forms") or {}).get(target.id)
                if term:
                    return [term]
    # 2) 실제 관측된 형태 (직함·경칭 포함)
    entry = project.address.get(f"{subject.media_code}>{target.media_code}")
    if entry and entry.get("terms"):
        return list(entry["terms"])
    # 3) 학년 규칙
    tname = target.meta.get("name")
    if subject.meta.get("academy") != target.meta.get("academy"):
        return [f"{tname} 씨"]
    sg = GRADE_RANK.get(subject.meta.get("grade"))
    tg = GRADE_RANK.get(target.meta.get("grade"))
    if sg and tg and sg < tg:
        return [f"{tname} 선배"]
    return []


def check_example_naming(p: Project) -> list:
    """검사용 예시 안의 호칭이 호칭 규칙과 어긋나는지 본다.

    예시는 few-shot 앵커라서 규칙과 모순되면 규칙보다 예시가 이긴다.
    조사 팩에서 실제로 발생한 오류라 자동 검증 대상으로 둔다.
    """
    issues = []
    chars = [c for c in p.characters.values() if c.meta.get("name")]
    for cid, ch in p.characters.items():
        for line in ch.sections.get("검사용 예시", []):
            if '"' not in line:
                continue
            for target in chars:
                name = target.meta["name"]
                if target.id == cid or not mentions_name(line, name):
                    continue
                allowed = allowed_terms(ch, target, p)
                if not allowed or any(a in line for a in allowed):
                    continue
                # 이름 뒤에 어떤 경칭이든 붙어 있으면 형태 선택의 문제로 본다.
                has_honorific = any(f"{name} {h}" in line or f"{name}{h}" in line
                                    for h in HONORIFICS)
                if has_honorific:
                    issues.append(Issue(
                        "warn", ch.path.name,
                        f"호칭 형태가 관측값과 다르다: '{name}' / "
                        f"관측 {allowed} / 문장 {line.strip()[:45]}"))
                else:
                    issues.append(Issue(
                        "error", ch.path.name,
                        f"검사용 예시에서 호칭이 빠졌다: '{name}' 을 이름만으로 부른다 / "
                        f"기대 {allowed} / 문장 {line.strip()[:45]}"))
    return issues


# 카드에서 인물마다 달라야 하는 항목. 여기가 같으면 인물이 같아진다.
PER_CHARACTER_AXES = [
    ("행동 원리", "우선하는 것"),
    ("행동 원리", "회피하는 것"),
    ("행동 원리", "압박받을 때"),
    ("행동 원리", "선생과 있을 때"),
    ("장면별 변화", "전투·위기"),
    ("장면별 변화", "진지"),
    ("장면별 변화", "당황"),
]
TEMPLATE_THRESHOLD = 3      # 같은 문장이 이 수 이상이면 템플릿으로 본다


def axis_value(ch, section: str, axis: str) -> str | None:
    for line in ch.sections.get(section, []):
        s = line.strip()
        if s.startswith(f"- {axis}:"):
            return s.split(":", 1)[1].strip()
    return None


def bundled_ids(p: Project) -> set:
    """어느 runtime 번들에든 실제로 실리는 캐릭터."""
    cfg = load_yaml(ROOT / "build" / "config.yaml")
    out = set()
    for spec in (cfg.get("bundles") or {}).values():
        out |= set(resolve_character_ids(spec, p))
    return out


def check_template_reuse(p: Project) -> list:
    """여러 카드가 같은 문장을 공유하는지 본다.

    TODO 를 지우고 공용 문장으로 메우면 카드는 완성돼 보이지만 인물은
    구별되지 않는다. TODO 는 "비어 있다"는 신호였고 템플릿은 그 신호를
    지운다. 따라서 TODO 0건은 품질 지표가 아니다.

    번들에 실제로 실리는 인물은 에러, 아직 실리지 않는 인물은 경고로
    처리한다. 카드가 존재하는 것과 검증을 통과했다는 것은 다르다.
    """
    issues = []
    live = bundled_ids(p)

    for section, axis in PER_CHARACTER_AXES:
        groups: dict = {}
        for cid, ch in p.characters.items():
            v = axis_value(ch, section, axis)
            if v:
                groups.setdefault(v, []).append(ch)
        for text, chars in groups.items():
            if len(chars) < TEMPLATE_THRESHOLD:
                continue
            # card_tier: full 은 개별 작성을 약속한 카드다. 템플릿이면 에러.
            # baseline 은 조연 전용이므로 번들에 실려도 경고로 둔다.
            # 카드가 있는데 쓸 수 없게 만들면 RP 자체가 막힌다.
            shipped = [c for c in chars
                       if c.id in live and c.meta.get("card_tier", "full") == "full"]
            names = ", ".join(c.meta.get("name", c.id) for c in chars[:4])
            more = f" 외 {len(chars) - 4}명" if len(chars) > 4 else ""
            msg = (f"'{section} / {axis}' 가 {len(chars)}개 카드에서 동일하다 "
                   f"({names}{more}). 인물마다 달라야 하는 항목이다: {text[:40]}…")
            if shipped:
                for c in shipped:
                    issues.append(Issue("error", c.path.name, msg))
            else:
                issues.append(Issue("warn", f"{section}/{axis}", msg))

    # 한 카드 안에서 두 항목이 같으면 항목을 나눈 의미가 없다
    for cid, ch in p.characters.items():
        pressure = axis_value(ch, "행동 원리", "압박받을 때")
        crisis = axis_value(ch, "장면별 변화", "전투·위기")
        if pressure and crisis and pressure == crisis:
            full = ch.meta.get("card_tier", "full") == "full"
            lvl = "error" if (ch.id in live and full) else "warn"
            issues.append(Issue(lvl, ch.path.name,
                                "'압박받을 때' 와 '전투·위기' 가 같은 문장이다. "
                                "두 항목을 둔 의미가 없다"))
    return issues


def check_name_collision(p: Project) -> list:
    """Reject accidental name collisions, allowing explicit phase cards."""
    issues = []
    owners: dict = {}
    # aliases 는 검색용이므로 제외한다. 자매의 성(사이바 모모이 / 사이바 미도리)
    # 처럼 당연히 공유되는 값이 들어 있어 오탐을 만든다.
    for cid, ch in p.characters.items():
        entity_id = ch.meta.get("entity_id")
        phase = ch.meta.get("phase")
        if bool(entity_id) != bool(phase):
            issues.append(Issue(
                "error", ch.path.name,
                "분리 상태 카드는 entity_id 와 phase 를 함께 지정해야 한다"
            ))
        labels = {ch.meta.get("name"), ch.meta.get("name_full")}
        for label in {l for l in labels if l}:
            key = label.replace(".", "").replace(" ", "").lower()
            if key in owners and owners[key][0] != cid:
                other_id, other_entity, other_phase = owners[key]
                same_phased_entity = (
                    entity_id and entity_id == other_entity
                    and phase and phase != other_phase
                )
                if not same_phased_entity:
                    issues.append(Issue(
                        "error", ch.path.name,
                        f"이름 '{label}' 이 {other_id} 카드와 겹친다. "
                        "의도한 상태 분리라면 같은 entity_id와 서로 다른 phase를 지정한다"
                    ))
            else:
                owners[key] = (cid, entity_id, phase)
    return issues


def check_phase_exclusivity(p: Project) -> list:
    """Phase cards of one entity must never coexist in a configured snapshot."""
    issues = []
    groups: dict[str, list] = {}
    for ch in p.characters.values():
        entity_id = ch.meta.get("entity_id")
        if entity_id:
            groups.setdefault(entity_id, []).append(ch)

    config = load_yaml(ROOT / "build" / "config.yaml")
    for entity_id, cards in groups.items():
        phases = [ch.meta.get("phase") for ch in cards]
        if len(phases) != len(set(phases)):
            issues.append(Issue(
                "error", "20-characters",
                f"entity_id={entity_id}: phase 값이 중복됐다"
            ))
        if len(cards) < 2:
            issues.append(Issue(
                "warn", cards[0].path.name,
                f"entity_id={entity_id}: phase 카드가 하나뿐이다"
            ))
            continue

        for bundle_name, spec in (config.get("bundles") or {}).items():
            state = load_yaml(ROOT / spec["state"])
            opened = open_gates(state)
            selected = set(resolve_character_ids(spec, p))
            active = [ch.id for ch in cards
                      if ch.id in selected and character_available(ch, opened)]
            if len(active) > 1:
                issues.append(Issue(
                    "error", "build/config.yaml",
                    f"{bundle_name}: entity_id={entity_id} phase가 동시에 활성화됨: "
                    f"{', '.join(active)}"
                ))
    return issues


def check_gates(p: Project) -> list:
    issues = []
    for gid, g in p.gates.items():
        where = "story-gates.yaml"
        gtype = g.get("type")
        if gtype not in ("event", "relationship"):
            issues.append(Issue("error", where, f"{gid}: type 은 event 또는 relationship 이어야 한다"))

        unlocks = g.get("unlocks") or {}
        if gtype == "relationship":
            if unlocks:
                issues.append(Issue("error", where,
                                    f"{gid}: relationship 게이트는 unlocks 를 가질 수 없다 (축 혼입)"))
            subj = g.get("subject")
            if not subj:
                issues.append(Issue("error", where, f"{gid}: relationship 게이트에 subject 가 없다"))
            elif subj not in p.characters:
                issues.append(Issue("error", where, f"{gid}: 존재하지 않는 subject: {subj}"))

        for cid in unlocks.get("characters") or []:
            if cid in p.characters:
                continue
            lvl = "warn" if cid in p.pending_ids else "error"
            issues.append(Issue(lvl, where, f"{gid}: 파일이 없는 캐릭터 해금: {cid}"))
        for fid in unlocks.get("facts") or []:
            if fid not in p.facts:
                issues.append(Issue("error", where, f"{gid}: 정의되지 않은 사실 해금: {fid}"))
        for vref in unlocks.get("variants") or []:
            cid, _, key = vref.partition(".")
            ch = p.characters.get(cid)
            if ch is None:
                lvl = "warn" if cid in p.pending_ids else "error"
                issues.append(Issue(lvl, where, f"{gid}: 파일이 없는 캐릭터 변형: {vref}"))
            elif key not in (ch.meta.get("variants") or {}):
                issues.append(Issue("error", where, f"{gid}: 존재하지 않는 변형: {vref}"))

        for req in g.get("requires") or []:
            if req not in p.gates:
                issues.append(Issue("error", where, f"{gid}: 정의되지 않은 선행 게이트: {req}"))
    return issues


def check_facts(p: Project, strict: bool = False) -> list:
    issues = []
    where = "knowledge-state.yaml"
    known_subjects = set(p.characters) | {"teacher"}
    pending = set() if strict else p.pending_ids
    for fid, f in p.facts.items():
        vis = f.get("visibility") or {}
        level = vis.get("level")
        if level not in {"public", "academy", "club", "individual", "restricted"}:
            issues.append(Issue("error", where, f"{fid}: 알 수 없는 visibility.level: {level}"))
        if level in ("academy", "club") and not vis.get("scopes"):
            issues.append(Issue("error", where, f"{fid}: level={level} 인데 scopes 가 없다"))

        exc = f.get("exceptions") or {}
        inc = set(exc.get("include") or [])
        exl = set(exc.get("exclude") or [])
        for sid in inc | exl:
            if sid.startswith("org:"):
                continue
            if sid in known_subjects:
                continue
            if sid in pending:
                issues.append(Issue("warn", where,
                                    f"{fid}: 아직 이전되지 않은 주체 참조: {sid} (migration-map.pending_ids)"))
            else:
                issues.append(Issue("error", where, f"{fid}: 존재하지 않는 주체 id: {sid}"))
        for sid in inc & exl:
            issues.append(Issue("warn", where,
                                f"{fid}: {sid} 가 include 와 exclude 에 동시에 있다 (모르는 것으로 처리)"))

        if "core_secret" in (f.get("tags") or []) and not f.get("gated_by"):
            issues.append(Issue("error", where, f"{fid}: core_secret 인데 gated_by 가 없다"))
        gb = f.get("gated_by")
        if gb and gb not in p.gates:
            issues.append(Issue("error", where, f"{fid}: 정의되지 않은 gated_by: {gb}"))
    return issues


def check_runtime_priorities(p: Project) -> list:
    """`src/90-meta/runtime-priorities.yaml` — 등장 빈도 SSOT.

    카드 완성도(`card_tier`)와는 다른 축이다. 여기 적힌 값은 사용자가 그 인물을
    얼마나 자주 띄우는지만 뜻하며, 서사적 역할이나 렌더링을 바꾸지 않는다.
    한곳에 모아 두었으므로 목록이 실제 명단과 어긋나면 조용히 낡는다.
    """
    issues: list = []
    path = SRC.parent / "src/90-meta/runtime-priorities.yaml"
    if not path.exists():
        path = ROOT / "src/90-meta/runtime-priorities.yaml"
    where = "runtime-priorities.yaml"
    if not path.exists():
        return [Issue("warn", where, "등장 우선도 SSOT 파일이 없다")]
    try:
        data = load_yaml(path) or {}
    except Exception as exc:
        return [Issue("error", where, f"읽을 수 없다: {exc}")]

    table = data.get("priorities") or {}
    allowed = {"A", "B", "C", "D"}
    unknown_tiers = sorted(set(map(str, table)) - allowed)
    if unknown_tiers:
        issues.append(Issue("error", where,
                            f"허용되지 않은 등급: {unknown_tiers}"))

    # 합류 전·회상 같은 단계 카드는 별도 인물이 아니다. `entity_id` 가 자기
    # `id` 와 다르면 그 인물의 다른 시점이므로 기준 카드의 빈도를 그대로
    # 따르고, 목록에 따로 올리면 한 인물에게 두 빈도가 생긴다.
    phase = {cid for cid, ch in p.characters.items()
             if ch.meta.get("entity_id")
             and str(ch.meta["entity_id"]) != cid}
    live = {cid for cid in p.characters if cid not in phase}

    seen: dict = {}
    for tier, ids in table.items():
        for cid in ids or []:
            cid = str(cid)
            if cid in seen:
                issues.append(Issue(
                    "error", where,
                    f"{cid} 가 {seen[cid]} 와 {tier} 에 중복으로 들어 있다"))
            seen[cid] = str(tier)
            if cid in phase:
                issues.append(Issue(
                    "error", where,
                    f"{cid} 는 단계 카드다. 기준 인물의 빈도를 따르므로 "
                    "목록에 올리지 않는다"))
            elif cid not in p.characters:
                issues.append(Issue("error", where,
                                    f"존재하지 않는 캐릭터 id: {cid}"))

    missing = sorted(live - set(seen))
    if missing:
        issues.append(Issue(
            "error", where,
            f"등급이 지정되지 않은 카드 {len(missing)}건: {', '.join(missing[:8])}"))
    return issues


def check_stances(p: Project) -> list:
    """`stances` is the one-directional counterpart to `relations`.

    `relations` renders one summary into both characters' cards, so anything
    written from a single viewpoint has to live here instead. These checks keep
    the split enforceable: exactly one target kind, real ids on both sides, no
    duplicate (subject, target), and never the teacher — whose relationship has
    its own single home in relationship-memories.
    """
    issues = []
    clubs = set((p.orgs.get("clubs") or {}))
    seen = set()
    for academy, data in p.relations.items():
        where = f"25-relations/{academy}.yaml"
        for stance in data.get("stances") or []:
            subject = stance.get("subject")
            char_target = stance.get("toward_character")
            group_target = stance.get("toward_group")
            label = f"{subject} → {char_target or group_target}"

            if subject not in p.characters:
                issues.append(Issue("error", where,
                                    f"stances: 존재하지 않는 subject: {subject}"))
            if bool(char_target) == bool(group_target):
                issues.append(Issue(
                    "error", where,
                    f"stances: toward_character 와 toward_group 중 정확히 하나만 "
                    f"있어야 한다: {label}"))
            if not str(stance.get("text") or "").strip():
                issues.append(Issue("error", where, f"stances: 빈 text: {label}"))

            if char_target and char_target == subject:
                issues.append(Issue(
                    "error", where,
                    f"stances: 자기 자신을 대상으로 둘 수 없다: {subject}"))
            elif char_target in ("sensei", "teacher"):
                issues.append(Issue(
                    "error", where,
                    f"stances: 선생 대상 stance 는 두지 않는다. "
                    f"relationship-memories.yaml 의 teacher_relation 을 쓴다: {subject}"))
            elif char_target and char_target not in p.characters:
                issues.append(Issue("error", where,
                                    f"stances: 존재하지 않는 toward_character: {char_target}"))

            owner = ""
            if group_target:
                owner = str(stance.get("group_academy")
                            or (p.characters[subject].meta.get("academy")
                                if subject in p.characters else "") or "")
                if f"{owner}.{group_target}" not in clubs:
                    issues.append(Issue(
                        "error", where,
                        f"stances: 존재하지 않는 club id: {owner}.{group_target}"))

            # The key uses the resolved owner, not the raw field: omitting
            # group_academy and spelling out the subject's own academy name the
            # same group, and must collide rather than pass as two entries.
            key = ((subject, "group", owner, group_target) if group_target
                   else (subject, "character", char_target))
            if key in seen:
                issues.append(Issue("error", where, f"stances: 중복 정의: {label}"))
            seen.add(key)
    return issues


def relationship_memories(p: Project) -> dict:
    """Load the relationship memory file even when no --state was passed.

    `load_project()` only fills `p.relationship_memories` when a state path is
    given, and `validate.py --strict` is normally run without one. A check that
    silently inspected an empty dict would pass no matter what the YAML said,
    so the path is resolved from the configured bundle instead.

    A load failure must not degrade into an empty dict: that is exactly the
    silent pass this function exists to remove. Anything unreadable raises
    BuildError so the run fails loudly instead.
    """
    if p.relationship_memories:
        return p.relationship_memories
    config = p.config or load_yaml(ROOT / "build" / "config.yaml")
    bundles = config.get("bundles") or {}
    if not bundles:
        raise BuildError("config.yaml 에 bundle 이 없어 관계 기억을 찾을 수 없다")
    for name, spec in bundles.items():
        state_path = ROOT / spec["state"]
        if not state_path.is_file():
            raise BuildError(f"bundle {name}: state 파일이 없다: {spec['state']}")
        ref = ((load_yaml(state_path).get("continuity") or {})
               .get("relationship_memory_ref"))
        if not ref:
            continue
        memory_path = ROOT / ref
        if not memory_path.is_file():
            raise BuildError(
                f"bundle {name}: relationship_memory_ref 파일이 없다: {ref}")
        data = load_yaml(memory_path)
        if not isinstance(data, dict) or not data.get("characters"):
            raise BuildError(f"{ref}: characters 를 읽지 못했다")
        return data
    # Falling through means no bundle declares a memory file. Returning {} here
    # would hand every teacher-relation check an empty dict to pass against.
    raise BuildError(
        "어떤 state 에도 continuity.relationship_memory_ref 가 없다. "
        "선생 관계 검증이 빈 데이터를 통과시키게 되므로 실패로 처리한다")


def check_teacher_relation(p: Project) -> list:
    """The teacher relationship lives in exactly one field, in one file.

    `teacher_relation.current` is the settled relationship and `behavior` is how
    it shows up in play. The legacy `relation_delta` is the pre-migration form;
    keeping both would put the same fact in two independently edited places.
    """
    issues = []
    where = "15-timeline/relationship-memories.yaml"
    characters = (relationship_memories(p) or {}).get("characters") or {}
    for cid, entry in characters.items():
        if not isinstance(entry, dict):
            continue
        relation = entry.get("teacher_relation")
        if relation is None:
            continue
        if not isinstance(relation, dict):
            issues.append(Issue("error", where,
                                f"{cid}: teacher_relation 은 매핑이어야 한다"))
            continue
        # `current` is the settled relationship and is always required.
        # `behavior` is optional: for some characters everything they do around
        # the teacher is already covered by 행동 원리 / 연기 시 주의, and writing a
        # line here just to fill the field would invent unsourced material. It
        # must not be present-but-empty, though.
        if not str(relation.get("current") or "").strip():
            issues.append(Issue("error", where,
                                f"{cid}: teacher_relation.current 가 비어 있다"))
        if "behavior" in relation and not str(relation.get("behavior") or "").strip():
            issues.append(Issue("error", where,
                                f"{cid}: teacher_relation.behavior 가 비어 있다"))
        for extra in set(relation) - {"current", "behavior"}:
            issues.append(Issue("warn", where,
                                f"{cid}: teacher_relation 의 알 수 없는 필드: {extra}"))
        if entry.get("relation_delta"):
            issues.append(Issue(
                "error", where,
                f"{cid}: teacher_relation 과 구형 relation_delta 가 함께 있다. "
                "이관이 끝났으면 relation_delta 를 지운다"))

        # a migrated character must not also carry a [cid, sensei] relation
        for academy, data in p.relations.items():
            for rel in data.get("relations") or []:
                pair = rel.get("between") or []
                if cid in pair and ("sensei" in pair or "teacher" in pair):
                    issues.append(Issue(
                        "error", f"25-relations/{academy}.yaml",
                        f"{cid}: teacher_relation 으로 이관된 인물의 선생 관계가 "
                        "25-relations 에 남아 있다"))
    return issues


def check_relations(p: Project) -> list:
    issues = []
    seen_relation_pairs: dict[frozenset, str] = {}
    for academy, data in p.relations.items():
        where = f"25-relations/{academy}.yaml"
        for rel in data.get("relations") or []:
            pair = rel.get("between") or []
            if len(pair) == 2 and pair[0] != pair[1]:
                # One pair, one definition — two would render two summaries
                # into both cards with nothing saying which is current.
                key = frozenset(pair)
                if key in seen_relation_pairs:
                    issues.append(Issue(
                        "error", where,
                        f"관계쌍 중복 정의: {sorted(pair)} "
                        f"(이미 {seen_relation_pairs[key]} 에 있음)"))
                else:
                    seen_relation_pairs[key] = where
            if len(pair) != 2:
                issues.append(Issue("error", where, f"between 은 두 명이어야 한다: {pair}"))
            elif pair[0] == pair[1]:
                issues.append(Issue("error", where,
                                    f"between 의 두 대상은 서로 달라야 한다: {pair}"))
            for cid in pair:
                if cid not in p.characters:
                    issues.append(Issue("error", where, f"존재하지 않는 캐릭터: {cid}"))
        for ex in data.get("naming_exceptions") or []:
            if ex.get("subject") not in p.characters:
                issues.append(Issue("error", where, f"존재하지 않는 subject: {ex.get('subject')}"))
            tgt = ex.get("target")
            if tgt != "teacher" and tgt not in p.characters:
                issues.append(Issue("error", where, f"존재하지 않는 target: {tgt}"))
        seen_pairs = set()
        for row in data.get("naming_between") or []:
            subject = row.get("subject")
            if subject not in p.characters:
                issues.append(Issue("error", where,
                                    f"naming_between: 존재하지 않는 subject: {subject}"))
            for target, term in (row.get("forms") or {}).items():
                pair = (subject, target)
                if target in ("sensei", "teacher"):
                    issues.append(Issue(
                        "error", where,
                        f"naming_between 에 선생 호칭을 두지 않는다: {subject}. "
                        "호칭은 frontmatter speech.teacher_term, 사용 조건은 "
                        "naming_exceptions(target: teacher) 의 note 가 담당한다"))
                    continue
                if target not in p.characters:
                    issues.append(Issue("error", where,
                                        f"naming_between: 존재하지 않는 target: {target}"))
                if not str(term).strip():
                    issues.append(Issue("error", where,
                                        f"naming_between: 빈 호칭: {subject} → {target}"))
                if pair in seen_pairs:
                    issues.append(Issue("error", where,
                                        f"naming_between: 중복 호칭 정의: {subject} → {target}"))
                seen_pairs.add(pair)
    return issues


def check_state(p: Project) -> list:
    issues = []
    if not p.state:
        return issues
    where = f"states/{p.state.get('campaign', '?')}.yaml"
    advance = ((p.state.get("timepoint") or {}).get("advance_per_turn_min"))
    if advance is not None and (not isinstance(advance, (int, float)) or advance < 0):
        issues.append(Issue(
            "error", where,
            "timepoint.advance_per_turn_min 은 0 이상의 숫자여야 한다"
        ))
    continuity_ref = (p.state.get("continuity") or {}).get("ref")
    if continuity_ref and not (ROOT / continuity_ref).exists():
        issues.append(Issue("error", where, f"존재하지 않는 continuity.ref: {continuity_ref}"))
    continuity = p.state.get("continuity") or {}
    for field in ("main_story_manifest", "story_completion_manifest",
                  "relationship_memory_ref"):
        ref = continuity.get(field)
        if ref and not (ROOT / ref).exists():
            issues.append(Issue("error", where, f"존재하지 않는 continuity.{field}: {ref}"))
    completion_ref = continuity.get("story_completion_manifest")
    if completion_ref and (ROOT / completion_ref).exists():
        completion = load_yaml(ROOT / completion_ref)
        if completion.get("mode") != "all_local_official_corpus_completed":
            issues.append(Issue(
                "error", where,
                "story_completion_manifest.mode는 all_local_official_corpus_completed여야 한다"
            ))
        source_root = ROOT / str(completion.get("source_root") or "")
        if not source_root.is_dir():
            issues.append(Issue("error", where,
                                f"공식 코퍼스 폴더가 없다: {source_root}"))
        for key, category in (completion.get("categories") or {}).items():
            category_dir = source_root / str((category or {}).get("directory") or key)
            if not category_dir.is_dir():
                issues.append(Issue("error", where,
                                    f"공식 코퍼스 분류 폴더가 없다: {category_dir}"))
    opening_ref = p.state.get("opening_ref")
    if opening_ref and not (ROOT / opening_ref).exists():
        issues.append(Issue("error", where, f"존재하지 않는 opening_ref: {opening_ref}"))

    opened = open_gates(p.state)
    for gid in opened:
        if gid not in p.gates:
            issues.append(Issue("error", where, f"정의되지 않은 게이트가 열려 있다: {gid}"))
            continue
        for req in p.gates[gid].get("requires") or []:
            if req not in opened:
                issues.append(Issue("error", where,
                                    f"{gid} 가 열렸으나 선행 게이트 {req} 가 닫혀 있다"))

    cast = p.state.get("cast") or {}
    for group in ("encountered", "present", "known_of"):
        for cid in cast.get(group) or []:
            if cid not in p.characters:
                issues.append(Issue("error", where, f"cast.{group}: 존재하지 않는 캐릭터 {cid}"))
    not_encountered = set(cast.get("present") or []) - set(cast.get("encountered") or [])
    for cid in sorted(not_encountered):
        issues.append(Issue("error", where,
                            f"cast.present의 {cid} 가 cast.encountered에 없다"))

    for cid, form in (cast.get("active_forms") or {}).items():
        ch = p.characters.get(cid)
        if ch is None:
            issues.append(Issue("error", where, f"active_forms: 존재하지 않는 캐릭터 {cid}"))
            continue
        if form == "base":
            continue
        var = (ch.meta.get("variants") or {}).get(form)
        if var is None:
            issues.append(Issue("error", where, f"active_forms: {cid} 에 없는 변형 {form}"))
        elif var.get("gate") and var["gate"] not in opened:
            issues.append(Issue("error", where,
                                f"active_forms: {cid}.{form} 은 게이트 {var['gate']} 가 닫혀 사용할 수 없다"))

    ko = p.state.get("knowledge_overrides") or {}
    for fid in ko.get("teacher") or []:
        if fid not in p.facts:
            issues.append(Issue("error", where, f"knowledge_overrides.teacher: 없는 사실 {fid}"))
            continue
        gated = p.facts[fid].get("gated_by")
        if gated and gated not in opened:
            issues.append(Issue(
                "error", where,
                f"knowledge_overrides.teacher: {fid}의 게이트 {gated}가 닫혀 있다"))
    for fid in (ko.get("facts") or {}):
        if fid not in p.facts:
            issues.append(Issue("error", where, f"knowledge_overrides.facts: 없는 사실 {fid}"))
            continue
        gated = p.facts[fid].get("gated_by")
        if gated and gated not in opened:
            issues.append(Issue(
                "error", where,
                f"knowledge_overrides.facts: {fid}의 게이트 {gated}가 닫혀 있다"))
        override = (ko.get("facts") or {}).get(fid) or {}
        for key in ("add_include", "remove_include", "add_exclude", "remove_exclude"):
            for sid in override.get(key) or []:
                if sid == "teacher" or sid.startswith("org:"):
                    continue
                if sid not in p.characters:
                    issues.append(Issue(
                        "error", where,
                        f"knowledge_overrides.facts.{fid}.{key}: 없는 주체 {sid}"))

    module_state = p.state.get("modules") or {}
    active = set(module_state.get("active") or [])
    available = set(module_state.get("available") or [])
    for mod in active | available:
        if not (SRC / "30-modules" / f"{mod}.md").exists():
            issues.append(Issue("error", where, f"모듈 파일이 없다: 30-modules/{mod}.md"))
    for mod in active - available:
        issues.append(Issue("error", where, f"활성 모듈이 available에 없다: {mod}"))
    return issues


def migration_summary(p: Project) -> list:
    blocks = p.migration.get("blocks") or {}
    counts = {"complete": 0, "partial": 0, "pending": 0, "dropped": 0}
    for meta in blocks.values():
        counts[meta.get("status", "pending")] = counts.get(meta.get("status", "pending"), 0) + 1
    lines = [
        "",
        "── 마이그레이션 현황 ──",
        f"  이전 완료 {counts['complete']} / 부분 {counts['partial']} / "
        f"미이전 {counts['pending']} / 폐기 {counts['dropped']}  (총 {len(blocks)} 블록)",
        f"  미이전 캐릭터 id {len(p.pending_ids)}건: {', '.join(sorted(p.pending_ids)) or '없음'}",
        f"  판단 보류 {len(p.migration.get('unresolved') or [])}건",
    ]
    for item in p.migration.get("unresolved") or []:
        lines.append(f"    - {item.get('source')}: {item.get('item')}")
    return lines


def run(state_path: Path | None, strict: bool = False) -> tuple[list, Project]:
    p = load_project(state_path=state_path)
    issues = []
    _, code_issues = collect_codes(p)
    issues += code_issues
    issues += check_characters(p)
    issues += check_roster_scope(p)
    issues += check_all_cast_bundle(p)
    issues += check_example_naming(p)
    issues += check_template_reuse(p)
    issues += check_name_collision(p)
    issues += check_phase_exclusivity(p)
    issues += check_gates(p)
    issues += check_facts(p, strict=strict)
    issues += check_relations(p)
    issues += check_stances(p)
    issues += check_teacher_relation(p)
    issues += check_runtime_priorities(p)
    issues += check_state(p)
    return issues, p


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", type=Path, default=None)
    ap.add_argument("--strict", action="store_true",
                    help="migration-map.pending_ids 를 무시하고 모두 에러로 처리")
    ap.add_argument("--report", type=Path, default=None,
                    help="결과를 파일로도 기록한다")
    args = ap.parse_args()

    try:
        issues, project = run(args.state, strict=args.strict)
    except BuildError as exc:
        print(f"[ERROR] {exc}")
        return 1

    errors = [i for i in issues if i.level == "error"]
    warns = [i for i in issues if i.level == "warn"]
    lines = [str(i) for i in issues]
    lines.append(f"\n검증 완료: 에러 {len(errors)}건, 경고 {len(warns)}건")
    lines += migration_summary(project)

    out = "\n".join(lines)
    print(out)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(out + "\n", encoding="utf-8")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
