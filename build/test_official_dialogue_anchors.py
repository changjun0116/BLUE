from __future__ import annotations

import re
import tempfile
import unicodedata
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CARDS = ROOT / "src" / "20-characters"
CORPUS = ROOT / "corpus" / "official_dialogue"

ANCHOR_RE = re.compile(r'^- [^:]+:\s*“(.+?)”\s*—\s*`([^`]+\.txt)`\s*$', re.MULTILINE)
TAG_RE = re.compile(r"\[[^\]]*\]")
SPEAKER_RE = re.compile(r"^(?:[^:\n]{1,80}):\s*")
LOG_RE = re.compile(r"\[log=([^\]]*)\]")


def normalized(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = TAG_RE.sub("", text)
    text = text.replace("#n", " ").replace("@", " ")
    return re.sub(r"\s+", " ", text).strip()


def dialogue_runs(path: Path) -> list[str]:
    """같은 화자가 연속으로 말한 줄을 하나의 발화 흐름으로 묶어 돌려준다.

    코퍼스에는 `이름: 대사` 형식과 `― [log=이름]대사[/log]` 형식이 섞여 있고,
    한 문장이 대기 태그 때문에 여러 줄로 쪼개져 있는 경우가 많다. 연출 지시만
    있는 줄은 발화를 끊지 않지만, 선생의 대사와 나레이션은 흐름을 끊는다.
    그래서 서로 다른 화자의 대사를 가로질러 이어 붙은 앵커는 통과하지 못한다.
    """
    runs: list[str] = []
    speaker: str | None = None
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            runs.append(normalized(" ".join(buffer)))
            buffer.clear()

    for raw in path.read_text(encoding="utf-8").splitlines():
        log = LOG_RE.search(raw)
        line = TAG_RE.sub("", raw).strip()
        if not line:
            continue
        if log:
            line_speaker = log.group(1)
        else:
            match = SPEAKER_RE.match(line)
            if match:
                line_speaker = line[: match.end()].strip().rstrip(":")
                line = line[match.end():]
            elif line.startswith("―"):
                line_speaker = speaker or "―"
            else:
                flush()
                speaker = None
                continue
        line = line.lstrip("―").strip()
        if not line:
            continue
        if line_speaker != speaker:
            flush()
            speaker = line_speaker
        buffer.append(line)

    flush()
    return runs


class DialogueRunTests(unittest.TestCase):
    def runs_of(self, body: str) -> list[str]:
        path = Path(tempfile.mkdtemp()) / "scene.txt"
        path.write_text(body, encoding="utf-8")
        return dialogue_runs(path)

    def test_wait_tags_split_one_utterance_across_lines(self) -> None:
        runs = self.runs_of(
            "[BG:SpineBG_LobbyCH0225] \n"
            "[wa:950]― [log=키쿄]나 키류 키쿄는 [wa:1550]모처럼의 기회를 [/log]\n"
            "― [log=키쿄]전력을 다해 응석을 부릴 테니, [/log]\n"
            "― [log=키쿄]각오하도록 해……. [wa:1950]후후.[/log]\n"
        )
        self.assertEqual(len(runs), 1)
        self.assertIn(normalized("전력을 다해 응석을 부릴 테니, 각오하도록 해……. 후후."), runs[0])

    def test_teacher_line_breaks_the_run(self) -> None:
        runs = self.runs_of(
            "나기사 수영복: 수영은 업무와 병행할 수가 없습니다, 선생님. [!]\n"
            '[s] "응?"\n'
            "나기사 수영복: 하지만 낚시는 업무와 병행이 가능하답니다. [반짝]\n"
        )
        self.assertEqual(len(runs), 2)
        self.assertFalse(
            any("없습니다, 선생님. 하지만 낚시는" in run for run in runs),
            "선생의 대사를 건너뛰고 이어 붙은 앵커가 통과해서는 안 된다",
        )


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
                needle = normalized(quote)
                runs = dialogue_runs(source)
                source_raw = normalized(source.read_text(encoding="utf-8"))
                if not any(needle in run for run in runs) and needle not in source_raw:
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
