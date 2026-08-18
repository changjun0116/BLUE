from __future__ import annotations

import re
import unicodedata
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CARDS = ROOT / "src" / "20-characters"
CORPUS = ROOT / "corpus" / "official_dialogue"

ANCHOR_RE = re.compile(r'^- [^:]+:\s*“(.+?)”\s*—\s*`([^`]+\.txt)`\s*$', re.MULTILINE)
TAG_RE = re.compile(r"\[[^\]]*\]")
SPEAKER_RE = re.compile(r"^(?:[^:\n]{1,80}):\s*")


def normalized(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = TAG_RE.sub("", text)
    text = text.replace("#n", " ").replace("@", " ")
    return re.sub(r"\s+", " ", text).strip()


def dialogue_text(path: Path) -> str:
    """Every spoken line in the file, in order, with the markers stripped.

    Two formats appear. Most files label the speaker (`키쿄: …`). Eighteen
    monologue-style episodes instead prefix the character's lines with `―` and
    leave the teacher's in quotes, and they wrap one sentence over several
    lines. Reading only the labelled format made real anchors look invented:
    키쿄's `전력을 다해 응석을 부릴 테니, 각오하도록 해……. 후후.` is in the
    file, split across two dashed lines.
    """
    bodies: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = TAG_RE.sub("", raw).strip()
        match = SPEAKER_RE.match(line)
        if match:
            bodies.append(line[match.end():])
        elif line[:1] in ("―", "—"):
            bodies.append(line[1:].strip())
    return normalized(" ".join(bodies))


class OfficialDialogueAnchorTests(unittest.TestCase):
    def test_anchor_sources_exist_and_quotes_match(self) -> None:
        checked = 0
        failures: list[str] = []
        for card in CARDS.rglob("*.md"):
            text = card.read_text(encoding="utf-8")
            if "## 공식 대사 앵커" not in text:
                continue
            for quote, relative in ANCHOR_RE.findall(text):
                checked += 1
                source = CORPUS / Path(relative)
                if not source.is_file():
                    failures.append(f"{card.name}: missing source {relative}")
                    continue
                source_dialogue = dialogue_text(source)
                source_raw = normalized(source.read_text(encoding="utf-8"))
                if normalized(quote) not in source_dialogue and normalized(quote) not in source_raw:
                    failures.append(f"{card.name}: quote not found in {relative}: {quote}")

        self.assertGreater(checked, 0, "no official dialogue anchors found")
        self.assertFalse(failures, "\n" + "\n".join(failures))

    def test_azusa_low_intensity_anchor_is_not_an_emotional_peak(self) -> None:
        card = (CARDS / "trinity" / "azusa.md").read_text(encoding="utf-8")
        self.assertIn(
            '- 저강도 일상: “응. 이걸로 오늘 정해 둔 세트는 끝났어. '
            '돌아가자, 선생님.”',
            card,
        )
        self.assertNotIn('- 평상시: “그, 그렇지만……! 그치만 나는……!”', card)

    def test_generated_anchor_labels_do_not_claim_unobserved_emotions(self) -> None:
        deprecated = {
            "평상시", "강한 감정", "감정 반응", "대표 관심사",
            "관심사·말버릇", "이벤트 일상", "주요 사건",
        }
        failures: list[str] = []
        for card in CARDS.rglob("*.md"):
            if card.name == "_schema.md":
                continue
            text = card.read_text(encoding="utf-8")
            if "## 공식 대사 앵커" not in text:
                continue
            section = text.split("## 공식 대사 앵커", 1)[1]
            section = section.split("\n## ", 1)[0]
            labels = re.findall(r"^- ([^:]+):", section, re.MULTILINE)
            bad = sorted(set(labels) & deprecated)
            if bad:
                failures.append(f"{card.name}: {', '.join(bad)}")
        self.assertFalse(failures, "\n" + "\n".join(failures))


if __name__ == "__main__":
    unittest.main()
