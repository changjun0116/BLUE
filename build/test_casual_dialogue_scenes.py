from __future__ import annotations

import re
import unicodedata
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CARDS = ROOT / "src" / "20-characters"
CORPUS = ROOT / "corpus" / "official_dialogue"
SECTION_RE = re.compile(r"^## 일상 RP 장면 앵커\s*$", re.MULTILINE)
SOURCE_RE = re.compile(r"^- 출처: `([^`]+\.txt)`\s*$")
TURN_RE = re.compile(r"^> [^:]+:\s*(.+?)\s*$")
TAG_RE = re.compile(r"\[[^\]]*\]")


def normalized(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = TAG_RE.sub("", text).replace("#n", " ").replace("@", " ")
    return re.sub(r"\s+", " ", text).strip().strip('"“”')


class CasualDialogueSceneTests(unittest.TestCase):
    def test_scene_turns_exist_in_declared_official_source(self) -> None:
        cards = 0
        scenes = 0
        event_scenes = 0
        turns = 0
        failures: list[str] = []
        for card in CARDS.rglob("*.md"):
            text = card.read_text(encoding="utf-8")
            match = SECTION_RE.search(text)
            if not match:
                continue
            cards += 1
            tail = text[match.end():]
            next_section = re.search(r"^## ", tail, re.MULTILINE)
            section = tail[:next_section.start()] if next_section else tail
            current_source: Path | None = None
            source_text = ""
            for line in section.splitlines():
                source_match = SOURCE_RE.match(line)
                if source_match:
                    scenes += 1
                    event_scenes += source_match.group(1).startswith("Event/")
                    current_source = CORPUS / Path(source_match.group(1))
                    if not current_source.is_file():
                        failures.append(f"{card.name}: missing {source_match.group(1)}")
                        source_text = ""
                    else:
                        source_text = normalized(current_source.read_text(encoding="utf-8"))
                    continue
                turn_match = TURN_RE.match(line)
                if not turn_match:
                    continue
                turns += 1
                quote = normalized(turn_match.group(1))
                if current_source is None:
                    failures.append(f"{card.name}: turn before source: {quote}")
                elif quote not in source_text:
                    failures.append(f"{card.name}: quote not in {current_source.name}: {quote}")

        self.assertGreaterEqual(cards, 160, "too few cards received everyday scenes")
        self.assertGreaterEqual(event_scenes, 150, "Event banter coverage regressed")
        self.assertGreater(scenes, cards, "expected many cards to have two scene types")
        self.assertGreater(turns, scenes * 2, "scene windows are not multi-turn")
        self.assertFalse(failures, "\n" + "\n".join(failures[:50]))


if __name__ == "__main__":
    unittest.main()
