"""Generate character file skeletons from the 102-character speech pack.

  python3 build/import_speech.py --school 밀레니엄 --dry-run
  python3 build/import_speech.py --school 밀레니엄

Deliberately partial. The pack is strong on some fields and templated on others,
so this importer copies only what is genuinely per-character and leaves the rest
as explicit TODO markers for a human to write.

Copied from the pack
  address.sensei          -> speech.teacher_term  (cross-checked against measured counts)
  register_to_sensei      -> speech.form / register / register_note  (parsed, verify)
  signature_markers       -> speech.markers
  voice_core              -> ## 성격
  cadence                 -> ## 말투
  avoid                   -> ## 연기 시 주의
  synthetic_examples      -> ## 검사용 예시 (평상시·압박/감정 변화)
  modes.normal/flustered  -> ## 장면별 변화

NOT copied
  modes.crisis, modes.serious
      These are one identical template shared by all 102 entries. Importing them
      would give every character the same crisis behaviour, which defeats the
      purpose of the section. They are emitted as TODO.
  modes.normal when identical to voice_core
      True for all 102 entries. Emitting both is pure duplication.
  evidence statistics
      Kept in 90-meta/speech-evidence.yaml, not in the character file.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

from common import ROOT, SRC, load_yaml

PACK = SRC / "90-meta" / "research" / "BLUE_RP_speech_profiles_full_102_v1.yaml"

SCHOOL_DIR = {
    "샬레": "shale", "색채": "chroma", "아비도스": "abydos",
    "밀레니엄": "millennium", "트리니티": "trinity",
    "게헨나": "gehenna", "백귀야행": "hyakkiyako",
}

# register_to_sensei is free text (97 distinct values across 102 entries), so it
# cannot be trusted blindly. Parse conservatively and flag anything ambiguous.
def parse_register(raw: str) -> tuple[str, str | None, str | None]:
    """Return (form, register, note). note is None unless mixed."""
    r = raw or ""
    has_haeyo = "해요체" in r
    has_hapsyo = "합니다체" in r or "합쇼체" in r
    plain_polite = "존댓말" in r and not (has_haeyo or has_hapsyo)
    informal = "반말" in r

    if has_haeyo and has_hapsyo:
        return "formal", "mixed", "TODO: 무엇이 해요체와 합니다체를 가르는지 적는다"
    if has_haeyo:
        return "formal", "haeyo", None
    if has_hapsyo:
        return "formal", "hapsyo", None
    if plain_polite:
        return "formal", "haeyo", None      # 보수적 기본값. 반드시 확인할 것
    if informal:
        return "informal", None, None
    return "informal", None, None


def slugify(name: str, code: str) -> str:
    """Latin id from the code when the name is Korean-only."""
    return code.lower()


def render(entry: dict, ev: dict) -> str:
    code = entry["code"]
    name = entry["name"]
    form, register, reg_note = parse_register(entry["address"].get("register_to_sensei", ""))
    markers = (entry.get("signature_markers") or {}).get("occasional") or []
    modes = entry.get("modes") or {}
    examples = entry.get("synthetic_examples") or {}
    # v1 초기 팩과의 하위 호환. 새 팩에서는 synthetic_examples를 쓴다.
    normal_example = examples.get("normal") or entry.get("synthetic_example", "TODO")
    contrast_example = examples.get("contrast") or "TODO"
    e = ev.get(code, {})

    fm = {
        "id": f"TODO_{slugify(name, code)}",
        "media_code": code,
        "name": name,
        "name_full": f"TODO: 성+이름",
        "aliases": [],
        "academy": SCHOOL_DIR.get(entry["school"], entry["school"]),
        "club": entry.get("club"),
        "grade": "TODO",
        "speech": {
            "form": form,
            **({"register": register} if register else {}),
            **({"register_note": reg_note} if reg_note else {}),
            "to_teacher": form,
            "teacher_term": entry["address"]["sensei"],
            "self_ref": "TODO",
            "markers": markers,
            "sources": ["ba.voice.ko"],
        },
        "image_situations": [1, 2, 3, 4, 5, 6, 7, 8, 9],
        "weapon": "TODO",
        "availability": {"default": "available"},
        "canon_status": "unverified",
        "provenance": {
            "migrated_from": {"file": "legacy.main", "section": f"TODO: [{entry['school']}]"},
            "canon_sources": [],
        },
    }

    warn = []
    if e.get("mismatch"):
        warn.append(f"선생 호칭 검증: {e['mismatch']}")
    if e.get("unverifiable"):
        warn.append(f"선생 호칭 검증: {e['unverifiable']}")
    if (e.get("sample_lines") or 0) == 0:
        warn.append("보이스 표본 없음. 말투 계약 전체가 임시값이다")
    if e.get("confidence") in ("low", "medium"):
        warn.append(f"근거 신뢰도 {e['confidence']}")
    if reg_note:
        warn.append("존댓말 혼용. register_note 를 반드시 채운다")

    body = [
        "",
        "## 행동 원리",
        "TODO: 네 항목을 손으로 쓴다. 팩에는 이 정보가 없다.",
        "- 우선하는 것:",
        "- 회피하는 것:",
        "- 압박받을 때:",
        "- 관계가 깊어지면:",
        "",
        "## 외형",
        "TODO",
        "",
        "## 성격",
        entry.get("voice_core", "TODO"),
        "",
        "## 말투",
        entry.get("cadence", "TODO"),
        "",
        "## 장면별 변화",
        f"- 평상시: {modes.get('normal', 'TODO')}",
        f"- 당황: {modes.get('flustered', 'TODO')}",
        "- 전투·위기: TODO — 팩의 값이 102명 공용 템플릿이라 옮기지 않았다. 이 인물만의 변화를 쓴다.",
        "- 진지: TODO — 같은 이유.",
        "",
        "## 배경",
        "TODO",
        "",
        "## 연기 시 주의",
    ]
    for a in entry.get("avoid") or []:
        body.append(f"- {a}")
    rule = (entry.get("signature_markers") or {}).get("rule")
    if rule:
        body.append(f"- {rule}")
    body += [
        "",
        "## 검사용 예시",
        "아래는 어조 확인용으로 새로 지은 문장이다. 원작 대사가 아니며 그대로 재사용하지 않는다.",
        f"- 평상시: \"{normal_example}\"",
        f"- 압박·감정 변화: \"{contrast_example}\"",
    ]

    head = ["---", yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).rstrip(), "---"]
    if warn:
        head += ["", "<!-- runtime:skip -->"] + [f"> 확인 필요: {w}" for w in warn] + ["<!-- /runtime:skip -->"]
    return "\n".join(head + body) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--school", required=True, help="샬레 | 색채 | 아비도스 | 밀레니엄 | 트리니티 | 게헨나 | 백귀야행")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--overwrite", action="store_true", help="이미 있는 파일도 덮어쓴다")
    args = ap.parse_args()

    pack = load_yaml(PACK)
    ev = (load_yaml(SRC / "90-meta" / "speech-evidence.yaml").get("characters") or {})
    entries = [c for c in pack["characters"] if c["school"] == args.school]
    if not entries:
        print(f"'{args.school}' 에 해당하는 항목이 없다")
        return 1

    outdir = SRC / "20-characters" / SCHOOL_DIR.get(args.school, args.school)
    made = skipped = 0
    for entry in entries:
        path = outdir / f"{entry['code'].lower()}.md"
        exists = any(outdir.glob("*.md")) and any(
            entry["code"] == yaml.safe_load(p.read_text(encoding="utf-8").split("---")[1]).get("media_code")
            for p in outdir.glob("*.md"))
        if exists and not args.overwrite:
            skipped += 1
            continue
        if args.dry_run:
            print(f"  would write {path.relative_to(ROOT)}  ({entry['name']})")
        else:
            outdir.mkdir(parents=True, exist_ok=True)
            path.write_text(render(entry, ev), encoding="utf-8")
        made += 1

    print(f"\n{args.school}: 생성 {made} / 기존 유지 {skipped}")
    print("생성된 파일은 초안이다. TODO 를 채우기 전에는 번들에 넣지 않는다.")
    print("특히 ## 행동 원리 와 ## 장면별 변화 의 위기·진지 항목은 팩에 데이터가 없다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
