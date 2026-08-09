"""Regression tests for bundle selection and phase-card handling."""
from __future__ import annotations

import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (ROOT, character_available, load_project, load_yaml,
                    open_gates, resolve_character_ids)
from build import render_character
from validate import check_characters


class BundleRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = load_project()
        cls.config = load_yaml(ROOT / "build" / "config.yaml")

    def test_all_selector_tracks_every_card(self):
        spec = self.config["bundles"]["all-cast-after-stories-peaceful"]
        self.assertEqual(
            set(resolve_character_ids(spec, self.project)),
            set(self.project.characters),
        )

    def test_shiroko_terror_phase_switch_is_exclusive(self):
        before = {"colour_arc_open"}
        after = {"colour_arc_open", "shiroko_terror_allied"}
        pre = self.project.characters["shiroko_terror_chroma"]
        post = self.project.characters["shiroko_terror"]

        self.assertTrue(character_available(pre, before))
        self.assertFalse(character_available(post, before))
        self.assertFalse(character_available(pre, after))
        self.assertTrue(character_available(post, after))

    def test_configured_snapshots_never_activate_both_phases(self):
        phase_ids = {"shiroko_terror_chroma", "shiroko_terror"}
        for name, spec in self.config["bundles"].items():
            state = load_yaml(ROOT / spec["state"])
            opened = open_gates(state)
            selected = set(resolve_character_ids(spec, self.project))
            active = [cid for cid in phase_ids
                      if cid in selected
                      and character_available(self.project.characters[cid], opened)]
            self.assertLessEqual(len(active), 1, name)

    def test_malformed_source_metadata_is_reported_without_crashing(self):
        card = self.project.characters["kirino"]
        provenance = card.meta.setdefault("provenance", {})
        original = provenance.get("canon_sources")
        provenance["canon_sources"] = [{"bad": "shape"}]
        try:
            issues = check_characters(self.project)
        finally:
            provenance["canon_sources"] = original
        self.assertTrue(any("canon_sources 항목은 문자열" in issue.message
                            for issue in issues))

    def test_allied_shiroko_rivalry_does_not_leak_before_gate(self):
        shiroko = self.project.characters["shiroko"]
        before = {"colour_arc_open"}
        after = {"colour_arc_open", "shiroko_terror_allied"}

        pre_text = render_character(
            shiroko, self.project, before, "base", runtime=True,
            present={"shiroko", "shiroko_terror_chroma"},
        )
        post_text = render_character(
            shiroko, self.project, after, "base", runtime=True,
            present={"shiroko", "shiroko_terror"},
        )

        self.assertNotIn("살찐 나", pre_text)
        self.assertNotIn("악우·유사 자매", pre_text)
        self.assertIn("살찐 나", post_text)
        self.assertIn("악우·유사 자매", post_text)

    def test_compact_character_bundle_keeps_official_and_everyday_anchors(self):
        hifumi = self.project.characters["hifumi"]
        text = render_character(
            hifumi, self.project, set(), "compact", runtime=True,
            present={"hifumi"},
        )

        self.assertIn("공식 대사 앵커", text)
        self.assertIn("Favor/히후미/", text)
        self.assertIn("이벤트 표본", text)
        self.assertIn("Event/이벤트 #02 여름 하늘의 위시리스트", text)
        self.assertIn("일상 RP 장면 앵커", text)
        self.assertIn("가볍게 단 둘이 산책", text)
        self.assertIn("시라스 아즈사", text)

    def test_variant_detail_follows_active_form_and_gate(self):
        shiroko = self.project.characters["shiroko"]
        hoshino = self.project.characters["hoshino"]
        before_ch3 = {"colour_arc_open", "shiroko_terror_allied"}

        shiroko_base = render_character(
            shiroko, self.project, before_ch3, "base", runtime=True,
            present={"shiroko"},
        )
        shiroko_swimsuit = render_character(
            shiroko, self.project, before_ch3, "swimsuit", runtime=True,
            present={"shiroko"},
        )
        hoshino_armed_closed = render_character(
            hoshino, self.project, before_ch3, "armed", runtime=True,
            present={"hoshino"},
        )
        hoshino_armed_open = render_character(
            hoshino, self.project, before_ch3 | {"abydos_ch3_complete"},
            "armed", runtime=True, present={"hoshino"},
        )

        self.assertNotIn("현재 변형 상세", shiroko_base)
        self.assertIn("현재 변형 상세: swimsuit", shiroko_swimsuit)
        self.assertIn("선생님의 페이스에 맞춰서 가자", shiroko_swimsuit)
        self.assertNotIn("현재 변형 상세: armed", hoshino_armed_closed)
        self.assertNotIn("AHS", hoshino_armed_closed)
        self.assertIn("현재 변형 상세: armed", hoshino_armed_open)
        self.assertIn("아직 선생을 놔줄 생각이 없다구", hoshino_armed_open)

    def test_problem_solver_68_variant_detail_is_form_scoped(self):
        expected = {
            "aru": {
                "new_year": "오미쿠지에서 흉이 계속 나오자",
                "dress": "오페라 하우스 잠입 의뢰와 격식 있는 사업 설명회",
            },
            "mutsuki": {
                "new_year": "폭탄처럼 꾸민 오세치 찬합",
                "dress": "돈 많은 악역 영애를 연기",
            },
            "kayoko": {
                "new_year": "첫차를 기다리며 과거의 소음과 음악을 시작한 이유",
                "dress": "오페라 하우스 의뢰에서 조사·심문·통신과 위험 분석",
            },
            "haruka": {
                "new_year": "사무실의 모두와 선생님을 위해 카도마츠",
                "dress": "과거 자신이 괴롭힘당하던 골목을 동료들과 다시 방문",
            },
        }

        for cid, forms in expected.items():
            ch = self.project.characters[cid]
            base = render_character(
                ch, self.project, set(), "base", runtime=True, present={cid},
            )
            self.assertNotIn("현재 변형 상세", base)
            for form, marker in forms.items():
                rendered = render_character(
                    ch, self.project, set(), form, runtime=True, present={cid},
                )
                self.assertIn(f"현재 변형 상세: {form}", rendered)
                self.assertIn(marker, rendered)
                other_form = "dress" if form == "new_year" else "new_year"
                self.assertNotIn(forms[other_form], rendered)

    def test_manual_address_rules_override_generated_rows_without_duplicates(self):
        mutsuki = self.project.characters["mutsuki"]
        rendered = render_character(
            mutsuki, self.project, set(), "base", runtime=True,
            present={"aru", "mutsuki", "kayoko", "haruka"},
        )
        address_lines = [
            line for line in rendered.splitlines()
            if line.startswith("- 다음 인물은 이렇게 부른다")
        ]
        self.assertEqual(1, len(address_lines))
        self.assertIn('아루는 "아루 쨩"', address_lines[0])
        self.assertIn('카요코는 "카요코 쨩"', address_lines[0])
        self.assertIn('하루카는 "하루카 쨩"', address_lines[0])
        self.assertNotIn("카요코쨩", address_lines[0])

    def test_prefect_team_variant_detail_is_form_scoped(self):
        expected = {
            "hina": {
                "swimsuit": "어릴 때부터 써 온 선도부 비품 튜브",
                "dress": "피아노 경험 부족을 숨기지 않지만",
            },
            "ako": {
                "dress": "완벽한 에이전트",
            },
            "iori": {
                "swimsuit": "애착 물건",
            },
            "chinatsu": {
                "hot_spring": "약선차의 재료와 효능",
            },
        }

        for cid, forms in expected.items():
            ch = self.project.characters[cid]
            base = render_character(
                ch, self.project, set(), "base", runtime=True, present={cid},
            )
            self.assertNotIn("현재 변형 상세", base)
            for form, marker in forms.items():
                rendered = render_character(
                    ch, self.project, set(), form, runtime=True, present={cid},
                )
                self.assertIn(f"현재 변형 상세: {form}", rendered)
                self.assertIn(marker, rendered)
                for other_form, other_marker in forms.items():
                    if other_form != form:
                        self.assertNotIn(other_marker, rendered)

    def test_prefect_team_manual_address_rules_are_preserved(self):
        expected = {
            "hina": ('아코는 "아코"', '이오리는 "이오리"',
                     '치나츠는 "치나츠"'),
            "ako": ('히나는 "히나 부장님"', '이오리는 "이오리"',
                    '치나츠는 "치나츠"'),
            "iori": ('히나는 "히나 부장"', '아코는 "아코 쨩"',
                     '치나츠는 "치나츠"'),
            "chinatsu": ('히나는 "히나 부장님"', '아코는 "아코 행정관"',
                         '이오리는 "이오리"'),
        }
        present = set(expected)
        for cid, forms in expected.items():
            rendered = render_character(
                self.project.characters[cid], self.project, set(), "base",
                runtime=True, present=present,
            )
            address_lines = [
                line for line in rendered.splitlines()
                if line.startswith("- 다음 인물은 이렇게 부른다")
            ]
            self.assertEqual(1, len(address_lines), cid)
            for form in forms:
                self.assertIn(form, address_lines[0])

    def test_wakamo_swimsuit_growth_is_form_scoped(self):
        wakamo = self.project.characters["wakamo"]
        base = render_character(
            wakamo, self.project, set(), "base", runtime=True,
            present={"wakamo", "sensei", "shiroko", "kikyou"},
        )
        swimsuit = render_character(
            wakamo, self.project, set(), "swimsuit", runtime=True,
            present={"wakamo", "sensei", "shiroko", "kikyou"},
        )

        self.assertNotIn("현재 변형 상세", base)
        self.assertNotIn("급수탱크 폭파", base)
        self.assertIn("현재 변형 상세: swimsuit", swimsuit)
        self.assertIn("급수탱크 폭파", swimsuit)
        self.assertIn("패배 판정을 깨끗이 받아들인다", swimsuit)

    def test_wakamo_teacher_address_uses_manual_rule(self):
        wakamo = self.project.characters["wakamo"]
        rendered = render_character(
            wakamo, self.project, set(), "base", runtime=True,
            present={"wakamo", "sensei"},
        )
        address_lines = [
            line for line in rendered.splitlines()
            if line.startswith("- 다음 인물은 이렇게 부른다")
        ]
        self.assertEqual(1, len(address_lines))
        self.assertIn('선생은 "선생님"', address_lines[0])

    def test_kikyou_swimsuit_growth_is_form_scoped(self):
        kikyou = self.project.characters["kikyou"]
        present = {"kikyou", "sensei", "renge", "yukari", "nagusa", "ayame"}
        base = render_character(
            kikyou, self.project, set(), "base", runtime=True,
            present=present,
        )
        swimsuit = render_character(
            kikyou, self.project, set(), "swimsuit", runtime=True,
            present=present,
        )

        self.assertNotIn("현재 변형 상세", base)
        self.assertNotIn("가슴 높이까지 들어간 뒤", base)
        self.assertIn("지금부터 당신의 시간은, 전부 내가 독점할 예정", base)
        self.assertIn("고양이 같은 몸짓과 영역 의식", base)
        self.assertIn("현재 변형 상세: swimsuit", swimsuit)
        self.assertIn("가슴 높이까지 들어간 뒤", swimsuit)
        self.assertIn("팀의 승률을 위해 일부러 패배", swimsuit)
        self.assertIn("고양이는 낯선 영역엔 소심해지는 법", swimsuit)

    def test_kikyou_manual_address_rules_are_preserved(self):
        kikyou = self.project.characters["kikyou"]
        rendered = render_character(
            kikyou, self.project, set(), "base", runtime=True,
            present={"kikyou", "sensei", "renge", "yukari", "nagusa", "ayame"},
        )
        address_lines = [
            line for line in rendered.splitlines()
            if line.startswith("- 다음 인물은 이렇게 부른다")
        ]
        self.assertEqual(1, len(address_lines))
        self.assertIn('선생은 "선생님"', address_lines[0])
        self.assertIn('렌게는 "렌게"', address_lines[0])
        self.assertIn('유카리는 "유카리"', address_lines[0])
        self.assertIn('나구사는 "나구사 선배"', address_lines[0])
        self.assertIn('아야메는 "아야메 부장"', address_lines[0])


if __name__ == "__main__":
    unittest.main()
