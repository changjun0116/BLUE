"""Shared loading and parsing utilities for the BLUE framework build."""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
DIST = ROOT / "dist"

# Strict canon tag grammar. Must sit at end of line, one space before bracket.
#   [status: interpretation]
#   [status: unverified; src: legacy.main]
TAG_RE = re.compile(r"\s\[status:\s*([a-z_]+)(?:;\s*src:\s*([A-Za-z0-9_.\-]+))?\]$")

CANON_LEVELS = ["official", "implied", "custom", "unverified", "interpretation", "meta"]
HEDGED = {"unverified", "interpretation"}
RUNTIME_EXCLUDED = {"meta"}


class BuildError(Exception):
    pass


@dataclass
class Issue:
    level: str          # "error" | "warn"
    where: str
    message: str

    def __str__(self) -> str:
        mark = "ERROR" if self.level == "error" else "WARN "
        return f"[{mark}] {self.where}: {self.message}"


@dataclass
class Character:
    path: Path
    meta: dict
    sections: dict          # section title -> list[str] lines
    order: list             # section titles in file order

    @property
    def id(self) -> str:
        return self.meta.get("id", "")

    @property
    def media_code(self) -> str:
        return self.meta.get("media_code") or ""


@dataclass
class Project:
    sources: dict = field(default_factory=dict)
    reserved: dict = field(default_factory=dict)
    gates: dict = field(default_factory=dict)
    facts: dict = field(default_factory=dict)
    characters: dict = field(default_factory=dict)   # id -> Character
    relations: dict = field(default_factory=dict)    # academy -> data
    state: dict = field(default_factory=dict)
    config: dict = field(default_factory=dict)
    migration: dict = field(default_factory=dict)
    orgs: dict = field(default_factory=dict)
    evidence: dict = field(default_factory=dict)
    address: dict = field(default_factory=dict)
    story_completion: dict = field(default_factory=dict)
    relationship_memories: dict = field(default_factory=dict)

    @property
    def pending_ids(self) -> set:
        """Characters referenced by data but not yet migrated to a file."""
        return set(self.migration.get("pending_ids") or [])

    # ── id → 표시명 ──────────────────────────────────────
    # 내부 id 가 runtime 산출물에 노출되면 제4의 벽이 깨진다.
    def academy_name(self, aid: str) -> str:
        entry = (self.orgs.get("academies") or {}).get(aid)
        return (entry or {}).get("short", aid)

    def club_name(self, academy: str, club: str) -> str:
        if not club:
            return ""
        return (self.orgs.get("clubs") or {}).get(f"{academy}.{club}", club)

    def scope_name(self, scope: str) -> str:
        if "." in scope:
            aid, _, cid = scope.partition(".")
            return f"{self.academy_name(aid)} {self.club_name(aid, cid)}".strip()
        return self.academy_name(scope)

    def subject_name(self, sid: str) -> str:
        if sid == "teacher":
            return "선생"
        if sid.startswith("org:"):
            return self.academy_name(sid[4:])
        ch = self.characters.get(sid)
        return ch.meta.get("name") if ch else sid

    def fact_label(self, fid: str) -> str:
        f = self.facts.get(fid)
        return (f or {}).get("label", fid)

    def gate_label(self, gid: str) -> str:
        g = self.gates.get(gid)
        return (g or {}).get("label", gid)


def load_yaml(path: Path) -> dict:
    if not path.exists():
        raise BuildError(f"missing file: {path}")
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def parse_character(path: Path) -> Character:
    """Split a character markdown file into frontmatter and ## sections."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        raise BuildError(f"{path.name}: missing YAML frontmatter")
    _, fm, body = text.split("---", 2)
    meta = yaml.safe_load(fm) or {}

    sections: dict = {}
    order: list = []
    current = None
    for line in body.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            sections[current] = []
            order.append(current)
        elif current is not None:
            sections[current].append(line)
    return Character(path=path, meta=meta, sections=sections, order=order)


def split_tag(line: str):
    """Return (clean_line, status, src) for a body line."""
    m = TAG_RE.search(line)
    if not m:
        return line, None, None
    return line[: m.start()], m.group(1), m.group(2)


def load_project(state_path: Path | None = None, config_path: Path | None = None) -> Project:
    p = Project()
    p.sources = load_yaml(SRC / "90-meta" / "sources.yaml").get("sources", {})
    p.reserved = load_yaml(SRC / "90-meta" / "code-reserved.yaml")
    p.migration = load_yaml(SRC / "90-meta" / "migration-map.yaml")
    p.orgs = load_yaml(SRC / "90-meta" / "orgs.yaml")
    p.evidence = (load_yaml(SRC / "90-meta" / "speech-evidence.yaml")
                  .get("characters") or {})
    p.address = (load_yaml(SRC / "90-meta" / "address-evidence.yaml")
                 .get("pairs") or {})
    p.gates = load_yaml(SRC / "15-timeline" / "story-gates.yaml").get("gates", {})
    p.facts = load_yaml(SRC / "15-timeline" / "knowledge-state.yaml").get("facts", {})

    for path in sorted((SRC / "20-characters").rglob("*.md")):
        if path.name.startswith("_"):
            continue
        ch = parse_character(path)
        if ch.id in p.characters:
            raise BuildError(f"Duplicate character id: {ch.id} (found in {path})")
        p.characters[ch.id] = ch

    for path in sorted((SRC / "25-relations").glob("*.yaml")):
        data = load_yaml(path)
        p.relations[data.get("academy", path.stem)] = data

    if config_path:
        p.config = load_yaml(config_path)
    if state_path:
        p.state = load_yaml(state_path)
    return p


def resolve_character_ids(spec: dict, project: Project) -> list[str]:
    """Resolve a bundle's character selector to a deterministic id list.

    Small scenario bundles keep an explicit list.  Full-roster bundles use
    ``characters: all`` so adding a card cannot silently leave one of several
    copied lists stale.  Academy order from the bundle remains the primary
    grouping; cards outside that list (for example Schale or Chroma phases)
    follow in source-path order.
    """
    selector = spec.get("characters") or []
    if selector == "all":
        academy_order = {
            academy: index
            for index, academy in enumerate(spec.get("academies") or [])
        }
        fallback = len(academy_order)

        def order(cid: str):
            ch = project.characters[cid]
            academy = str(ch.meta.get("academy") or "")
            return (academy_order.get(academy, fallback), ch.path.as_posix())

        return sorted(project.characters, key=order)
    if not isinstance(selector, list):
        raise BuildError("bundle characters must be a list or the string 'all'")
    return selector


def character_available(ch: Character, opened: set[str]) -> bool:
    """Return whether a character card exists in a snapshot bundle."""
    availability = ch.meta.get("availability") or {}
    default = availability.get("default", "available")
    if default == "forbidden":
        return False
    if default == "gated" and availability.get("gate") not in opened:
        return False
    if availability.get("until_gate") in opened:
        return False
    return True


def open_gates(state: dict) -> set:
    return set((state.get("progress") or {}).get("open_gates") or [])
