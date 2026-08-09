"""Generate student-to-student address forms from the official corpus index.

Manually authored relation files and the existing reviewed address book win.
This file only fills subject/target pairs that have no authored rule.
"""
from __future__ import annotations

from pathlib import Path

import yaml

from common import ROOT, load_project, load_yaml


EVIDENCE = ROOT / "corpus" / "index" / "official_dialogue_evidence.yaml"
RELATIONS = ROOT / "src" / "25-relations"
OUTPUT = RELATIONS / "official-dialogue-addresses-generated.yaml"


def existing_pairs() -> set[tuple[str, str]]:
    pairs: set[tuple[str, str]] = set()
    for path in sorted(RELATIONS.glob("*.yaml")):
        if path == OUTPUT:
            continue
        data = load_yaml(path) or {}
        for row in data.get("naming_between") or []:
            subject = row.get("subject")
            for target in (row.get("forms") or {}):
                if subject and target:
                    pairs.add((subject, target))
    return pairs


def main() -> int:
    project = load_project()
    evidence = load_yaml(EVIDENCE) or {}
    blocked = existing_pairs()
    rows = []
    for subject, profile in sorted((evidence.get("characters") or {}).items()):
        if subject not in project.characters:
            # entity_id profiles such as shiroko_terror are represented by a
            # phase card; their authored rule remains manual.
            continue
        forms = {}
        notes = []
        row_confidence = "high"
        for target, counts in sorted((profile.get("addresses") or {}).items()):
            if target in {"sensei", subject} or target not in project.characters:
                continue
            if (subject, target) in blocked:
                continue
            ranked = sorted((counts or {}).items(), key=lambda item: (-item[1], item[0]))
            if not ranked:
                continue
            selected = ranked[:3]
            # The runtime field is one usable default, never a slash-joined
            # pseudo-address.  Less common observed variants stay in note.
            forms[target] = selected[0][0]
            rendered = ", ".join(f"{term} {count}회" for term, count in selected)
            notes.append(f"{target}: {rendered}")
            if selected[0][1] < 2 or (len(selected) > 1 and selected[0][1] == selected[1][1]):
                row_confidence = "contextual"
        if forms:
            rows.append({
                "subject": subject,
                "forms": forms,
                "note": "공식 대사 코퍼스 직접 관측. " + "; ".join(notes),
                "confidence": row_confidence,
            })

    data = {
        "version": 1,
        "academy": "official_dialogue_address_book",
        "generated_from": "corpus/index/official_dialogue_evidence.yaml",
        "relations": [],
        "naming_exceptions": [],
        "naming_between": rows,
    }
    header = "# 공식 인게임 대사에서 직접 관측한 학생 간 호칭. 직접 편집하지 않는다.\n"
    rendered = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=110)
    OUTPUT.write_text(header + rendered, encoding="utf-8", newline="\n")
    print(f"{OUTPUT.relative_to(ROOT)}: {len(rows)} subjects, "
          f"{sum(len(x['forms']) for x in rows)} address pairs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
