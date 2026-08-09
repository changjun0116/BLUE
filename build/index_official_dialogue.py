"""Index the user-supplied official Korean in-game dialogue corpus.

The raw files under ``corpus/official_dialogue`` are immutable inputs.  This
script writes derived, reviewable indexes under ``corpus/index``; it never
rewrites or renames the transcripts.

Usage:
    python build/index_official_dialogue.py
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import yaml

from common import ROOT, load_project


CORPUS = ROOT / "corpus" / "official_dialogue"
OUT = ROOT / "corpus" / "index"

LEADING_TAG_RE = re.compile(r"^(?:\[[^\]]+\]\s*)+")
CHOICE_RE = re.compile(r"^\[(?:s|ns)\d*\]\s*(.*)$")
BRANCH_RE = re.compile(r"^\[=>n?s\d*\]\s*$")
DIALOGUE_RE = re.compile(r"^([^:]{1,60}):\s*(.*)$")
RICH_TAG_RE = re.compile(r"\[[^\]]+\]")
TRAILING_TAG_RE = re.compile(r"(?:\s*\[[^\]]+\])+$")
TOKEN_RE = re.compile(r"[가-힣]{2,}|[A-Za-z]{3,}")
TEACHER_TERM_RE = re.compile(r"선생님|선생|주군|주인님|스승님|교관")

STOPWORDS = {
    "그리고", "그런데", "하지만", "그러니까", "그래서", "저기", "여기",
    "이제", "정말", "조금", "그냥", "뭔가", "이런", "저런", "그런",
    "하는", "있는", "없는", "같은", "것이", "것은", "것도", "거야",
    "거예요", "아니", "아니야", "아니요", "네가", "내가", "제가",
    "우리", "저희", "선생", "선생님", "합니다", "입니다", "있습니다",
}

ADDRESS_SUFFIXES = (
    "선배님", "선배", "후배", "회장님", "회장", "부장님", "부장", "대장님",
    "대장", "위원장님", "위원장", "실장님", "실장", "과장님", "과장",
    "쨩", "짱", "씨", "님", "양", "언니", "누나", "형", "오빠",
)

PRESENTATION_PREFIX_RE = re.compile(r"^(?:(?:통신|복면|알바|무소속|꼬마|샤인캣)\s*)+")


@dataclass(frozen=True)
class SpeakerMatch:
    character_id: str | None
    status: str
    candidates: tuple[str, ...] = ()


def normalize_label(value: str) -> str:
    return re.sub(r"[^0-9A-Za-z가-힣]", "", value).lower()


def clean_text(value: str) -> str:
    value = RICH_TAG_RE.sub("", value)
    value = TRAILING_TAG_RE.sub("", value)
    return re.sub(r"\s+", " ", value).strip()


def normalized_digest(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_aliases(project):
    aliases: dict[str, set[str]] = defaultdict(set)
    display_names: dict[str, str] = {}
    for cid, ch in project.characters.items():
        entity_id = ch.meta.get("entity_id") or cid
        display_names.setdefault(entity_id, ch.meta.get("name") or cid)
        values = {
            ch.meta.get("name"), ch.meta.get("name_full"),
            *(ch.meta.get("aliases") or []),
        }
        for value in values:
            if not isinstance(value, str) or not re.search(r"[가-힣]", value):
                continue
            norm = normalize_label(value)
            if len(norm) >= 1:
                aliases[norm].add(entity_id)
    return aliases, display_names


class SpeakerResolver:
    def __init__(self, aliases: dict[str, set[str]]):
        self.aliases = aliases
        self.ordered = sorted(aliases, key=len, reverse=True)

    def resolve(self, raw: str) -> SpeakerMatch:
        cleaned_raw = PRESENTATION_PREFIX_RE.sub("", raw.strip())
        norm = normalize_label(cleaned_raw)
        exact = self.aliases.get(norm)
        if exact:
            if len(exact) == 1:
                return SpeakerMatch(next(iter(exact)), "exact")
            return SpeakerMatch(None, "ambiguous", tuple(sorted(exact)))

        hits: list[tuple[int, str]] = []
        for alias in self.ordered:
            if not norm.startswith(alias):
                continue
            remainder = norm[len(alias):]
            if len(alias) == 1 and remainder:
                raw_remainder = cleaned_raw[1:]
                known_suffix = re.match(
                    r"^(?:ND|사복|수영복|교복|체육복|방한복|부상|통신|목소리)",
                    raw_remainder.strip(), re.IGNORECASE,
                )
                if not raw_remainder.startswith(" ") and not known_suffix:
                    continue
            # Portrait/costume suffixes are short.  A long remainder is more
            # likely another name that merely shares a prefix.
            if len(remainder) <= 12:
                hits.extend((len(alias), cid) for cid in self.aliases[alias])
        if not hits:
            return SpeakerMatch(None, "unresolved")
        longest = max(length for length, _ in hits)
        candidates = sorted({cid for length, cid in hits if length == longest})
        if len(candidates) == 1:
            return SpeakerMatch(candidates[0], "prefix")
        return SpeakerMatch(None, "ambiguous", tuple(candidates))


def strip_leading_tags(line: str) -> str:
    return LEADING_TAG_RE.sub("", line.strip())


def classify(line: str) -> tuple[str, str | None, str | None]:
    """Return (kind, speaker, payload)."""
    text = line.strip()
    if not text:
        return "blank", None, None
    choice = CHOICE_RE.match(text)
    if choice:
        return "choice", "teacher", clean_text(choice.group(1))
    if BRANCH_RE.match(text):
        return "branch", None, None
    if text.startswith("#"):
        return "location", None, text[1:].strip()
    if text.startswith("(") and text.endswith(")"):
        return "narration", None, clean_text(text)

    rest = strip_leading_tags(text)
    if not rest:
        return "directive", None, None
    match = DIALOGUE_RE.match(rest)
    if match:
        return "dialogue", match.group(1).strip(), clean_text(match.group(2))
    return "plain", None, clean_text(rest)


def detect_title(lines: list[str], fallback: str) -> str:
    for line in lines:
        kind, speaker, payload = classify(line)
        if kind == "plain" and payload and not payload.startswith("―"):
            return payload
        if kind == "dialogue" and speaker not in {"???", "선생", "선생님"}:
            # Some titles contain a colon (for example "ON AIR: 게헨나").
            if line.lstrip().startswith(("ON AIR", "RABBIT", "SRT")):
                return strip_leading_tags(line)
            break
        if kind in {"choice", "narration", "location"}:
            break
    return fallback


def opener(text: str) -> str | None:
    value = re.sub(r"^[\s\"'“”‘’―…⋯.!?,~]+", "", text)
    if not value:
        return None
    first = re.split(r"[\s,.!?…⋯~]+", value, maxsplit=1)[0]
    return first if 1 <= len(first) <= 15 else None


def ending(text: str) -> str | None:
    value = re.sub(r"[\s\"'“”‘’―…⋯.!?,~]+$", "", text)
    if not value:
        return None
    last = re.split(r"\s+", value)[-1]
    return last if 1 <= len(last) <= 20 else None


def source_family(category: str, collection: str) -> str:
    if category == "Event":
        return "ba.event"
    if category == "Favor":
        return "ba.relationship"
    if category == "Group":
        return "ba.group"
    if category == "Mini":
        return "ba.mini"
    if collection.startswith("1."):
        return "ba.main.v1"
    if collection.startswith("2."):
        return "ba.main.v2"
    if collection.startswith("3."):
        return "ba.main.v3"
    if collection.startswith("4."):
        return "ba.main.v4"
    if collection.startswith("5."):
        return "ba.main.v5"
    if collection.startswith("6."):
        return "ba.main.v6"
    if collection.startswith("Final."):
        return "ba.main.final"
    if collection.startswith("Ex. 데카그라마톤"):
        return "ba.main.ex_decagrammaton"
    if collection.startswith("0. 총학생회"):
        return "ba.main.part2.v0"
    return "ba.main.prologue"


def main() -> int:
    if not CORPUS.exists():
        raise SystemExit(f"missing corpus: {CORPUS}")

    project = load_project()
    aliases, display_names = build_aliases(project)
    resolver = SpeakerResolver(aliases)

    # Names used for explicit forms of address. Prefer the short display name;
    # ambiguous targets remain review items rather than being guessed.
    target_by_name: dict[str, set[str]] = defaultdict(set)
    for cid, name in display_names.items():
        if isinstance(name, str) and len(name) >= 2:
            target_by_name[name].add(cid)
    target_names = sorted(target_by_name, key=len, reverse=True)
    address_re = re.compile(
        "(" + "|".join(re.escape(name) for name in target_names) + r")\s*"
        + "(" + "|".join(ADDRESS_SUFFIXES) + ")"
    )

    summaries = defaultdict(lambda: {
        "line_count": 0,
        "documents": set(),
        "categories": Counter(),
        "source_families": Counter(),
        "speaker_labels": Counter(),
        "teacher_terms": Counter(),
        "openers": Counter(),
        "endings": Counter(),
        "words": Counter(),
        "addresses": defaultdict(Counter),
    })
    unresolved = Counter()
    ambiguous = defaultdict(Counter)
    pair_documents = Counter()
    manifests = []

    for path in sorted(CORPUS.rglob("*.txt")):
        relative = path.relative_to(CORPUS).as_posix()
        parts = path.relative_to(CORPUS).parts
        category = parts[0]
        collection = parts[1] if len(parts) > 2 else ""
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        title = detect_title(lines, path.stem)
        family = source_family(category, collection)
        counts = Counter()
        raw_speakers = Counter()
        mapped = Counter()
        document_characters = set()

        for line_number, line in enumerate(lines, 1):
            kind, raw_speaker, payload = classify(line)
            counts[kind] += 1
            if kind != "dialogue" or not raw_speaker or not payload:
                continue
            raw_speakers[raw_speaker] += 1
            match = resolver.resolve(raw_speaker)
            if not match.character_id:
                if match.status == "ambiguous":
                    ambiguous[raw_speaker]["|".join(match.candidates)] += 1
                elif raw_speaker != "???":
                    unresolved[raw_speaker] += 1
                continue

            cid = match.character_id
            mapped[cid] += 1
            document_characters.add(cid)
            summary = summaries[cid]
            summary["line_count"] += 1
            summary["documents"].add(relative)
            summary["categories"][category] += 1
            summary["source_families"][family] += 1
            summary["speaker_labels"][raw_speaker] += 1
            summary["teacher_terms"].update(TEACHER_TERM_RE.findall(payload))
            first = opener(payload)
            last = ending(payload)
            if first:
                summary["openers"][first] += 1
            if last:
                summary["endings"][last] += 1
            summary["words"].update(
                token for token in TOKEN_RE.findall(payload)
                if token not in STOPWORDS
            )
            for addressed_name, suffix in address_re.findall(payload):
                targets = target_by_name[addressed_name]
                if len(targets) == 1:
                    target = next(iter(targets))
                    if target != cid:
                        summary["addresses"][target][addressed_name + suffix] += 1

        for left in sorted(document_characters):
            for right in sorted(document_characters):
                if left < right:
                    pair_documents[(left, right)] += 1

        manifests.append({
            "path": relative,
            "category": category,
            "collection": collection,
            "title": title,
            "source_family": family,
            "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "normalized_sha256": normalized_digest(text),
            "bytes": path.stat().st_size,
            "lines": len(lines),
            "line_types": dict(sorted(counts.items())),
            "speakers": dict(raw_speakers.most_common()),
            "characters": dict(mapped.most_common()),
        })

    OUT.mkdir(parents=True, exist_ok=True)
    manifest_path = OUT / "official_dialogue_manifest.jsonl"
    with manifest_path.open("w", encoding="utf-8", newline="\n") as handle:
        for entry in manifests:
            handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")

    def top(counter: Counter, limit: int = 20) -> dict:
        return dict(counter.most_common(limit))

    evidence_characters = {}
    for cid, summary in sorted(summaries.items()):
        evidence_characters[cid] = {
            "name": display_names.get(cid, cid),
            "line_count": summary["line_count"],
            "document_count": len(summary["documents"]),
            "categories": dict(summary["categories"].most_common()),
            "source_families": dict(summary["source_families"].most_common()),
            "speaker_labels": top(summary["speaker_labels"]),
            "teacher_terms": dict(summary["teacher_terms"].most_common()),
            "frequent_openers": top(summary["openers"]),
            "frequent_endings": top(summary["endings"]),
            "frequent_words": top(summary["words"], 30),
            "addresses": {
                target: dict(terms.most_common())
                for target, terms in sorted(summary["addresses"].items())
            },
            "documents": sorted(summary["documents"]),
        }

    evidence = {
        "version": 1,
        "corpus": "corpus/official_dialogue",
        "document_count": len(manifests),
        "characters": evidence_characters,
        "cooccurrence_documents": [
            {"between": [left, right], "documents": count}
            for (left, right), count in pair_documents.most_common()
        ],
    }
    (OUT / "official_dialogue_evidence.yaml").write_text(
        yaml.safe_dump(evidence, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8",
    )

    review = {
        "version": 1,
        "unresolved_speakers": dict(unresolved.most_common()),
        "ambiguous_speakers": {
            label: dict(values.most_common())
            for label, values in sorted(ambiguous.items())
        },
    }
    (OUT / "official_dialogue_review.yaml").write_text(
        yaml.safe_dump(review, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8",
    )

    print(f"documents: {len(manifests)}")
    print(f"mapped characters/entities: {len(evidence_characters)}")
    print(f"unresolved speaker labels: {len(unresolved)}")
    print(f"ambiguous speaker labels: {len(ambiguous)}")
    print(f"manifest: {manifest_path.relative_to(ROOT)}")
    print(f"evidence: {(OUT / 'official_dialogue_evidence.yaml').relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
