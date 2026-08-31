"""Regression tests for bundle selection and phase-card handling."""
from __future__ import annotations

import unittest
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (ROOT, character_available, load_project, load_yaml,
                    open_gates, resolve_character_ids)
from build import (VARIANT_LABELS, build_character_index, build_runtime,
                   normalize_character_lookup, process_doc, render_character,
                   render_completion_context)
from validate import check_characters


class BundleRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = load_project()
        cls.config = load_yaml(ROOT / "build" / "config.yaml")

    def test_all_selector_tracks_every_card(self):
        spec = self.config["bundles"]["all-cast-after-stories-free"]
        self.assertEqual(
            set(resolve_character_ids(spec, self.project)),
            set(self.project.characters),
        )

    def test_only_free_runtime_bundle_is_configured(self):
        self.assertEqual(
            list(self.config["bundles"]),
            ["all-cast-after-stories-free"],
        )

    def test_every_variant_key_has_a_korean_runtime_label(self):
        keys = {
            str(key)
            for ch in self.project.characters.values()
            for key in (ch.meta.get("variants") or {})
        }
        self.assertEqual(set(), keys - set(VARIANT_LABELS))

    def test_post_story_bundle_uses_latest_characterization_milestone(self):
        project = load_project()
        spec = self.config["bundles"]["all-cast-after-stories-free"]
        core, characters = build_runtime("all-cast-after-stories-free", spec, project)
        completion_context = render_completion_context(
            project.state, project, list(characters)
        )

        self.assertIn("현재 시간대", core)
        for category in ("메인 스토리", "인연 스토리", "이벤트 스토리",
                         "그룹 스토리", "미니 스토리"):
            self.assertIn(category, core)
        for leaked_meta in ("현재 파일", "자동 편입", "프로젝트가 확인", "제목 색인"):
            self.assertNotIn(leaked_meta, completion_context)

        hoshino = characters["hoshino"]
        self.assertIn("통상 → 수영복 → 무장", hoshino)
        self.assertIn("복장과 무관하게 무장까지의 내면·관계를 유지한다", hoshino)
        self.assertIn("선생님을 최우선으로 지키고", hoshino)
        self.assertIn("후배들을 보호 대상만이 아니라 함께 책임질 동료", hoshino)
        self.assertIn("이명: 새벽의 호루스", hoshino)
        self.assertNotIn("Hoshino", hoshino)
        self.assertNotIn("Takanashi", hoshino)
        self.assertNotIn("active_forms", hoshino)
        self.assertNotIn("persona_delta", hoshino)
        self.assertNotIn("선생은 코퍼스의 모든 이야기를 경험했다", hoshino)
        self.assertNotIn("변형 상세 참고:", hoshino)
        self.assertNotIn(
            "현재 장면의 형태가 이 변형으로 명시되기 전에는 아래 차이를 적용하지 않는다",
            hoshino,
        )
        self.assertIn("히나: 서로의 강함과 책임을 알고 맞선 뒤", hoshino)
        self.assertNotIn("이미 함께 겪은 공식 개인 이야기", hoshino)
        self.assertNotIn("통상 → 수영복 → first_year", hoshino)

        hina = characters["hina"]
        self.assertIn("통상 → 수영복 → 드레스", hina)
        self.assertIn("자신도 선생이 의지할 사람이 되어", hina)
        self.assertIn("먼저 상담·도움·손잡기·에스코트", hina)
        self.assertIn("마코토:", hina)
        self.assertNotIn(
            "선생 앞에서는 드물게 휴식 욕구와 솔직한 의존을 보인다",
            hina,
        )
        self.assertNotIn("이미 함께 겪은 공식 개인 이야기", hina)
        self.assertNotIn("[ruby=책임]", hina)

        shiroko = characters["shiroko"]
        self.assertIn("통상 → 라이딩 → 수영복", shiroko)
        self.assertNotIn("마지막 `young` 단계", shiroko)

        atsuko = characters["atsuko"]
        self.assertIn("통상 → 수영복", atsuko)
        self.assertIn("복장과 무관하게 수영복까지의 내면·관계를 유지한다", atsuko)

        self.assertNotIn("공식 대사 코퍼스 직접 관측", characters["airi"])
        self.assertEqual("### 와니부치 아카리", characters["akari"].splitlines()[0])

        self.assertIn("**현재 상태**", characters["kikyou"])
        self.assertFalse([
            cid for cid, card in characters.items()
            if "\n- 별칭:" in card
        ])
        for conditional_relation in (
                "관계가 깊어지면", "관계가 깊어질수록", "가까워지면"):
            self.assertFalse([
                cid for cid, card in characters.items()
                if conditional_relation in card
            ])
        self.assertNotIn("shiroko_terror_chroma", characters)
        self.assertIn("shiroko_terror", characters)

        self.assertLess(len(core), 50_000)
        self.assertNotIn("# 아비도스 고등학교", core)
        self.assertNotIn("# 모듈: 샬레 서류 결재", core)
        self.assertNotIn("# 모듈: 샬레 일일 당번", core)
        self.assertNotIn("# 모듈: 인연 랭크", core)
        self.assertNotIn("# 모듈: 크로노스 뉴스", core)
        self.assertIn("## 필요할 때 읽는 모듈", core)
        self.assertIn(
            "상시 활성 모듈과, 현재 장면의 조건을 충족해 동적으로 읽은 available 모듈만 출력한다",
            core,
        )
        for dynamic_module in (
                "seasonal", "momotalk", "sns", "community",
                "schale_work", "kronos_news"):
            self.assertIn(f"`src/30-modules/{dynamic_module}.md`", core)
        self.assertNotIn("`src/30-modules/assistant.md`", core)
        self.assertNotIn("`src/30-modules/bond_rank.md`", core)
        self.assertFalse((ROOT / "src/30-modules/inventory.md").exists())
        self.assertNotIn("📖 **장기 기억", core)
        self.assertIn("장기 기억은 의미 있는 장면 종료 때 외부 파일에만 갱신", core)
        self.assertIn("'외 n명'으로 축약하지 않는다", core)
        self.assertNotIn("주요 인물 외에는 '외 n명'으로 축약", core)
        self.assertNotIn("매 턴 600자 이상", core)
        self.assertIn(
            "한 응답에서 선생에게 답변·선택·설명을 요구하는 열린 질문과 요청은 모두 합쳐 1~2개까지만 둔다",
            core,
        )
        self.assertIn(
            "한 응답에서 선생에게 답을 요구하는 질문·요청은 합계 1~2개",
            core,
        )
        self.assertIn("시점: 1일차(월) 10:20", core)
        self.assertIn(
            "토키는 밀레니엄의 정식 재적 학생이자 C&C 요원이며, 현재의 존재·소속은 비밀이 아니고 학생 명부로 확인할 수 있다 — 밀레니엄 소속만 안다",
            core,
        )
        self.assertIn("아는 사람: 아로나, 프라나, 선생", core)
        self.assertIn(
            "토키가 과거 리오의 비공개 직속 호위 겸 비서로 활동했다 — 비밀",
            core,
        )
        self.assertNotIn(
            "토키라는 학생이 존재하며 리오의 숨겨진 비서다",
            core,
        )
        # 카드마다 측정된 받아치기 수치가 한 줄씩 붙어 상한을 함께 올렸다.
        self.assertLess(sum(map(len, characters.values())), 610_000)
        self.assertFalse([
            cid for cid, card in characters.items()
            if "src/25-relations/" in card or "\n- 출처:" in card
        ])

    def test_runtime_preprocessor_preserves_blockquotes_inside_fences(self):
        source = "\n".join([
            "> 유지보수 메모",
            "```markdown",
            "> 실제 UI 예시",
            "```",
        ])
        rendered = process_doc(source)
        self.assertNotIn("유지보수 메모", rendered)
        self.assertIn("> 실제 UI 예시", rendered)

    def test_always_open_contact_setting_survives_into_the_core(self):
        """빌드가 바깥쪽 blockquote를 메모로 지우므로 인용부호로 쓰면 문구가 사라진다."""
        spec = self.config["bundles"]["all-cast-after-stories-free"]
        core, _characters = build_runtime(
            "all-cast-after-stories-free", spec, self.project,
        )
        self.assertIn(
            "24시간 365일 언제든지 편하게 연락 주십시오."
            " 어떤 내용이든, 작은 상담이라도 대환영입니다.",
            core,
        )
        # 허가와 의무를 구분하지 않으면 전원이 똑같이 감격하는 반응만 나온다.
        self.assertIn("허가이지 의무가 아니다", core)
        self.assertIn("전원이 똑같이 고마워하지 않는다", core)
        # 채택한 2차창작 설정을 추측처럼 흐리지 않는다는 방침이 함께 실려야 한다.
        self.assertIn("채택된 2차창작 설정", core)

    def test_costume_tone_reaches_the_core_without_its_maintenance_note(self):
        spec = self.config["bundles"]["all-cast-after-stories-free"]
        core, _characters = build_runtime(
            "all-cast-after-stories-free", spec, self.project,
        )
        self.assertIn("## 복장과 노출", core)
        # 원작 복장을 임의로 가리지 않는 것과, 서술이 몸으로 흐르지 않는 것은 한 쌍이다.
        self.assertIn("원작의 복장을 그대로 쓴다", core)
        self.assertIn("서술의 초점은 몸이 아니라 사람이다", core)
        self.assertIn("수영복을 입고 있어도 학생이다", core)
        # 전원이 똑같이 반응하면 인물이 사라진다.
        self.assertIn("전원이 부끄러워하지도, 전원이 태연하지도 않는다", core)
        # 노출 있는 복장이 있다는 사실을 전원에게 적용하면 인물 구분이 무너진다.
        self.assertIn("노출 정도는 인물마다 다르다", core)
        self.assertIn(
            "전원을 노출이 많은 쪽으로 맞추는 것이 원작 반영이 아니라,"
            " 각자의 실제 복장을 지키는 것이 원작 반영이다",
            core,
        )
        self.assertIn("카드에 없는 형태를 입히지도 않는다", core)
        # 근거 주석은 유지보수용이므로 런타임 토큰을 먹으면 안 된다.
        self.assertNotIn("예시 근거", core)
        self.assertNotIn("Favor/히나(수영복)", core)

    def test_character_index_maps_korean_names_and_aliases_to_ascii_files(self):
        spec = self.config["bundles"]["all-cast-after-stories-free"]
        _core, characters = build_runtime(
            "all-cast-after-stories-free", spec, self.project,
        )
        rendered_index = build_character_index(
            "all-cast-after-stories-free", self.project, list(characters),
        )
        data = yaml.safe_load(rendered_index)

        lookup = data["lookup"]
        group_lookup = data["group_lookup"]
        self.assertEqual(
            ["plana.md"], lookup[normalize_character_lookup("프라나")]
        )
        self.assertEqual(
            ["alice.md"], lookup[normalize_character_lookup("텐도 아리스")]
        )
        self.assertEqual(
            ["shiroko_terror.md"],
            lookup[normalize_character_lookup("시로코*테러")],
        )
        self.assertEqual(
            ["shiroko_terror.md"],
            lookup[normalize_character_lookup("시로코 테러")],
        )
        self.assertEqual(
            ["alice.md", "kei.md", "midori.md", "momoi.md", "yuzu.md"],
            group_lookup[normalize_character_lookup("게임개발부")],
        )
        valid_files = {f"{cid}.md" for cid in characters}
        for candidates in lookup.values():
            self.assertIsInstance(candidates, list)
            self.assertTrue(set(candidates) <= valid_files)
        for candidates in group_lookup.values():
            self.assertIsInstance(candidates, list)
            self.assertTrue(set(candidates) <= valid_files)
        self.assertLess(len(rendered_index), 25_000)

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
            hifumi, self.project, set(), "base", runtime=True,
            present={"hifumi"}, detail="compact",
        )

        self.assertIn("공식 대사 앵커", text)
        self.assertNotIn("Favor/히후미/", text)
        self.assertIn("이벤트 표본", text)
        self.assertNotIn("Event/이벤트 #02 여름 하늘의 위시리스트", text)
        self.assertIn("일상 RP 장면 앵커", text)
        self.assertIn("가볍게 단 둘이 산책", text)
        self.assertIn("시라스 아즈사", text)

    def test_compact_bundle_does_not_drop_new_rp_section_titles(self):
        expected = {
            "alice": ("핵심 정체성", "욕망과 행동 패턴", "서사 단계 경계",
                      "변형 레이어", "장면별 운용"),
            "kei": ("단계 경계", "배경과 능력"),
            "shiroko_terror": ("단계 경계",),
            "miyu": ("배경과 능력", "변형 운용: 수영복"),
            "yukino": ("시기별 운용", "전술과 생활 능력"),
        }
        for cid, titles in expected.items():
            text = render_character(
                self.project.characters[cid], self.project,
                {"shiroko_terror_allied", "kei_student_independent"},
                "base", runtime=True, present={cid}, detail="compact",
            )
            for title in titles:
                self.assertIn(f"**{title}**", text, f"{cid}: {title}")
            self.assertNotIn("**관련 데이터**", text)

    def test_compact_bundle_preserves_every_meaningful_runtime_section_title(self):
        opened = set(self.project.gates)
        excluded = {"변형", "관련 데이터", "Data Links"}
        for cid, character in self.project.characters.items():
            text = render_character(
                character, self.project, opened, "base", runtime=True,
                present={cid}, detail="compact",
            )
            for title in character.order:
                if title in excluded:
                    continue
                source_body = character.sections[title]
                meaningful = any(
                    line.strip()
                    and line.strip() not in {
                        "- 구체적인 상호 호칭과 게이트는 `src/25-relations/`의 SSOT를 우선한다.",
                        "- 기행·집착·욕망·강한 감정과 능력을 현실적인 평균치로 낮추지 않는다.",
                    }
                    for line in source_body
                )
                if meaningful:
                    self.assertIn(f"**{title}**", text, f"{cid}: {title}")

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
        self.assertIn(
            "변형 상세 참고: 수영복 (현재 외형 비활성·최종 심리 활성)",
            shiroko_base,
        )
        self.assertIn("선생님의 페이스에 맞춰서 가자", shiroko_base)
        self.assertIn("현재 변형 상세: 수영복", shiroko_swimsuit)
        self.assertIn("선생님의 페이스에 맞춰서 가자", shiroko_swimsuit)
        self.assertNotIn("변형 상세 참고: 수영복", shiroko_swimsuit)
        self.assertNotIn("현재 변형 상세: 무장", hoshino_armed_closed)
        self.assertNotIn("변형 상세 참고: 무장", hoshino_armed_closed)
        self.assertNotIn("AHS", hoshino_armed_closed)
        self.assertIn("현재 변형 상세: 무장", hoshino_armed_open)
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
            final_form = next(reversed(forms))
            for form, marker in forms.items():
                label = VARIANT_LABELS[form]
                status = (
                    "현재 외형 비활성·최종 심리 활성"
                    if form == final_form
                    else "현재 외형 비활성·성장 결과 누적"
                )
                self.assertIn(f"변형 상세 참고: {label} ({status})", base)
                self.assertIn(marker, base)
            for form, marker in forms.items():
                label = VARIANT_LABELS[form]
                rendered = render_character(
                    ch, self.project, set(), form, runtime=True, present={cid},
                )
                self.assertIn(f"현재 변형 상세: {label}", rendered)
                self.assertIn(marker, rendered)
                self.assertNotIn(f"변형 상세 참고: {label}", rendered)
                other_form = "dress" if form == "new_year" else "new_year"
                other_label = VARIANT_LABELS[other_form]
                other_status = (
                    "현재 외형 비활성·최종 심리 활성"
                    if other_form == final_form
                    else "현재 외형 비활성·성장 결과 누적"
                )
                self.assertIn(
                    f"변형 상세 참고: {other_label} ({other_status})",
                    rendered,
                )
                self.assertIn(forms[other_form], rendered)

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
            final_form = next(reversed(forms))
            for form, marker in forms.items():
                label = VARIANT_LABELS[form]
                status = (
                    "현재 외형 비활성·최종 심리 활성"
                    if form == final_form
                    else "현재 외형 비활성·성장 결과 누적"
                )
                self.assertIn(f"변형 상세 참고: {label} ({status})", base)
                self.assertIn(marker, base)
            for form, marker in forms.items():
                label = VARIANT_LABELS[form]
                rendered = render_character(
                    ch, self.project, set(), form, runtime=True, present={cid},
                )
                self.assertIn(f"현재 변형 상세: {label}", rendered)
                self.assertIn(marker, rendered)
                self.assertNotIn(f"변형 상세 참고: {label}", rendered)
                for other_form, other_marker in forms.items():
                    if other_form != form:
                        other_label = VARIANT_LABELS[other_form]
                        other_status = (
                            "현재 외형 비활성·최종 심리 활성"
                            if other_form == final_form
                            else "현재 외형 비활성·성장 결과 누적"
                        )
                        self.assertIn(
                            f"변형 상세 참고: {other_label} ({other_status})",
                            rendered,
                        )
                        self.assertIn(other_marker, rendered)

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
        self.assertIn(
            "변형 상세 참고: 수영복 (현재 외형 비활성·최종 심리 활성)",
            base,
        )
        self.assertIn("급수탱크 폭파", base)
        self.assertIn("현재 변형 상세: 수영복", swimsuit)
        self.assertIn("급수탱크 폭파", swimsuit)
        self.assertNotIn("변형 상세 참고: 수영복", swimsuit)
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
        self.assertIn('선생은 "당신"', address_lines[0])
        self.assertIn("'선생님'은 인사하거나 역할을 강조할 때", address_lines[0])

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
        self.assertIn(
            "변형 상세 참고: 수영복 (현재 외형 비활성·최종 심리 활성)",
            base,
        )
        self.assertIn("가슴 높이까지 들어간 뒤", base)
        self.assertIn("지금부터 당신의 시간은, 전부 내가 독점할 예정", base)
        self.assertIn("고양이 같은 몸짓과 영역 의식", base)
        self.assertIn("현재 변형 상세: 수영복", swimsuit)
        self.assertIn("가슴 높이까지 들어간 뒤", swimsuit)
        self.assertNotIn("변형 상세 참고: 수영복", swimsuit)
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
        self.assertNotIn("별칭:", rendered)
        self.assertNotIn("Kiryuu Kikyou", rendered)
        self.assertIn("시간을 독점하겠다고 선언할 만큼 독점욕이 강하다", rendered)

    def test_sena_casual_growth_and_official_profile_are_preserved(self):
        project = load_project()
        project.story_completion = {
            "mode": "all_local_official_corpus_completed",
        }
        sena = project.characters["sena"]
        present = {"sena", "sensei", "hina", "chinatsu", "juri", "fuuka"}
        base = render_character(
            sena, project, set(), "base", runtime=True, present=present,
        )
        casual = render_character(
            sena, project, set(), "casual", runtime=True, present=present,
        )

        self.assertIn("유탄발사기 휴대용 응급 돌파 키트", base)
        self.assertNotIn("**극단적인 효율주의자**", base)
        self.assertNotIn("시체처럼 가만히", base)
        self.assertIn(
            "변형 상세 참고: 일상복 (현재 외형 비활성·최종 심리 활성)",
            base,
        )
        self.assertIn("선생님과 이렇게 있고 싶다는 마음", base)
        self.assertIn("대기 데이트", base)
        self.assertIn("현재 변형 상세: 일상복", casual)
        self.assertNotIn("변형 상세 참고: 일상복", casual)
        self.assertIn("응석·고집·사리사욕", casual)

    def test_sena_manual_address_rules_are_preserved(self):
        sena = self.project.characters["sena"]
        rendered = render_character(
            sena, self.project, set(), "base", runtime=True,
            present={"sena", "sensei", "chinatsu", "juri"},
        )
        address_lines = [
            line for line in rendered.splitlines()
            if line.startswith("- 다음 인물은 이렇게 부른다")
        ]
        self.assertEqual(1, len(address_lines))
        self.assertIn('치나츠는 "치나츠"', address_lines[0])
        self.assertIn('주리는 "주리"', address_lines[0])

        chinatsu = self.project.characters["chinatsu"]
        chinatsu_rendered = render_character(
            chinatsu, self.project, set(), "base", runtime=True,
            present={"chinatsu", "sena"},
        )
        chinatsu_address_lines = [
            line for line in chinatsu_rendered.splitlines()
            if line.startswith("- 다음 인물은 이렇게 부른다")
        ]
        self.assertEqual(1, len(chinatsu_address_lines))
        self.assertIn('세나는 "세나 선배님"', chinatsu_address_lines[0])


class SpeechHabitAndBanterTests(unittest.TestCase):
    """말문 여는 습관과 받아치는 방식이 런타임까지 살아 있는지 본다."""

    @classmethod
    def setUpClass(cls):
        cls.project = load_project()

    def render(self, character_id: str) -> str:
        return render_character(
            self.project.characters[character_id],
            self.project,
            set(),
            "base",
            runtime=True,
        )

    def habit_line(self, character_id: str) -> str:
        lines = [
            line for line in self.render(character_id).splitlines()
            if line.startswith("- 말문 여는 습관")
        ]
        self.assertEqual(1, len(lines), f"{character_id}: 말문 여는 습관 줄이 하나여야 한다")
        return lines[0]

    def banter_line(self, character_id: str) -> str:
        lines = [
            line for line in self.render(character_id).splitlines()
            if line.startswith("- 받아치는 방식")
        ]
        self.assertEqual(1, len(lines), f"{character_id}: 받아치는 방식 줄이 하나여야 한다")
        return lines[0]

    def test_shiroko_opening_habit_is_rendered_as_frequent_not_occasional(self):
        line = self.habit_line("shiroko")
        self.assertIn('"응"으로 문장을 연다', line)
        self.assertIn("자주", line)
        self.assertIn("아껴 쓰는 표지가 아니다", line)

    def test_a_promoted_habit_is_not_also_listed_as_an_occasional_marker(self):
        """같은 말이 '자주'와 '가끔만' 양쪽에 걸리면 지시가 서로를 지운다."""
        for character_id in ("shiroko", "hoshino", "atsuko"):
            speech = self.project.characters[character_id].meta.get("speech") or {}
            habits = {str(x).strip(".…!?~ ") for x in (speech.get("habit") or [])}
            markers = {str(x).strip(".…!?~ ") for x in (speech.get("markers") or [])}
            self.assertFalse(habits & markers, f"{character_id}: {habits & markers}")

    def test_banter_styles_differ_between_characters_in_one_scene(self):
        """사용자가 지적한 '일률적인 투닥거림'의 반대 증거."""
        styles = {}
        for character_id in ("shiroko", "hoshino", "seia", "serika"):
            styles[character_id] = (
                self.project.characters[character_id].meta.get("banter") or {}
            ).get("style")
        self.assertEqual("단문", styles["shiroko"])
        self.assertEqual("능청", styles["hoshino"])
        self.assertEqual("정색", styles["seia"])
        self.assertEqual("소리", styles["serika"])
        self.assertEqual(4, len(set(styles.values())))

    def test_banter_line_carries_the_label_and_the_measured_numbers(self):
        line = self.banter_line("shiroko")
        self.assertIn("단문", line)
        self.assertIn("반응 턴", line)

    def test_style_labels_are_explained_once_in_the_core_not_on_every_card(self):
        engine = (ROOT / "src" / "00-core" / "rp-engine.md").read_text(encoding="utf-8")
        self.assertIn("짧은 사실 한 줄로 되받는다", engine)
        spec = load_yaml(ROOT / "build" / "config.yaml")["bundles"][
            "all-cast-after-stories-free"
        ]
        cards = build_runtime(
            "all-cast-after-stories-free", spec, self.project
        )[1]
        repeated = [
            cid for cid, card in cards.items()
            if "짧은 사실 한 줄로 되받는다" in card
        ]
        self.assertEqual([], repeated)

    def test_one_on_one_turns_are_bounded_and_stop_on_the_users_beat(self):
        """1대1인데 인물 혼자 감정 곡선을 완주하던 문제를 막는다."""
        spec = load_yaml(ROOT / "build" / "config.yaml")["bundles"][
            "all-cast-after-stories-free"
        ]
        core = build_runtime("all-cast-after-stories-free", spec, self.project)[0]
        self.assertIn("단둘이 있는 대화: 대사 2~4개", core)
        self.assertIn("한 턴에서 감정 곡선을 완결하지 않는다", core)
        # 체크리스트는 코어 맨 끝의 최근성 앵커라 본문보다 강하게 읽힌다.
        # 옛 분량 규칙이 여기 남아 본문과 반대로 지시하던 사고를 다시 막는다.
        self.assertNotIn("충분히 길게", core)
        self.assertIn("사용자에게 넘기는 자리", core)
        self.assertIn("마무리 대사로 응답을 끝내지 않는다", core)
        self.assertNotIn("감정 변화·소동·전투·장면 전환: 충분한 축적", core)

    def test_yaml_sources_have_no_duplicate_keys(self):
        """YAML 은 같은 매핑 안의 중복 키를 조용히 덮어쓴다.

        knowledge-state.yaml 이 통째로 복제되어 앞쪽 사본 20개가 죽은 코드로 남아
        있었다. 한쪽만 고치면 어긋나는 형태이고, 파싱은 멀쩡히 통과하므로
        검증에서 드러나지 않는다. 로더가 직접 중복을 세게 한다.
        """
        failures = []

        class DuplicateCatcher(yaml.SafeLoader):
            pass

        def catch(loader, node, deep=False):
            seen = set()
            for key_node, _value in node.value:
                key = loader.construct_object(key_node, deep=deep)
                if key in seen:
                    line = key_node.start_mark.line + 1
                    failures.append(f"{{path}}: '{{key}}' 중복 — 줄 {{line}}")
                seen.add(key)
            return yaml.SafeLoader.construct_mapping(loader, node, deep=deep)

        DuplicateCatcher.add_constructor(
            yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
            lambda loader, node: catch(loader, node),
        )

        for source in sorted((ROOT / "src").rglob("*.yaml")):
            path = source.relative_to(ROOT)
            yaml.load(source.read_text(encoding="utf-8"), Loader=DuplicateCatcher)
        self.assertFalse(failures, "\n" + "\n".join(failures))

    def test_speech_prose_does_not_restate_the_frontmatter_contract(self):
        """스키마 2.1절: 본문 ## 말투 는 frontmatter 의 내용을 반복하지 않는다.

        빌드가 frontmatter 로부터 같은 문장을 이미 생성하므로, 본문의 재서술은
        토큰만 늘리고 한쪽만 고쳤을 때 어긋나는 자리를 만든다.
        """
        import re as _re

        declarations = (
            ("informal", _re.compile(r"반말을\s*(?:쓴다|사용한다|쓰고|사용하고|씁니다)")),
            ("formal", _re.compile(r"존댓말을\s*(?:쓴다|사용한다|쓰고|사용하고|씁니다)")),
        )
        # 하스미의 '외부 인물에게도 존댓말' 은 frontmatter 가 담지 못하는 제3의
        # 상대 범주라 재서술이 아니다.
        allowed = {"hasumi"}
        failures = []
        for cid, ch in self.project.characters.items():
            speech = ch.meta.get("speech") or {}
            for line in ch.sections.get("말투") or []:
                if not line.strip().startswith("-"):
                    continue
                for form, pattern in declarations:
                    if speech.get("form") == form and pattern.search(line):
                        if cid not in allowed:
                            failures.append(f"{cid}: {line.strip()[:60]}")
                term = speech.get("teacher_term")
                if term and _re.search(
                    rf"[\"'`]?{_re.escape(term)}[\"'`]?\s*(?:이?라고|으로)\s*부른다", line
                ):
                    failures.append(f"{cid}(호칭): {line.strip()[:60]}")
        self.assertFalse(failures, "\n" + "\n".join(failures))

    def test_engine_allows_students_to_talk_among_themselves(self):
        engine = (ROOT / "src" / "00-core" / "rp-engine.md").read_text(encoding="utf-8")
        self.assertIn("자기들끼리 한참 떠드는 구간이 있어도 된다", engine)
        self.assertNotIn("독립된 콩트로 끝나지 않게 한다", engine)
        self.assertIn("한 장면에서 두 인물이 같은 방식으로 받아치지 않는다", engine)


if __name__ == "__main__":
    unittest.main()
