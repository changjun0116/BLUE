"""Unit tests for official dialogue line parsing and speaker resolution."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from index_official_dialogue import (SpeakerResolver, classify, clean_text,
                                     normalize_label, source_family)


class DialogueIndexTests(unittest.TestCase):
    def test_dialogue_after_scene_directive(self):
        self.assertEqual(
            classify("[SE:Sliding] 나구사ND: 하앗…… 핫!"),
            ("dialogue", "나구사ND", "하앗…… 핫!"),
        )

    def test_teacher_choice_forms(self):
        self.assertEqual(
            classify('[ns3] "그보다 오늘 날씨가 그렇게 더웠나?"'),
            ("choice", "teacher", '"그보다 오늘 날씨가 그렇게 더웠나?"'),
        )
        self.assertEqual(classify("[=>ns3] "), ("branch", None, None))

    def test_rich_text_keeps_visible_words(self):
        self.assertEqual(
            clean_text("[ruby=ECM]전파교란장치[/ruby]를 확인했다. [반응]"),
            "전파교란장치를 확인했다.",
        )

    def test_prefix_speaker_variant_maps_to_entity(self):
        resolver = SpeakerResolver({normalize_label("나구사"): {"nagusa"}})
        result = resolver.resolve("나구사ND")
        self.assertEqual(result.character_id, "nagusa")
        self.assertEqual(result.status, "prefix")

    def test_presentation_prefix_and_one_character_name(self):
        resolver = SpeakerResolver({normalize_label("린"): {"rin"}})
        result = resolver.resolve("통신 린 사복")
        self.assertEqual(result.character_id, "rin")
        self.assertEqual(result.status, "prefix")

    def test_event_has_its_own_source_family(self):
        self.assertEqual(source_family("Event", "이벤트 #14"), "ba.event")


if __name__ == "__main__":
    unittest.main()
