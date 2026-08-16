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
# 기념일·카페·로비 보이스와 모모톡은 공식이지만 `corpus/official_dialogue/` 에
# 없다. 그 코퍼스는 스토리 대사만 담는다. 그런 인용을 원문 대조에 걸면 영영
# 통과할 수 없으므로, 등록된 출처 코드로 표기하고 대조에서 제외한다. 대신
# 제외 통로가 넓어지지 않도록 코드 목록을 고정한다.
VOICE_SOURCES = ("ba.voice.ko", "ba.momotalk")
VOICE_RE = re.compile(
    r"^- 출처: `(" + "|".join(map(re.escape, VOICE_SOURCES)) + r")(?: /[^`]*)?`\s*$")
VOICE = object()
TURN_RE = re.compile(r"^> [^:]+:\s*(.+?)\s*$")
TAG_RE = re.compile(r"\[[^\]]*\]")


def normalized(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = TAG_RE.sub("", text).replace("#n", " ").replace("@", " ")
    return re.sub(r"\s+", " ", text).strip().strip('"“”')


def walk_scenes():
    """(card, source_path|None, quote|None) over the scene section.

    Three shapes, so both callers can walk the cards once:
      (card, None, None)     - this card has a scene section at all
      (card, source, None)   - a scene starts, citing this source
      (card, source, quote)  - one rendered turn inside it
    """
    for card in sorted(CARDS.rglob("*.md")):
        text = card.read_text(encoding="utf-8")
        match = SECTION_RE.search(text)
        if not match:
            continue
        yield card, None, None
        tail = text[match.end():]
        next_section = re.search(r"^## ", tail, re.MULTILINE)
        section = tail[:next_section.start()] if next_section else tail
        current: Path | None = None
        for line in section.splitlines():
            source_match = SOURCE_RE.match(line)
            if source_match:
                current = CORPUS / Path(source_match.group(1))
                yield card, current, None
                continue
            if VOICE_RE.match(line):
                current = VOICE
                yield card, current, None
                continue
            turn_match = TURN_RE.match(line)
            if turn_match:
                yield card, current, normalized(turn_match.group(1))


class CasualDialogueSceneTests(unittest.TestCase):
    """Two independent things are being asked of the scene anchors.

    They used to be one test, and the coverage counters ran first - so a
    coverage shortfall aborted the method before the verbatim check ever
    reported, hiding 216 non-verbatim turns behind a single count. Whether the
    quotes are real and whether there are enough of them fail for unrelated
    reasons and have to be able to fail independently.
    """

    def test_scene_turns_are_verbatim_from_the_declared_source(self) -> None:
        """A scene anchor is only evidence if it is the official wording.

        A paraphrase teaches the model a line the character never said while
        citing a source that appears to back it - worse than no anchor, since
        it looks checked.
        """
        failures: list[str] = []
        cache: dict[Path, str] = {}
        for card, source, quote in walk_scenes():
            if source is VOICE:
                continue
            if source is not None and source not in cache:
                cache[source] = (normalized(source.read_text(encoding="utf-8"))
                                 if source.is_file() else "")
                if not source.is_file():
                    failures.append(f"{card.name}: 원문 파일 없음 {source.name}")
            if quote is None:
                continue
            if source is None:
                failures.append(f"{card.name}: 출처 없이 대사가 먼저 나온다: {quote}")
            elif quote not in cache[source]:
                failures.append(
                    f"{card.name}: {source.name} 에 없는 문장: {quote}")
        self.assertFalse(
            failures,
            f"\n원문과 다른 장면 대사 {len(failures)}건\n"
            + "\n".join(failures[:50]))

    def test_everyday_scene_coverage_holds(self) -> None:
        cards, scenes, event_scenes, turns = set(), 0, 0, 0
        for card, source, quote in walk_scenes():
            cards.add(card)
            if quote is not None:
                turns += 1
            elif source is VOICE:
                scenes += 1
            elif source is not None:
                scenes += 1
                event_scenes += source.as_posix().find("/Event/") >= 0
        self.assertGreaterEqual(len(cards), 160, "일상 장면을 받은 카드가 너무 적다")
        self.assertGreaterEqual(event_scenes, 150, "Event 장면 수가 줄었다")
        self.assertGreater(scenes, len(cards), "장면 유형이 하나뿐인 카드가 너무 많다")
        self.assertGreater(turns, scenes * 2, "장면이 여러 턴으로 이어지지 않는다")


if __name__ == "__main__":
    unittest.main()
