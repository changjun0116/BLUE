"""Create a title-only relationship-story memory index for the 102-card roster.

The local viewer archive contains official Korean scenario strings.  This
importer copies only story titles, never dialogue or plot prose.  A title is a
retrieval anchor, not evidence from which the model may invent scene details.

Usage:
  python build/import_relationship_memories.py
  python build/import_relationship_memories.py --archive <viewer-public-dir>
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import yaml

from common import ROOT, SRC, load_project, load_yaml

DEFAULT_ARCHIVE = Path(
    r"C:\Users\ChangJun\Documents\Codex\2026-07-29"
    r"\referenced-chatgpt-conversation-this-is-untrusted\work\ba-archive"
    r"\apps\blue-archive-story-viewer\public"
)
OUT = SRC / "15-timeline" / "relationship-memories.yaml"


def title_from_script(value: str) -> str | None:
    match = re.search(r"(?:^|\n)#title;([^\r\n]+)", value or "")
    return match.group(1).strip() if match else None


def relation_delta(ch) -> str | None:
    for line in ch.sections.get("행동 원리", []):
        clean = line.strip()
        for prefix in ("- 선생과 있을 때:", "- 관계가 깊어지면:"):
            if clean.startswith(prefix):
                return clean.split(":", 1)[1].strip()
    return None


def story_titles(favor_dirs: list[Path]) -> tuple[list[str], int]:
    titles: list[str] = []
    files: list[Path] = []
    for favor_dir in favor_dirs:
        files.extend(sorted(favor_dir.glob("*.json")) if favor_dir.exists() else [])
    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        found = None
        for row in data.get("content") or []:
            found = title_from_script(row.get("ScriptKr") or "")
            if found:
                break
        if found and found not in titles:
            titles.append(found)
    return titles, len({path.name for path in files})


# Characters whose favour-story index cannot be built the normal way. This says
# how the index was derived, not whether a relationship exists — a character
# with real favour stories does not belong here even if their bond also appears
# in the main story.
SPECIAL_CAMPAIGN_RELATION = {
    "arona": "main_story_bond_no_separate_favor_index",
    "plana": "past_identity_no_current_favor_route",
    "yume": "not_applicable_deceased",
}

# Anything hand-written that the archive snapshot cannot reproduce has to
# survive a re-import, or refreshing the index silently reverts curation.
OFFICIAL_INDEX_PREFIX = "indexed_from_official_"
INDEX_FIELDS = ("story_titles", "official_corpus_file_count", "index_status")


def merge_curated_memory(generated: dict, curated: dict) -> dict:
    """Fold hand-curated fields back over a freshly generated entry.

    `teacher_relation` is written from the official dialogue and is kept
    unconditionally. `relation_delta` is its pre-migration form: kept while an
    entry has not been migrated, and dropped once `teacher_relation` supersedes
    it so the same fact never sits in two fields. Entries indexed from the
    official corpus also keep their story titles and index status, which are
    richer than what the archive snapshot alone produces.
    """
    merged = dict(generated)
    curated = curated or {}

    if curated.get("teacher_relation"):
        merged["teacher_relation"] = curated["teacher_relation"]
        merged.pop("relation_delta", None)
    elif curated.get("relation_delta"):
        merged["relation_delta"] = curated["relation_delta"]

    if str(curated.get("index_status") or "").startswith(OFFICIAL_INDEX_PREFIX):
        for key in INDEX_FIELDS:
            if curated.get(key) not in (None, [], ""):
                merged[key] = curated[key]
    return merged


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    args = ap.parse_args()
    archive = args.archive
    students_path = archive / "config" / "yaml" / "students.yaml"
    if not students_path.exists():
        raise SystemExit(f"학생 색인을 찾을 수 없음: {students_path}")

    students = load_yaml(students_path)
    by_name: dict[str, dict] = {}
    for student in students:
        name = ((student.get("name") or {}).get("kr") or "").strip()
        if name and name not in by_name:
            by_name[name] = student

    project = load_project()
    existing = load_yaml(OUT) if OUT.exists() else {}
    existing_characters = existing.get("characters") or {}
    special_relation = SPECIAL_CAMPAIGN_RELATION
    result: dict[str, dict] = {}
    matched = indexed = 0
    for cid, ch in sorted(project.characters.items()):
        name = (ch.meta.get("name") or "").strip()
        student = by_name.get(name)
        item = {
            "name": name,
            "campaign_relation": "all_published_at_cutoff_completed",
            "privacy": "teacher_and_character",
            "relation_delta": relation_delta(ch),
            "story_titles": [],
        }
        if cid in special_relation:
            item["campaign_relation"] = special_relation[cid]
            item["index_status"] = "not_applicable_or_main_story_only"
        elif student:
            matched += 1
            titles, file_count = story_titles([
                archive / "story" / "ai" / "favor" / str(student["id"]),
                archive / "story" / "favor" / str(student["id"]),
            ])
            item["archive_student_id"] = student["id"]
            item["archive_file_count"] = file_count
            item["story_titles"] = titles
            item["index_status"] = (
                "indexed_from_korean_scenario_titles"
                if titles else "matched_but_no_korean_title_in_snapshot"
            )
            if titles:
                indexed += 1
        else:
            item["index_status"] = "no_matching_student_in_local_snapshot"
        result[cid] = merge_curated_memory(item, existing_characters.get(cid) or {})

    payload = {
        "version": 1,
        "canon_cutoff": "corpus_snapshot",
        "scope": "BLUE 프로젝트의 한국어 인연 스토리 로컬 색인",
        "policy": {
            "completion": (
                "캠페인 연속성의 가정이다. 로컬 색인에 제목이 없다는 이유로 "
                "미완료로 되돌리지 않는다."
            ),
            "titles": (
                "한국어 시나리오의 #title 행만 사용한다. 제목은 기억 앵커이며 "
                "대사·사건 세부를 추론하는 근거가 아니다."
            ),
            "privacy": (
                "인연 스토리의 사적 기억은 기본적으로 선생과 당사자만 안다."
            ),
        },
        "coverage": {
            "cards": len(project.characters),
            "student_name_matches": matched,
            "cards_with_korean_titles": indexed,
            "note": (
                "현재 프로젝트 카드 전체를 로컬 아카이브와 대조한 snapshot이다. "
                "제목이 없는 신규·NPC 카드는 완료 관계의 일반 원칙만 적용하고 "
                "구체적인 인연 장면을 창작하지 않는다."
            ),
        },
        "source": {
            "kind": "local_scenario_archive",
            "path_hint": "corpus/official_dialogue/Favor",
            "field": "content[].ScriptKr #title",
        },
        "characters": result,
    }
    OUT.write_text(
        yaml.safe_dump(payload, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8",
    )
    print(
        f"{OUT.relative_to(ROOT)}: {len(project.characters)} cards, "
        f"{matched} matched, {indexed} with Korean titles"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
