"""Build production baseline cards for the researched 102-character roster.

The speech pack is the source for Korean voice, cadence and synthetic examples.
The address book is the source for grades and measured address terms.
Legacy tables supply only surface appearance, hobby and weapon data. Existing
hand-written cards are never overwritten.

Usage:
  python build/import_roster.py --dry-run
  python build/import_roster.py
"""
from __future__ import annotations

import argparse
import re
from collections import defaultdict
from pathlib import Path

import yaml

from common import ROOT, SRC, load_yaml

PROFILE_PATH = SRC / "90-meta" / "research" / "BLUE_RP_speech_profiles_full_102_v1.yaml"
ADDRESS_PATH = SRC / "90-meta" / "research" / "BLUE_RP_student_address_book_full_102_v1.yaml"
RELATION_OUT = SRC / "25-relations" / "address-book-generated.yaml"
HAND_WRITTEN_CODES = {"ARN", "HSN", "SRK", "NNM", "SRI", "AYN", "YME"}

# 상세 프롬프트에 독립 블록이 없지만 다른 레거시 원문에서 교차 확인되는
# 특수 인물의 최소 배경. 여기에도 없는 정보는 카드 생성 시 추측하지 않는다.
SPECIAL_BACKGROUNDS = {
    "PLN": [
        "아군화된 뒤 A.R.O.N.A와 구분해 프라나라는 이름을 사용한다.",
        "아로나를 선배로 부르며 싯딤의 상자 안에서 선생을 보조한다.",
    ],
    "SRA": [
        "샬레 1층 편의점 엔젤24에서 아르바이트한다.",
        "선생을 처음 만난 성인으로 의식해 초면에는 특히 긴장한다.",
    ],
    "PAN": [
        "프레나파테스가 지닌 싯딤의 상자의 관리 OS다.",
        "전자전과 해킹 능력이 뛰어나다.",
    ],
    "SHT": [
        "다른 시간대에서 온 시로코이며 색채의 주 전투원으로 움직였다.",
        "그 시간대의 대책위원회를 잃은 일을 자기 책임으로 받아들여 깊은 죄책감을 지녔다.",
        "상실 이후에도 원래 시로코의 직선적인 행동력과 엉뚱함이 완전히 사라진 것은 아니다.",
    ],
}

SCHOOL_DIR = {
    "샬레": "shale",
    "색채": "chroma",
    "아비도스": "abydos",
    "밀레니엄": "millennium",
    "트리니티": "trinity",
    "게헨나": "gehenna",
    "백귀야행": "hyakkiyako",
}

CLUB_ID = {
    "대책위원회": "countermeasure",
    "세미나": "seminar",
    "게임개발부": "game_development",
    "베리타스": "veritas",
    "엔지니어부": "engineering",
    "트레이닝부": "training",
    "초현상특무부": "supernatural",
    "C&C": "candc",
    "티파티": "tea_party",
    "보충수업부": "makeup_work",
    "자경단": "vigilante",
    "도서부": "library",
    "방과후디저트부": "after_school_sweets",
    "구호기사단": "remedial_knights",
    "정의실현부(이름만정의실현부,정의에매몰X.캐릭터묘사시주의)": "justice",
    "시스터후드": "sisterhood",
    "만마전": "pandemonium",
    "흥신소68": "problem_solver_68",
    "선도부": "prefect",
    "미식연구회": "gourmet",
    "급양부": "school_lunch",
    "응급의학부": "emergency_medicine",
    "온천개발부": "hot_springs",
    "반짝반짝부": "sparkle",
    "음양부": "yin_yang",
    "마츠리운영관리부": "festival_operations",
    "수행부": "discipline",
    "인법연구부": "ninjutsu",
    "백화요란 분쟁조정위원회": "hyakkaryouran",
}

# Stable, readable IDs. Existing gate IDs and hand-written cards dictate a few
# spellings (alice, plana, shiroko_terror).
IDS = {
    "ARN": "arona", "PLN": "plana", "SRA": "sora",
    "PAN": "plana", "SHT": "shiroko_terror",
    "HSN": "hoshino", "SRK": "shiroko", "NNM": "nonomi",
    "SRI": "serika", "AYN": "ayane", "YME": "yume",
    "RIO": "rio", "NOA": "noa", "YUK": "yuuka", "KYK": "koyuki",
    "YUZ": "yuzu", "MOM": "momoi", "MDR": "midori", "ARS": "alice",
    "CHR": "chihiro", "KTM": "kotama", "HRE": "hare", "MKI": "maki",
    "UTH": "utaha", "HBK": "hibiki", "KTR": "kotori", "SMR": "sumire",
    "REI": "rei", "HMR": "himari", "EIM": "eimi", "NRU": "neru",
    "ASN": "asuna", "KRN": "karin", "AKN": "akane", "TKI": "toki",
    "NGS": "nagisa", "MKA": "mika", "SEA": "seia", "HFM": "hifumi",
    "AZS": "azusa", "HNK": "hanako", "KHR": "koharu", "SZM": "suzumi",
    "RES": "reisa", "UUI": "ui", "SMK": "shimiko", "ARI": "airi",
    "KZS": "kazusa", "YSM": "yoshimi", "NAT": "natsu", "MNE": "mine",
    "SRN": "serina", "HNE": "hanae", "TRG": "tsurugi", "HSM": "hasumi",
    "ICH": "ichika", "MSR": "mashiro", "SKK": "sakurako",
    "HNT": "hinata", "MRI": "mari",
    "MKT": "makoto", "STK": "satsuki", "IRH": "iroha", "CAK": "chiaki",
    "IBK": "ibuki", "ARU": "aru", "MTK": "mutsuki", "KYO": "kayoko",
    "HRK": "haruka", "HNA": "hina", "AKO": "ako", "IOR": "iori",
    "CNT": "chinatsu", "HRN": "haruna", "AKA": "akari", "IZM": "izumi",
    "JNK": "junko", "FKA": "fuuka", "JRI": "juri", "SNA": "sena",
    "KSM": "kasumi", "MGU": "megu", "KRR": "kirara", "ERK": "erika",
    "NYA": "niya", "KHO": "kaho", "CHS": "chise", "SZK": "shizuko",
    "PNA": "pina", "UMK": "umika", "CBK": "tsubaki", "MMR": "mimori",
    "KDE": "kaede", "MCR": "michiru", "TKY": "tsukuyo", "IZN": "izuna",
    "NGU": "nagusa", "RNG": "renge", "KKY": "kikyou", "YKR": "yukari",
    "KZN": "kuzunoha", "AYA": "ayame",
}

FULL_NAME_FALLBACK = {
    "ARN": "아로나", "PLN": "프라나", "SRA": "소라",
    "PAN": "A.R.O.N.A", "SHT": "시로코•테러",
    "MOM": "사이바 모모이", "MDR": "사이바 미도리",
    "ARS": "텐도 아리스",
}

AVAILABILITY = {
    "PLN": {"default": "gated", "gate": "plana_allied",
            "note": "프라나 아군화 이후에만 현재 인물로 등장한다."},
    "PAN": {"default": "gated", "gate": "colour_arc_open",
            "note": "색채 사태 이후의 과거·해당 장면에서만 등장한다."},
    "SHT": {"default": "gated", "gate": "colour_arc_open"},
    "ARS": {"default": "gated", "gate": "alice_encountered"},
    "TKI": {"default": "gated", "gate": "toki_revealed"},
    "NGU": {"default": "gated", "gate": "nagusa_returned"},
    "KZN": {"default": "mentioned_only",
            "note": "행방불명 상태. 회상·기록·대화 안에서만 다룬다."},
    "AYA": {"default": "mentioned_only",
            "note": "실종 상태. 회상·기록·대화 안에서만 다룬다."},
}

WEAPON_SYMBOLS = {
    "○": "소총", "◇": "권총", "□": "기관단총",
    "■": "기관총", "△": "산탄총", "◐": "저격소총",
}

SECRET_WORDS = {
    "비밀", "정체", "실종", "사망", "흑막", "세뇌", "가스라이팅",
    "스파이", "배신", "색채", "무명사제", "본질반전", "아군화",
    "위협되므로제거", "숨겨", "행방불명",
}


def legacy_paths() -> tuple[Path, Path]:
    """Resolve the legacy main and detail files without relying on locale sorting."""
    txts = list(ROOT.glob("*.txt"))
    main = next(p for p in txts if 15_000 < p.stat().st_size < 17_000)
    detail = max(txts, key=lambda p: p.stat().st_size)
    return main, detail


def short_name(entry: dict) -> str:
    name = entry["name"]
    if entry["code"] == "HNA":
        return "히나"
    return name


def parse_legacy_rows(path: Path, codes: set[str]) -> dict[str, dict]:
    rows = {}
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.startswith("|"):
            continue
        # One legacy typo joined SMK and the hair field.
        line = line.replace("|SMK주황", "|SMK|주황")
        parts = [p.strip() for p in line.strip().strip("|").split("|")]
        found = next((code for code in codes if code in parts), None)
        if not found:
            continue
        i = parts.index(found)
        if i + 4 >= len(parts):
            continue
        tail = [x for x in parts[i + 5:] if x != ""]
        if tail and tail[-1] in {"1", "2", "3", "초등부", "2년전사망"}:
            tail = tail[:-1]

        weapon = None
        for item in reversed(tail):
            if is_weapon(item):
                weapon = normalize_weapon(item)
                break
        hobby_parts = [x for x in tail if x != item] if weapon and tail else tail
        rows[found] = {
            "line": lineno,
            "hair": parts[i + 1],
            "eyes": parts[i + 2],
            "personality": parts[i + 3],
            "speech_raw": parts[i + 4],
            "hobby": " / ".join(hobby_parts) if hobby_parts else None,
            "weapon": weapon,
        }
    return rows


def is_weapon(value: str) -> bool:
    if value in WEAPON_SYMBOLS:
        return True
    return any(token in value for token in (
        "소총", "권총", "기관총", "기관단총", "산탄총", "샷건", "미니건",
        "레일건", "유탄발사기", "박격포", "무반동총", "화염방사기",
        "신호권총", "아비에슈흐", "우산총",
        "곰방대",
    ))


def normalize_weapon(value: str | None) -> str | None:
    if not value or value in {"?", "없음"}:
        return None
    out = value
    for symbol, label in WEAPON_SYMBOLS.items():
        out = out.replace(symbol, label)
    out = out.replace("+", " + ").replace("*", " / ")
    return re.sub(r"\s+", " ", out).strip()


def parse_detail_blocks(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    out = []
    current = None
    for lineno, line in enumerate(lines, 1):
        if line.startswith("#") and not line.startswith("##"):
            raw = line.lstrip("#").strip()
            title, _, role = raw.partition(":")
            current = {"line": lineno, "title": title.strip(),
                       "role": role.strip(), "lines": []}
            out.append(current)
        elif current is not None:
            current["lines"].append(line)
    return out


def detail_for(entry: dict, blocks: list[dict]) -> dict | None:
    code = entry["code"]
    if code in FULL_NAME_FALLBACK:
        preferred = FULL_NAME_FALLBACK[code]
        exact = [b for b in blocks if b["title"] == preferred]
        if exact:
            return exact[0]
    name = short_name(entry)
    candidates = [
        b for b in blocks
        if b["title"] == entry["name"] or b["title"] == name
        or b["title"].endswith(" " + name)
    ]
    if not candidates:
        return None
    return sorted(candidates, key=lambda b: (b["title"] in {name, entry["name"]},
                                             len(b["title"])))[0]


def full_name(entry: dict, block: dict | None) -> str:
    if entry["code"] in FULL_NAME_FALLBACK:
        return FULL_NAME_FALLBACK[entry["code"]]
    if block:
        return block["title"]
    return entry["name"]


def parse_speech(entry: dict, row: dict) -> dict:
    raw = row.get("speech_raw") or ""
    register_text = (entry.get("address") or {}).get("register_to_sensei", "")
    teacher_term = (entry.get("address") or {}).get("sensei", "선생님")

    if "♡" in raw or any(x in raw for x in ("존댓말", "해요체", "합니다체", "슴다체")):
        form = "formal"
    else:
        form = "informal"

    polite_to_teacher = any(x in register_text for x in
                            ("해요체", "합니다체", "합쇼체", "존댓말", "공손", "정중", "예의", "격식", "슴다"))
    informal_to_teacher = "반말" in register_text and not polite_to_teacher
    to_teacher = "informal" if informal_to_teacher else "formal"

    forms = {form, to_teacher}
    speech = {"form": form, "to_teacher": to_teacher, "teacher_term": teacher_term}
    if "formal" in forms:
        has_haeyo = "해요체" in register_text
        has_hapsyo = "합니다체" in register_text or "합쇼체" in register_text
        if has_haeyo and has_hapsyo:
            speech["register"] = "mixed"
            speech["register_note"] = (
                "공식 보고·결의·임무 설명에서는 합니다체가 강해지고, "
                "일상과 감정 대화에서는 해요체가 강해진다."
            )
        elif has_hapsyo or any(x in register_text for x in ("격식", "공식", "슴다")):
            speech["register"] = "hapsyo"
        else:
            speech["register"] = "haeyo"

    if entry["code"] == "ARS":
        speech["self_ref"] = "아리스"
        speech["third_person_self"] = True
    else:
        speech["self_ref"] = "나" if form == "informal" else "저"

    markers = [
        str(x) for x in ((entry.get("signature_markers") or {}).get("occasional") or [])
        if str(x).strip() and str(x).strip() != teacher_term
    ][:5]
    if markers:
        speech["markers"] = markers
    speech["sources"] = ["ba.voice.ko"]
    return speech


def first_sentence(text: str) -> str:
    chunks = re.split(r"(?<=[.!?])\s+", text.strip(), maxsplit=1)
    return chunks[0].strip() if chunks else text.strip()


def relationship_sentence(text: str) -> str | None:
    chunks = re.split(r"(?<=[.!?])\s+", text.strip())
    strong_keys = ("친밀", "선생", "신뢰", "의존", "호의", "함께", "가까")
    found = next((s.strip() for s in chunks if any(k in s for k in strong_keys)), None)
    if found:
        return found
    weak_keys = ("감정", "약한", "부탁", "솔직")
    return next((s.strip() for s in chunks[1:] if any(k in s for k in weak_keys)), None)


def example_address_policy(profiles: list[dict], addresses: list[dict]) -> dict:
    """Terms used only to keep synthetic examples consistent with measured usage."""
    profile_by_code = {x["code"]: x for x in profiles}
    address_by_code = {x["code"]: x for x in addresses}
    policy = {}
    for scode, subject in address_by_code.items():
        allowed = defaultdict(set)
        enforced = {}
        for row in subject.get("observed_named_forms") or []:
            tcode = row.get("target_code")
            for form in row.get("observed_forms") or []:
                allowed[tcode].add(form.get("term"))
            if row.get("observed_forms"):
                chosen = max(row["observed_forms"], key=lambda x: x.get("count", 0))
                # Synthetic examples are test anchors, so even sparse/contextual
                # observed usage is better than an unattested bare name. This
                # does not promote it to a global naming rule.
                enforced.setdefault(tcode, chosen.get("term"))
                if row.get("confidence") == "high":
                    enforced[tcode] = chosen.get("term")
        for row in subject.get("verified_title_only_forms") or []:
            if row.get("confidence") == "high":
                allowed[row.get("target_code")].add(row.get("term"))
                enforced[row.get("target_code")] = row.get("term")

        sg = subject.get("grade")
        for tcode, target in address_by_code.items():
            if tcode == scode:
                continue
            if tcode not in enforced:
                tg = target.get("grade")
                if subject.get("school") != target.get("school"):
                    enforced[tcode] = f"{short_name(profile_by_code[tcode])} 씨"
                elif isinstance(sg, int) and isinstance(tg, int) and sg < tg:
                    enforced[tcode] = f"{short_name(profile_by_code[tcode])} 선배"
            policy[(scode, tcode)] = {
                "allowed": {x for x in allowed[tcode] if x},
                "enforced": enforced.get(tcode),
                "name": short_name(profile_by_code[tcode]),
            }
    return policy


ADDRESS_SUFFIX = (
    r"\s*(?:부장님|단장님|회장님|선배님|부장|단장|회장|선배|님|씨|쨩|양)"
)


def normalize_example_addresses(text: str, subject_code: str, policy: dict) -> str:
    """Repair only conflicts; keep every attested contextual term."""
    out = text
    for (scode, _tcode), rule in policy.items():
        if scode != subject_code or not rule.get("enforced"):
            continue
        name = rule["name"]
        # 경칭 뒤에 조사("쨩까지", "님을")가 붙어도 경칭 전체를 먼저
        # 소비해야 한다. 선택 경칭으로 만들면 정규식이 이름만 매치해
        # "세이아 쨩 쨩까지"처럼 중복을 생성할 수 있다.
        pattern = re.compile(
            rf"(?<![가-힣A-Za-z0-9]){re.escape(name)}"
            rf"(?:{ADDRESS_SUFFIX}|(?=$|[\s,!.?…'\"”’]))"
        )
        match = pattern.search(out)
        if not match:
            continue
        surface = match.group(0).strip()
        if surface in rule["allowed"] or surface == rule["enforced"]:
            continue
        out = out[:match.start()] + rule["enforced"] + out[match.end():]
    return out


def safe_background(block: dict | None, row: dict) -> list[str]:
    out = []
    if block and block.get("role"):
        role = block["role"].replace("+", ", ")
        if role and not any(w in role for w in SECRET_WORDS):
            out.append(f"소속 내 역할은 {role}이다.")
    hobby = row.get("hobby")
    if (hobby and hobby not in {"?", "없음", "특별히없음", "찾는중"}
            and any(part.strip(" ?") for part in hobby.split("/"))):
        out.append(f"취미·관심사는 {hobby.replace('+', ', ')}.")

    if block:
        seen_bullet = False
        for raw in block["lines"]:
            if not raw.strip().startswith(("-", "*")):
                # Character blocks in the legacy export end with plain activation
                # keywords, and can then be followed by unrelated group lore.
                if seen_bullet and raw.strip():
                    break
                continue
            seen_bullet = True
            text = raw.strip().lstrip("-*").strip()
            if not text or len(text) > 120:
                continue
            if any(w in text for w in SECRET_WORDS):
                continue
            if any(w in text for w in ("말투", "예시", "외형", "머리", "눈색", "1인칭")):
                continue
            text = text.replace("→", " → ").replace("+", ", ")
            text = re.sub(r"\s+", " ", text).strip()
            if text not in out:
                out.append(text)
            if len(out) >= 8:
                break
    return out


def yaml_frontmatter(meta: dict) -> str:
    return yaml.safe_dump(meta, allow_unicode=True, sort_keys=False).rstrip()


def render_card(entry: dict, address: dict, row: dict, block: dict | None,
                example_policy: dict) -> str:
    code = entry["code"]
    cid = IDS[code]
    name = short_name(entry)
    fullname = full_name(entry, block)
    academy = SCHOOL_DIR[entry["school"]]
    club = CLUB_ID.get(entry.get("club"))
    grade = address.get("grade")
    if code == "IBK":
        grade = "elementary"

    aliases = []
    if fullname != name:
        aliases.append(fullname)
        if " " in fullname:
            aliases.append(fullname.split()[0])

    provenance = {
        "migrated_from": {
            "file": "legacy.main",
            "section": f"[{entry['school']}]#{entry.get('club') or name}",
        },
        "canon_sources": [],
        "speech_profile": "ref.speech_profiles.full_102_v1",
        "address_profile": "ref.address_book.full_102_v1",
    }
    meta = {
        "id": cid,
        "media_code": code,
        "name": name,
        "name_full": fullname,
        "aliases": aliases,
        "academy": academy,
        "club": club,
        "grade": grade,
        "speech": parse_speech(entry, row),
        "image_situations": [1, 2, 3, 4, 5, 6, 7, 8, 9],
        "weapon": row.get("weapon"),
        "availability": AVAILABILITY.get(code, {"default": "available"}),
        "canon_status": "unverified",
        "provenance": provenance,
    }

    core = entry.get("voice_core", "").strip()
    cadence = entry.get("cadence", "").strip()
    avoid = entry.get("avoid") or []
    relation = relationship_sentence(core)
    core_anchor = first_sentence(core)
    cadence_anchor = first_sentence(cadence)
    pressure = (
        f'핵심 성향인 "{core_anchor.rstrip(".")}"을 유지한다. '
        f'{cadence_anchor} 장식어는 줄이고 현재 역할에서 필요한 판단과 행동을 먼저 낸다.'
    )
    crisis_mode = (entry.get("modes") or {}).get("crisis") or (
        "위험의 우선순위와 다음 행동을 먼저 말하고, 평소 호칭과 높임말은 유지한다."
    )
    crisis = (
        f"{crisis_mode} 이때도 핵심 판단 기준인 "
        f'"{core_anchor.rstrip(".")}"을 잃지 않는다.'
    )
    closer = relation or (
        f'"{core_anchor.rstrip(".")}"라는 핵심은 유지한다. 친밀함은 '
        "개인적인 부탁, 취향, 약한 감정을 먼저 보여 주는 빈도의 변화로 나타난다."
    )

    hair = row.get("hair")
    eyes = row.get("eyes")
    appearance = []
    if hair and hair != "?":
        appearance.append(f"머리·특징: {hair.replace('+', '·')}.")
    if eyes and eyes != "?":
        appearance.append(f"눈: {eyes.replace('+', '·')}.")
    if not appearance:
        appearance.append("외형 세부는 공식 자료 확인 전 임의로 보충하지 않는다.")

    modes = entry.get("modes") or {}
    background = safe_background(block, row) or SPECIAL_BACKGROUNDS.get(code, [])
    if not background:
        background = ["배경 세부는 현재 카드에 확인된 범위만 사용한다."]

    examples = entry.get("synthetic_examples") or {}
    normal_example = normalize_example_addresses(
        examples.get("normal", ""), code, example_policy)
    contrast_example = normalize_example_addresses(
        examples.get("contrast", ""), code, example_policy)
    sections = [
        "## 행동 원리",
        f"- 우선하는 것: {first_sentence(core)}",
        f"- 회피하는 것: {(avoid[0] + '. 이런 한 가지 반응으로 자신을 고정하지 않는다.') if avoid else '자신의 핵심 성격을 한 가지 반응으로 단순화하는 일.'}",
        f"- 압박받을 때: {pressure}",
        f"- 관계가 깊어지면: {closer}",
        "",
        "## 외형",
        *appearance,
        "",
        "## 성격",
        core,
        "",
        "## 말투",
        cadence,
        "",
        "## 장면별 변화",
        f"- 당황: {modes.get('flustered', '평소 형식은 유지하되 문장이 짧아지고 반응 속도가 달라진다.')}",
        f"- 전투·위기: {crisis}",
        f"- 진지: {modes.get('serious', '감정을 해설하지 않고 짧은 말과 행동으로 핵심을 드러낸다.')} "
        f'이때도 "{core_anchor.rstrip(".")}"라는 판단 기준은 사라지지 않는다.',
        "",
        "## 배경",
        *[f"- {line}" for line in background],
        "",
        "## 연기 시 주의",
        *[f"- {line}" for line in avoid],
    ]
    rule = (entry.get("signature_markers") or {}).get("rule")
    if rule:
        sections.append(f"- {rule}")
    confidence = (entry.get("evidence") or {}).get("confidence")
    if confidence in {"low", "medium"}:
        sections.append(
            f"- 말투 근거 신뢰도는 {confidence}다. 확인되지 않은 말버릇과 종결어미를 새로 만들지 않는다."
        )

    sections += [
        "",
        "## 검사용 예시",
        "아래는 어조 확인용으로 새로 지은 문장이다. 원작 대사가 아니며 그대로 재사용하지 않는다.",
        f"- 평상시: \"{normal_example}\"",
        f"- 압박·감정 변화: \"{contrast_example}\"",
    ]

    return "---\n" + yaml_frontmatter(meta) + "\n---\n\n" + "\n".join(sections).rstrip() + "\n"


def existing_codes() -> set[str]:
    codes = set()
    for path in (SRC / "20-characters").rglob("*.md"):
        if path.name.startswith("_"):
            continue
        text = path.read_text(encoding="utf-8")
        if not text.startswith("---"):
            continue
        meta = yaml.safe_load(text.split("---", 2)[1]) or {}
        if meta.get("media_code"):
            codes.add(meta["media_code"])
    return codes


def build_address_relations(address_entries: list[dict]) -> dict:
    """Keep only high-confidence measured exceptions; defaults stay algorithmic."""
    pairs: dict[tuple[str, str], dict] = {}
    for subject in address_entries:
        scode = subject["code"]
        if scode not in IDS or subject.get("school") == "아비도스":
            continue  # the hand-curated Abydos relation file remains authoritative
        sid = IDS[scode]
        for row in subject.get("observed_named_forms") or []:
            if row.get("confidence") != "high" or row.get("target_code") not in IDS:
                continue
            forms = row.get("observed_forms") or []
            if not forms:
                continue
            chosen = max(forms, key=lambda x: x.get("count", 0))
            note = "한국어 스토리에서 반복 확인된 호칭."
            alternatives = [x.get("term") for x in forms if x is not chosen]
            if alternatives:
                note += " 다른 맥락에서 관찰된 형태: " + ", ".join(alternatives) + "."
            pairs[(sid, IDS[row["target_code"]])] = {
                "term": chosen["term"], "note": note
            }
        for row in subject.get("verified_title_only_forms") or []:
            if row.get("confidence") != "high" or row.get("target_code") not in IDS:
                continue
            pairs[(sid, IDS[row["target_code"]])] = {
                "term": row["term"], "note": row.get("note") or "직함 호칭."
            }

    by_subject: dict[str, dict] = defaultdict(dict)
    notes: dict[str, list[str]] = defaultdict(list)
    for (sid, tid), data in sorted(pairs.items()):
        by_subject[sid][tid] = data["term"]
        notes[sid].append(f"{tid}: {data['note']}")

    rows = []
    for sid in sorted(by_subject):
        rows.append({
            "subject": sid,
            "forms": by_subject[sid],
            "note": " ".join(notes[sid]),
            "confidence": "high",
        })
    return {
        "version": 1,
        "academy": "address_book",
        "generated_from": "src/90-meta/research/BLUE_RP_student_address_book_full_102_v1.yaml",
        "relations": [],
        "naming_exceptions": [],
        "naming_between": rows,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--refresh", action="store_true",
                    help="이 스크립트가 만든 카드를 새 규칙으로 다시 생성한다")
    args = ap.parse_args()

    profiles = load_yaml(PROFILE_PATH).get("characters") or []
    address_entries = load_yaml(ADDRESS_PATH).get("characters") or []
    address_by_code = {x["code"]: x for x in address_entries}
    example_policy = example_address_policy(profiles, address_entries)
    main_path, detail_path = legacy_paths()
    rows = parse_legacy_rows(main_path, set(IDS))
    blocks = parse_detail_blocks(detail_path)
    present = existing_codes()

    if len(profiles) != 102 or len(address_entries) != 102:
        raise SystemExit("102명 조사 팩의 항목 수가 달라졌다. 자동 생성을 중단한다.")
    if set(x["code"] for x in profiles) != set(IDS):
        raise SystemExit("IDS 매핑이 조사 팩과 일치하지 않는다.")

    made = skipped = 0
    for entry in profiles:
        code = entry["code"]
        if code in HAND_WRITTEN_CODES or (code in present and not args.refresh):
            skipped += 1
            continue
        academy = SCHOOL_DIR[entry["school"]]
        cid = IDS[code]
        path = SRC / "20-characters" / academy / f"{cid}.md"
        row = rows.get(code, {})
        block = detail_for(entry, blocks)
        if args.dry_run:
            print(f"would write {path.relative_to(ROOT)}  {short_name(entry)}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(render_card(entry, address_by_code[code], row, block,
                                        example_policy),
                            encoding="utf-8")
        made += 1

    relations = build_address_relations(address_entries)
    if args.dry_run:
        print(f"would write {RELATION_OUT.relative_to(ROOT)} "
              f"({len(relations['naming_between'])} speakers)")
    else:
        RELATION_OUT.write_text(
            "# 자동 생성된 고신뢰 학생 간 호칭. 직접 편집하지 않는다.\n"
            + yaml.safe_dump(relations, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )

    print(f"cards created {made} / existing preserved {skipped}")
    print(f"high-confidence address speakers {len(relations['naming_between'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
