"""Build a reviewable Event-story cast and co-occurrence report.

The official dialogue manifest is the parsing SSOT.  This report narrows it to
Event stories and records who speaks, where they appear, and which characters
share documents.  It supports relationship and everyday-RP review without
turning mere co-occurrence into a semantic relationship claim.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import yaml

from common import ROOT, load_project


MANIFEST = ROOT / "corpus" / "index" / "official_dialogue_manifest.jsonl"
OUT = ROOT / "corpus" / "index" / "event_dialogue_report.yaml"


def sorted_counter(counter: Counter, limit: int | None = None) -> dict:
    items = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
    if limit is not None:
        items = items[:limit]
    return dict(items)


def main() -> int:
    project = load_project()
    names = {
        cid: str(ch.meta.get("name") or cid)
        for cid, ch in project.characters.items()
    }
    per_character = defaultdict(lambda: {
        "lines": 0,
        "documents": 0,
        "collections": Counter(),
        "coactors": Counter(),
    })
    per_collection = defaultdict(lambda: {
        "documents": 0,
        "lines": Counter(),
        "characters": set(),
    })
    pair_documents = Counter()
    event_documents = 0

    for raw in MANIFEST.read_text(encoding="utf-8").splitlines():
        record = json.loads(raw)
        if record.get("category") != "Event":
            continue
        event_documents += 1
        collection = str(record.get("collection") or "")
        mapped = {
            str(cid): int(count)
            for cid, count in (record.get("characters") or {}).items()
        }
        cast = sorted(mapped)
        bucket = per_collection[collection]
        bucket["documents"] += 1
        bucket["characters"].update(cast)
        bucket["lines"].update(mapped)

        for cid, count in mapped.items():
            item = per_character[cid]
            item["lines"] += count
            item["documents"] += 1
            item["collections"][collection] += 1
            item["coactors"].update(x for x in cast if x != cid)
        for left, right in combinations(cast, 2):
            pair_documents[(left, right)] += 1

    characters = {}
    for cid, item in sorted(per_character.items()):
        characters[cid] = {
            "name": names.get(cid, cid),
            "line_count": item["lines"],
            "document_count": item["documents"],
            "collections": sorted_counter(item["collections"]),
            "frequent_coactors": sorted_counter(item["coactors"], 12),
        }

    collections = {}
    for collection, item in sorted(per_collection.items()):
        collections[collection] = {
            "document_count": item["documents"],
            "character_count": len(item["characters"]),
            "top_characters_by_lines": sorted_counter(item["lines"], 20),
        }

    pairs = [
        {
            "characters": [left, right],
            "names": [names.get(left, left), names.get(right, right)],
            "shared_documents": count,
        }
        for (left, right), count in sorted(
            pair_documents.items(), key=lambda item: (-item[1], item[0])
        )
    ]
    payload = {
        "version": 1,
        "source": "corpus/index/official_dialogue_manifest.jsonl",
        "warning": "공동 출연은 관계 의미를 자동 확정하지 않는다. 원문 검토용 후보 데이터다.",
        "event_document_count": event_documents,
        "event_collection_count": len(collections),
        "mapped_character_count": len(characters),
        "characters": characters,
        "collections": collections,
        "coappearance_pairs": pairs,
    }
    OUT.write_text(
        yaml.safe_dump(payload, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8",
        newline="\n",
    )
    print(f"{OUT.relative_to(ROOT)}: {event_documents} documents, "
          f"{len(collections)} collections, {len(characters)} characters, "
          f"{len(pairs)} coappearance pairs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
