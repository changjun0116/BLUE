"""Regression tests for bundle selection and phase-card handling."""
from __future__ import annotations

import re
import unittest
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (ROOT, BuildError, character_available, load_project,
                    load_yaml, open_gates, resolve_character_ids)
from build import (SECTION_RANK, VARIANT_LABELS, base_speaker,
                   build_character_index,
                   build_runtime, normalize_character_lookup, process_doc,
                   render_character, render_completion_context,
                   resolved_character_variants, speaker_aliases)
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
        # 무장 단계의 성장. 선생과의 유대는 `선생과의 현재 관계`가 따로 가지므로
        # 여기서는 인물 자신이 어떻게 달라졌는지만 확인한다.
        self.assertIn("혼자 짊어지고 사라지는 대신", hoshino)
        self.assertIn("수영복 단계에서 얻은 변화", hoshino)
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
        # name/name_full split like every other card, so the heading reads
        # `### 이름 (성 이름)` rather than putting the full name in `name`
        self.assertEqual("### 아카리 (와니부치 아카리)",
                         characters["akari"].splitlines()[0])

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
        self.assertIn("장기 기억은 외부 파일에만 저장하고 RP 응답에 표시하지 않는다", core)
        # 살아남은 문장은 `상태창 > 동석 인물` 쪽이라 표기가 백틱이다.
        self.assertIn("`외 n명`으로 축약하지 않는다", core)
        self.assertNotIn("주요 인물 외에는 '외 n명'으로 축약", core)
        self.assertNotIn("매 턴 600자 이상", core)
        self.assertIn(
            "한 응답에서 선생에게 답변·선택·설명을 요구하는 열린 질문과 요청은 모두 합쳐 1~2개까지만 둔다",
            core,
        )
        self.assertIn(
            # 체크리스트에서 발화자 수 항목과 한 줄로 합쳐졌다.
            "선생에게 답을 요구하는 질문·요청은 한 응답에 합계 1~2개",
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

    def test_core_only_sends_the_model_to_files_it_does_not_already_hold(self):
        """core told the model to read two files it was already carrying.

        `src/10-world/constants.md` (51 lines) and `src/10-world/rules.md`
        (16 lines) are built into core as the 세계 상수 and 세계 법칙 sections,
        yet `동적 설정 열람` listed both as things to go read. Following that
        instruction returns nothing new, and one such trip is enough to teach
        the model that `src/` reads are not worth making — including the
        academy documents, which core genuinely does not contain.
        """
        spec = self.config["bundles"]["all-cast-after-stories-free"]
        core, _characters = build_runtime(
            "all-cast-after-stories-free", spec, self.project,
        )
        embedded = []
        for path in sorted((ROOT / "src" / "10-world").glob("*.md")):
            if f"`{path.relative_to(ROOT).as_posix()}`" not in core:
                continue
            lines = [l.strip() for l in
                     path.read_text(encoding="utf-8").splitlines()
                     if l.strip() and not l.startswith(("#", ">"))]
            if lines and all(l in core for l in lines):
                embedded.append(path.relative_to(ROOT).as_posix())
        self.assertEqual(embedded, [])

    def test_no_yaml_source_defines_the_same_key_twice(self):
        """20 of the 50 fact keys in knowledge-state.yaml were defined twice.

        YAML keeps the last one silently, so nothing failed and the build was
        right by accident. Two of the pairs disagreed, and one was a real trap:
        `kazusa_cath_palug_past` appeared once carrying 시로코's memory fact
        with `club/abydos.countermeasure` scope and `unverified` status, and
        once carrying 카즈사's own with `individual` scope and `official`.
        Reordering the file would have swapped which one survived.

        Indentation is not enough to tell a real duplicate from `provenance:`
        appearing once under each fact, so this walks the parsed mapping nodes
        and only reports keys repeated inside the same mapping.
        """
        found = []

        class DupeCatcher(yaml.SafeLoader):
            pass

        def mapping(loader, node, deep=False):
            seen = set()
            for key_node, _v in node.value:
                key = loader.construct_object(key_node, deep=deep)
                if key in seen:
                    found.append(key)
                seen.add(key)
            return yaml.SafeLoader.construct_mapping(loader, node, deep)

        DupeCatcher.add_constructor(
            yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)

        offenders = []
        for path in sorted((ROOT / "src").rglob("*.yaml")):
            found.clear()
            yaml.load(path.read_text(encoding="utf-8"), Loader=DupeCatcher)
            if found:
                offenders.append((path.relative_to(ROOT).as_posix(),
                                  sorted(set(found))))
        self.assertEqual(offenders, [])

    def test_no_card_describes_a_person_in_out_of_world_terms(self):
        """CLAUDE.md 5항 bans 작품 밖 표현 in RP documents.

        Nine lines still named the game apparatus — `인게임 프로필이 붙인
        별명`, `공식 프로필이 명시한 핵심 개성`, `되찾은 감각 같은 스킬명`,
        and a `{USER}` / `Impersonation` block on the teacher card that
        `src/00-core/` already said three times over. Each was a guardrail
        worth keeping, so they were reworded rather than dropped.

        Only terms that can mean nothing inside Kivotos are listed. `플레이어`,
        `가챠`, `성우과`, `일러스트레이터` all describe things students really
        do, and a blunter list flagged `유성우` and `탈출시키고` by substring.

        Anchor labels and source paths are exempt: they are scaffolding
        addressed to the model, not description of a person.
        """
        banned = re.compile(r"최종편|팬덤|코퍼스|인게임|공식 프로필|공식 설정|"
                            r"나무위키|2차 창작|게임 시스템|대사집|"
                            r"\{USER\}|Impersonation")
        scaffold = re.compile(r"^\s*>|^\s*- 출처: `|^\s*- [^:]{1,16}: [“\"]|"
                              r"`[^`]+\.txt`")
        found = []
        for cid, ch in self.project.characters.items():
            for line in Path(ch.path).read_text(encoding="utf-8").splitlines():
                if not line.strip() or scaffold.search(line):
                    continue
                m = banned.search(line)
                if m:
                    found.append((cid, m.group(0), line.strip()[:60]))
        self.assertEqual(found, [])

    def test_no_card_ships_an_unconverted_migration_memo(self):
        """208 lines across 49 cards still read like imported notes.

        `-스케반소총`, `- **성격**: 깐깐함+선생에호감`, `- **말투 특이사항**: ☆`.
        The build has no opinion about prose, so all of it reached runtime and
        the model read it as instruction — and `☆` in particular is the legend
        style `_schema.md` 2.1.2 forbids by name, since a symbol with no legend
        is a말투 directive the model has to guess at.

        Quotes are exempt: official dialogue really does contain `어머나☆`.
        """
        quote = re.compile(r"^\s*>|`[^`]+\.txt`|^\s*- 출처: `")
        shapes = [
            (re.compile(r"^\s*-[^\s\-]"), "붙임표 뒤에 공백이 없다"),
            (re.compile(r"^\s*- \*\*(성격|특이사항|취미|말투 특이사항|말투)"
                        r"\*\*:"), "필드 표기가 문장으로 풀리지 않았다"),
            (re.compile(r"^\*\s{2,}"), "`*   ` 불릿"),
            (re.compile(r"말투예시"), "출처 없는 말투 예시"),
        ]
        found = []
        for cid, ch in self.project.characters.items():
            for line in Path(ch.path).read_text(encoding="utf-8").splitlines():
                if not line.strip() or quote.search(line):
                    continue
                for pattern, why in shapes:
                    if pattern.search(line):
                        found.append((cid, why, line.strip()[:60]))
                        break
        self.assertEqual(found, [])

    def test_every_card_lays_its_sections_out_in_the_same_order(self):
        """29 cards shipped `외형 → 행동 원리`, the other 150 the reverse.

        `_schema.md` 3.1 fixes the order, but the build passed source order
        straight through, so the disagreement reached the bundle. A model
        looking for a card's appearance found it in a different place
        depending on who it was reading. The build now sorts, and the source
        files are free to stay however they were written.
        """
        spec = self.config["bundles"]["all-cast-after-stories-free"]
        _core, characters = build_runtime(
            "all-cast-after-stories-free", spec, self.project,
        )
        known = set(SECTION_RANK)
        out_of_order = []
        for cid, text in characters.items():
            titles = [t for t in re.findall(r"^\*\*(.+?)\*\*$", text, re.M)
                      if t in known]
            ranks = [SECTION_RANK[t] for t in titles]
            if ranks != sorted(ranks):
                out_of_order.append((cid, " → ".join(titles)))
        self.assertEqual(out_of_order, [])

    def test_every_club_is_searchable_by_its_korean_name(self):
        """`group_lookup` used to hold one entry — 게임개발부.

        core and the entrypoint both tell the model to look a club up there
        before a group scene, so every other club silently returned nothing.
        Membership already lives in each card's frontmatter, so the index is
        built from that rather than from a hand-kept second list.
        """
        spec = self.config["bundles"]["all-cast-after-stories-free"]
        _core, characters = build_runtime(
            "all-cast-after-stories-free", spec, self.project,
        )
        data = yaml.safe_load(build_character_index(
            "all-cast-after-stories-free", self.project, list(characters),
        ))
        group_lookup = data["group_lookup"]
        clubs = self.project.orgs.get("clubs") or {}

        missing = []
        for cid in characters:
            meta = self.project.characters[cid].meta
            academy = meta.get("academy")
            for field in ("club", "club_secondary"):
                club = meta.get(field)
                if not academy or not club:
                    continue
                key = normalize_character_lookup(
                    clubs.get(f"{academy}.{club}", str(club)))
                if f"{cid}.md" not in group_lookup.get(key, []):
                    missing.append(f"{cid}.{field}={club}")
        self.assertFalse(missing, "동아리명으로 찾을 수 없는 소속:\n"
                         + "\n".join(missing))
        self.assertGreater(len(group_lookup), 50)

    def test_a_student_in_two_clubs_is_found_under_both(self):
        """코하루는 성적 때문에 보충수업부에 배정되었지만 스스로를 정의실현부라
        말하고, 공식 대사에서도 `코하루 정의실현부`로 불린다. `club` 이 하나만
        받던 시절에는 어느 쪽을 적어도 나머지 한쪽이 카드에서 사라졌다.
        """
        spec = self.config["bundles"]["all-cast-after-stories-free"]
        _core, characters = build_runtime(
            "all-cast-after-stories-free", spec, self.project,
        )
        data = yaml.safe_load(build_character_index(
            "all-cast-after-stories-free", self.project, list(characters),
        ))
        group_lookup = data["group_lookup"]
        for club in ("보충수업부", "정의실현부"):
            self.assertIn(
                "koharu.md",
                group_lookup[normalize_character_lookup(club)],
                f"{club} 검색에 코하루가 없다",
            )
        card = render_character(
            self.project.characters["koharu"], self.project,
            open_gates(self.project.state), "base", runtime=True,
        )
        self.assertIn("보충수업부·정의실현부", card)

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
        # azusa has to be in the scene: her line moved from hand-written prose
        # into a stance, and stances render only when the other party is present
        text = render_character(
            hifumi, self.project, set(), "base", runtime=True,
            present={"hifumi", "azusa"}, detail="compact",
        )

        self.assertIn("공식 대사 앵커", text)
        self.assertNotIn("Favor/히후미/", text)
        self.assertIn("이벤트 표본", text)
        self.assertNotIn("Event/이벤트 #02 여름 하늘의 위시리스트", text)
        self.assertIn("일상 RP 장면 앵커", text)
        self.assertIn("가볍게 단 둘이 산책", text)
        self.assertIn("아즈사", text)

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
        # 조연 카드는 장면을 끌고 갈 일이 없으므로 여러 턴짜리 인용과 상황별
        # 운용을 싣지 않는다. 소스에는 남아 있어 승격하면 다시 나온다.
        support_excluded = {"일상 RP 장면 앵커", "장면별 변화", "배경"}
        for cid, character in self.project.characters.items():
            text = render_character(
                character, self.project, opened, "base", runtime=True,
                present={cid}, detail="compact",
            )
            tier = str(character.meta.get("card_tier", "full"))
            drop = excluded | (support_excluded if tier == "baseline" else set())
            for title in character.order:
                if title in drop:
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

    def test_wakamo_teacher_address_is_stated_once(self):
        """The teacher's address comes from frontmatter, its condition from
        naming_exceptions — and neither restates the other.

        It used to appear twice: once from `speech.teacher_term` and again in
        the generated `다음 인물은 이렇게 부른다` row. Both copies agreed at the
        time, which is exactly how they would have drifted apart unnoticed.
        """
        wakamo = self.project.characters["wakamo"]
        rendered = render_character(
            wakamo, self.project, set(), "base", runtime=True,
            present={"wakamo", "sensei"},
        )
        self.assertEqual(1, rendered.count('- 선생을 "당신"이라고 부른다.'))
        self.assertEqual(1, rendered.count("기본 호칭에는 거리감이 아니라"))
        self.assertEqual(1, rendered.count("'선생님'은 인사하거나 역할을 강조할 때"))
        address_lines = [
            line for line in rendered.splitlines()
            if line.startswith("- 다음 인물은 이렇게 부른다")
        ]
        for line in address_lines:
            self.assertNotIn("선생은", line)

    def test_no_teacher_address_is_rendered_from_naming_between(self):
        """Applies the same rule to every card, not just wakamo's.

        Scope is exactly one duplication path: the generated address row. Prose
        in `## 말투` can still restate an address, which the report-only speech
        detector surfaces instead.
        """
        config = load_yaml(ROOT / "build" / "config.yaml")
        spec = config["bundles"]["all-cast-after-stories-free"]
        _core, characters = build_runtime(
            "all-cast-after-stories-free", spec, load_project(),
        )
        offenders = []
        for cid, card in characters.items():
            for line in card.splitlines():
                if line.startswith("- 다음 인물은 이렇게 부른다") and "선생은" in line:
                    offenders.append(cid)
        self.assertFalse(
            offenders,
            f"선생 호칭이 frontmatter 와 naming_between 양쪽에서 출력된다: {offenders}",
        )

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
        # The teacher's address now comes from frontmatter only; the address
        # row carries student-to-student terms.
        self.assertNotIn("선생은", address_lines[0])
        self.assertIn('- 선생을 "선생님"이라고 부른다.', rendered)
        self.assertIn("진지한 장면에서는 '선생'이라고 직접 부르기도 한다", rendered)
        self.assertIn('렌게는 "렌게"', address_lines[0])
        self.assertIn('유카리는 "유카리"', address_lines[0])
        self.assertIn('나구사는 "나구사 선배"', address_lines[0])
        self.assertIn('아야메는 "아야메 부장"', address_lines[0])
        self.assertNotIn("별칭:", rendered)
        self.assertNotIn("Kiryuu Kikyou", rendered)
        # The possessiveness used to be pinned via the [kikyou, sensei] relation
        # detail. That relation moved to relationship-memories so the teacher
        # bond has one home; the trait itself still has to reach the card, and
        # now does so from the character's own 성격/행동 원리.
        self.assertIn(
            "생일에는 선생의 남은 일정을 모두 취소시키고 시간을 독점하려 하며",
            rendered,
        )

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


class ToneCalibrationTests(unittest.TestCase):
    """Keeps the runtime from demanding a big reaction to a small stimulus.

    Measured over `corpus/official_dialogue`: blushing shows up in 1.0% of
    scenes, club activity in 39.7%, work in 34.2%, food in 32.9%, and gunfire or
    explosions in 14.5% — fourteen times more often than blushing. The runtime
    used to instruct the opposite, so scenes drifted into romance regardless of
    what the scene was for.
    """

    @classmethod
    def setUpClass(cls):
        cls.project = load_project()
        config = load_yaml(ROOT / "build" / "config.yaml")
        spec = config["bundles"]["all-cast-after-stories-free"]
        cls.core, cls.characters = build_runtime(
            "all-cast-after-stories-free", spec, cls.project,
        )

    def test_core_does_not_mandate_a_strong_reaction(self):
        """A retired instruction must not survive anywhere in the core."""
        for retired in ("무난히 넘기지 않는다",
                        "한 명이 크게 반응하고",
                        "연출은 과장하되"):
            self.assertNotIn(retired, self.core, retired)

    def test_core_states_that_scenes_run_on_daily_purpose(self):
        """`RP 엔진 7절`이 이 규칙의 집이다.

        이 단언은 원래 `매 턴 체크리스트`의 문구를 가리키고 있었다.
        체크리스트는 다른 절을 다시 적는 자리라, 거기서 줄이 빠져도 규칙은
        남는다. 사본이 아니라 원본을 확인한다.
        """
        self.assertIn("장면을 움직이는 것은 지금의 생활 목적이다", self.core)
        self.assertIn("짧게 받고 넘어가도 된다", self.core)
        self.assertIn("이미 성립한 장면의 개그를 밀어줄 때", self.core)

    def test_core_limits_narrator_meaning_making(self):
        self.assertIn("평범한 손짓·시선·침묵마다 의미를 붙이지 않는다", self.core)
        self.assertIn("관계의 깊이는 쓸 수 있는 표현의 범위", self.core)

    def test_research_documents_stay_out_of_the_runtime(self):
        """The tone study cites scene counts and out-of-work analysis.

        It exists to justify the rules, not to be read as one of them.
        """
        research = ROOT / "src/90-meta/research"
        for doc in ("blue-archive-tone-calibration.md", "blue-archive-tone-eval.md"):
            self.assertTrue((research / doc).is_file(), doc)
        for marker in ("톤 평가 세트", "공식 코퍼스 조사", "실패 기준",
                       "before / after"):
            self.assertNotIn(marker, self.core, marker)
            for cid, card in self.characters.items():
                self.assertNotIn(marker, card, f"{cid}: {marker}")

    def test_teacher_relation_carries_no_rp_instructions(self):
        """`teacher_relation` states the bond, not how to play it."""
        memories = (self.project.relationship_memories.get("characters") or {})
        control = re.compile(r"으로 만들지 않는다|고정하지 않는다|되돌리지 않는다"
                             r"|굳히지 않는다|축소하지 않는다|확대하지 않는다")
        offenders = []
        for cid, entry in memories.items():
            relation = (entry or {}).get("teacher_relation") or {}
            for field in ("current", "behavior"):
                text = str(relation.get(field) or "")
                if control.search(text):
                    offenders.append(f"{cid}.{field}")
        self.assertFalse(
            offenders, f"teacher_relation 에 RP 제어문이 있다: {offenders}")


class RuntimeBudgetTests(unittest.TestCase):
    """Per-turn context budget gates.

    RP runtime is not loaded as one blob: core and the character index are read
    every turn, and only the one or two cards a scene actually needs are read on
    top of them. So the meaningful budget is per-turn cost, not the sum of all
    character cards. A total-size cap punishes adding a character and cannot
    tell a few bloated cards apart from many reasonable ones; these gates
    measure what the model actually pays instead, and scale with the roster.

    Which cards a turn loads is decided by who is in the scene, not by any
    field. The entrypoint and core both say to read a card before the character
    speaks or acts, and to skip it when the name is only mentioned in passing.
    So `card_tier` is a card-quality axis and `runtime_priority` is a
    how-often-played axis; neither predicts per-turn cost.

    The p90 gates below are therefore maintenance metrics — they catch cards
    bloating — while `test_scene_cost_is_reported` measures the thing that
    actually costs tokens: core + index + the cards of everyone present.

    Thresholds carry roughly 25–30% headroom over the values measured on
    2026-08-15 (core 23,323 / index 17,732 / largest 10,086 / p90 6,126).
    Raise a threshold only with a stated reason, not to make a commit pass.
    """

    MAX_CORE_CHARS = 30_000
    MAX_INDEX_CHARS = 25_000
    MAX_SINGLE_CARD_CHARS = 14_000
    MAX_CARD_P90_CHARS = 8_000
    THIN_CARD_CHARS = 1_500

    @classmethod
    def setUpClass(cls):
        cls.project = load_project()
        config = load_yaml(ROOT / "build" / "config.yaml")
        spec = config["bundles"]["all-cast-after-stories-free"]
        cls.core, cls.characters = build_runtime(
            "all-cast-after-stories-free", spec, cls.project,
        )
        cls.index = build_character_index(
            "all-cast-after-stories-free", cls.project, list(cls.characters),
        )
        cls.sizes = {cid: len(card) for cid, card in cls.characters.items()}

    @classmethod
    def percentile(cls, ratio: float, tier: str | None = None) -> int:
        ordered = sorted(size for cid, size in cls.sizes.items()
                         if tier is None or cls.tier_of(cid) == tier)
        if not ordered:
            return 0
        position = max(1, round(len(ordered) * ratio)) - 1
        return ordered[position]

    @classmethod
    def tier_of(cls, cid: str) -> str:
        return str(cls.project.characters[cid].meta.get("card_tier", "full"))

    def test_core_stays_within_per_turn_budget(self):
        """Core is read on every single turn by every scene."""
        self.assertLess(len(self.core), self.MAX_CORE_CHARS)

    def test_character_index_stays_within_per_turn_budget(self):
        """The index is searched every turn to resolve names to cards."""
        self.assertLess(len(self.index), self.MAX_INDEX_CHARS)

    def test_no_single_character_card_is_oversized(self):
        """One bloated card costs every scene that character appears in."""
        oversized = {
            cid: size for cid, size in self.sizes.items()
            if size >= self.MAX_SINGLE_CARD_CHARS
        }
        self.assertFalse(
            oversized,
            f"cards over {self.MAX_SINGLE_CARD_CHARS} chars: {oversized}",
        )

    def test_character_card_p90_stays_moderate(self):
        """Guards against the whole roster drifting upward, not the total."""
        p90 = self.percentile(0.9)
        self.assertLess(
            p90, self.MAX_CARD_P90_CHARS,
            f"card p90 is {p90} chars",
        )

    def test_scene_cost_is_reported(self):
        """Report-only: what a turn actually pays, by how many are present.

        A scene loads core, the index, and one card per character who speaks or
        acts. Six or seven at once happens, so the meaningful budget is that
        sum — not any per-tier statistic. Reported at the median card and at
        p90 so both a typical and an expensive scene are visible.
        """
        fixed = len(self.core) + len(self.index)
        ordered = sorted(self.sizes.values())
        median = ordered[len(ordered) // 2]
        p90 = self.percentile(0.9)
        print(f"\n[scene cost] core+index {fixed:,}자")
        # 실제 장면의 분위수가 아니라 "그 크기 카드를 N장 읽었을 때"의 추정치다.
        for present in (1, 3, 7):
            print(f"   동석 {present}명 추정: 중앙값 크기 카드 기준 "
                  f"{fixed + median * present:,} / p90 크기 카드 기준 "
                  f"{fixed + p90 * present:,}")
        worst = fixed + sum(ordered[-7:])
        print(f"   가장 큰 카드 7장을 동시에 읽는 최악: {worst:,}")
        # 자주 같이 나오는 실제 조합. 추정이 아니라 그 카드들의 실제 합계다.
        # 명단은 `club` 필드를 따른다. 케이는 공식 소속이 초현상특무부지만
        # CLAUDE.md §5 대로 게임개발부의 사실상 구성원처럼 활동하므로 넣는다.
        # 코하루는 정의실현부이면서 성적 때문에 보충수업부에 있어 두 곳에 나온다.
        for label, team in (
                ("대책위원회", ["hoshino", "shiroko", "serika", "ayane", "nonomi"]),
                ("게임개발부 + 케이",
                 ["momoi", "midori", "yuzu", "alice", "kei"]),
                ("정의실현부", ["tsurugi", "hasumi", "ichika", "mashiro"]),
                ("보충수업부", ["hifumi", "azusa", "hanako", "koharu"]),
        ):
            have = [c for c in team if c in self.sizes]
            total = fixed + sum(self.sizes[c] for c in have)
            print(f"   실제 조합 {label} {len(have)}명: {total:,}")

    def test_thin_character_cards_are_reported(self):
        """Report-only: thin cards leave the model filling gaps from priors.

        This never fails the build. It prints a work list so card quality can
        be prioritised instead of silently sitting at the roster's low end.
        """
        thin = sorted(
            (size, cid) for cid, size in self.sizes.items()
            if size < self.THIN_CARD_CHARS
        )
        if thin:
            print(
                f"\n[thin cards < {self.THIN_CARD_CHARS} chars] {len(thin)}건: "
                + ", ".join(f"{cid}({size})" for size, cid in thin)
            )


class RuntimeDuplicationTests(unittest.TestCase):
    """Guards against the same fact reaching the model twice in one card.

    A duplicated fact is not a size problem. It forces the model reading the
    card to decide which copy is current, and the two copies drift apart the
    moment only one of them is edited. Each gate here pins one fact to exactly
    one section.
    """

    SECTION = re.compile(r"^\*{2,3}(?P<title>[^*\n]+?)\*{2,3}\s*$", re.M)

    @classmethod
    def setUpClass(cls):
        cls.project = load_project()
        config = load_yaml(ROOT / "build" / "config.yaml")
        spec = config["bundles"]["all-cast-after-stories-free"]
        _core, cls.characters = build_runtime(
            "all-cast-after-stories-free", spec, cls.project,
        )
        # build_runtime populates project.state. Resolve variants against the
        # gates this bundle actually opens, not every gate the project defines
        # — otherwise a future variant behind a closed gate would be judged
        # here on a basis the runtime never uses.
        cls.opened = open_gates(cls.project.state)

    @classmethod
    def sections(cls, card: str) -> dict:
        """Split a rendered card into {section title: body}."""
        out: dict = {}
        marks = list(cls.SECTION.finditer(card))
        for index, mark in enumerate(marks):
            end = marks[index + 1].start() if index + 1 < len(marks) else len(card)
            out.setdefault(mark.group("title").strip(), card[mark.end():end].strip())
        return out

    def test_every_growth_step_lands_in_the_current_state_section(self):
        """`현재 상태` owns every completed step; `다른 복장` owns none of them.

        This test used to require the opposite for intermediate steps, and the
        cards followed it: 호시노's swimsuit growth sat under
        `수영복 — 수영복 착용 시 /`, so the change she came out of that story
        with read as something that switches on when she puts on a swimsuit.
        The single-step characters looked fine, which is why it survived.

        Checking only for a repeat would still pass if the text moved wholly
        into the outfit list and vanished from `현재 상태` — the same misreading
        with no duplicate to catch it. So each half is pinned to its own place.
        """
        missing_current, leaked_into_variants = {}, {}
        for cid, card in self.characters.items():
            parts = self.sections(card)
            # 전편 완료 번들에서는 남은 변형이 복장뿐이므로 제목이 `다른 복장`이다.
            current = parts.get("현재 상태", "")
            variants_body = parts.get("다른 복장") or parts.get("변형", "")
            resolved = resolved_character_variants(
                self.project.characters[cid], self.opened,
            )
            for key, variant in resolved:
                delta = " ".join(str((variant or {}).get("persona_delta") or "").split())
                if len(delta) < 20:
                    continue
                if current.count(delta) != 1:
                    missing_current.setdefault(cid, []).append(
                        (key, current.count(delta)))
                if delta in variants_body:
                    leaked_into_variants.setdefault(cid, []).append(key)

        self.assertFalse(
            missing_current,
            f"성장 단계가 `현재 상태`에 정확히 한 번 있지 않다: {missing_current}",
        )
        self.assertFalse(
            leaked_into_variants,
            f"성장 단계가 복장 목록에 남아 있다: {leaked_into_variants}",
        )

    def test_stances_render_only_into_the_subject_card(self):
        """A stance is one-directional; `relations` is not.

        `relations` writes one summary into both cards, so a sentence phrased
        from one side would read as the other person describing themselves.
        That is why viewpoint-bound text lives in `stances` — and this pins the
        guarantee that makes the split worth having.

        Proved with an injected sentinel rather than by checking that real
        stance texts are unique: two characters can legitimately be given the
        same sentence, and that would fail a uniqueness check without any
        routing bug existing.
        """
        for data in self.project.relations.values():
            for stance in data.get("stances") or []:
                subject = stance.get("subject")
                text = " ".join(str(stance.get("text") or "").split())
                if text and subject in self.characters:
                    self.assertIn(text, self.characters[subject],
                                  f"stance 가 subject 카드에 없다: {subject}")

        sentinel = "SENTINEL_STANCE_DIRECTION_CHECK"
        project = load_project()
        academy = project.characters["hoshino"].meta.get("academy")
        data = project.relations[academy]
        stances = data.setdefault("stances", [])
        stances.append({"subject": "hoshino", "toward_character": "shiroko",
                        "text": sentinel})
        try:
            config = load_yaml(ROOT / "build" / "config.yaml")
            spec = config["bundles"]["all-cast-after-stories-free"]
            _core, characters = build_runtime(
                "all-cast-after-stories-free", spec, project,
            )
        finally:
            stances.pop()
        carriers = [cid for cid, card in characters.items() if sentinel in card]
        self.assertEqual(
            ["hoshino"], carriers,
            f"stance 는 subject 카드에만 나와야 한다: {carriers}",
        )

    def test_stances_have_a_real_other_party_and_no_speculation(self):
        """A stance points at someone else, and states what is established.

        Self-targeting slipped in when group labels were split per member, and
        the runtime silently dropped those rows rather than failing. Wording
        like `추정`/`암시`/`모종` describes the work from outside instead of
        telling the character how to act, so it does not belong in runtime data.
        """
        speculation = re.compile(r"추정|암시|모종|흔적이 있|접점이 있는 묘사")
        self_targeted, speculative = [], []
        for data in self.project.relations.values():
            for stance in data.get("stances") or []:
                subject = stance.get("subject")
                if stance.get("toward_character") == subject:
                    self_targeted.append(subject)
                if speculation.search(str(stance.get("text") or "")):
                    speculative.append(
                        (subject, stance.get("toward_character")
                         or stance.get("toward_group")))
        self.assertFalse(self_targeted,
                         f"자기 자신을 대상으로 한 stance: {self_targeted}")
        self.assertFalse(speculative,
                         f"확정되지 않은 추측이 담긴 stance: {speculative}")

    def test_teacher_relation_is_stated_through_one_channel(self):
        """The teacher relationship has one home, not two.

        `relationship-memories` owns it. A `[x, sensei]` pair in 25-relations
        would render a second, independently edited copy into the same card.

        Characters already moved to `teacher_relation` are gated. The ones still
        on the legacy `relation_delta` field are printed as the remaining
        migration list rather than failing a build that has not reached them
        yet — the gate tightens on its own as each one is migrated.
        """
        migrated, pending = [], []
        for data in self.project.relations.values():
            for rel in data.get("relations") or []:
                pair = rel.get("between") or []
                if "sensei" not in pair and "teacher" not in pair:
                    continue
                other = next((x for x in pair if x not in ("sensei", "teacher")), None)
                memory = (self.project.relationship_memories.get("characters")
                          or {}).get(other) or {}
                if (memory.get("teacher_relation") or {}).get("current"):
                    migrated.append(other)
                elif memory.get("relation_delta"):
                    pending.append(other)

        self.assertFalse(
            migrated,
            "teacher_relation 으로 옮긴 인물인데 25-relations 에도 선생 관계가 남아 있다: "
            f"{sorted(set(migrated))}",
        )
        if pending:
            print(
                f"\n[teacher relation still in two places] {len(set(pending))}건: "
                + ", ".join(sorted(set(pending)))
            )

    def test_migrated_teacher_prose_is_gone_from_the_nine_cards(self):
        """Pins the nine cards whose `**선생님과의 관계**` prose was migrated.

        Scope is exactly those nine plus the heading itself — this does not
        catch orphaned bodies under other headings in general. utaha is listed
        explicitly because its body sat on the following line, so deleting only
        the heading once left the sentence stranded under `전투 및 발명품` and the
        card stated the bond twice.
        """
        migrated = {
            "utaha": "선생님을 깊이 신뢰하며 호의적이다. 작업할 때 선생님이 곁에 있어 주는 것을 좋아하고",
            "asuna": "꼬리를 흔드는 강아지처럼 시종일관 들떠있으며",
            # the term itself survives as an official anchor and in the
            # not-yet-migrated 관계 운용; only this phrasing was the prose copy
            "karin": "업계포상(발로 밟아달라 등)",
            "hinata": "핑크빛 소문의 주인공",
            "sakurako": "엄숙함을 풀고 엉뚱하고 여린 소녀의 모습을 많이 보여줍니다",
            "izumi": "맛있는 것을 함께 먹으러 가자고 자주 조릅니다",
            "suzumi": "긴장해서 실수하거나 쑥스러워하는 풋풋한 모습을 많이 보여줍니다",
            "fubuki": "부드러운 유대감을 보여준다",
            "fuuka": "**선생님과의 관계**",
        }
        for cid, stale in migrated.items():
            self.assertNotIn(stale, self.characters[cid], cid)

        offenders = [cid for cid, card in self.characters.items()
                     if re.search(r"\*\*선생(님)?과의 관계:?\*\*", card)]
        self.assertFalse(
            offenders,
            f"'선생님과의 관계' 산문 소제목이 남아 있다: {offenders}",
        )

    def test_written_teacher_relation_reaches_every_living_character(self):
        """`campaign_relation` records how the favour index was built.

        It is not a statement about whether a relationship exists, so gating the
        rendered text on it silently dropped the hand-written relation for
        characters whose bond comes from the main story rather than a favour
        route. Only the deceased case suppresses it.

        Checked inside `현재 상태` specifically: a card that still carried the
        sentence in some legacy prose section would otherwise pass while the
        section this owns was broken.
        """
        memories = (self.project.relationship_memories.get("characters") or {})
        missing_current, missing_behavior = [], []
        for cid, card in self.characters.items():
            entry = memories.get(cid) or {}
            if entry.get("campaign_relation") == "not_applicable_deceased":
                self.assertIn("현재는 사망 상태다", card, cid)
                continue
            meta = self.project.characters[cid].meta
            if (meta.get("availability") or {}).get("default") == "mentioned_only":
                # 실종·기록 속 인물은 선생과 마주친 적이 없다. 관계가 적혀 있어도
                # 카드는 "적힌 범위만" 안내만 내보낸다.
                self.assertIn("선생과의 관계는 이 카드에 적힌 범위만", card, cid)
                self.assertNotIn("선생과의 현재 관계", card, cid)
                continue
            teacher = entry.get("teacher_relation") or {}
            current = " ".join(str(teacher.get("current")
                                   or entry.get("relation_delta") or "").split())
            behavior = " ".join(str(teacher.get("behavior") or "").split())
            section = self.sections(card).get("현재 상태", "")
            if current and current not in section:
                missing_current.append(cid)
            if behavior and behavior not in section:
                missing_behavior.append(cid)

        self.assertFalse(
            missing_current,
            f"작성된 선생 관계가 `현재 상태`에 없다: {missing_current}",
        )
        self.assertFalse(
            missing_behavior,
            f"teacher_relation.behavior 가 `현재 상태`에 없다: {missing_behavior}",
        )
        # regression-sensitive characters: two are indexed specially and one
        # was previously mis-flagged as such
        for cid in ("arona", "plana", "shiroko_terror"):
            section = self.sections(self.characters[cid]).get("현재 상태", "")
            self.assertIn("- 선생과의 현재 관계:", section, cid)
            self.assertNotIn("선생과의 관계는 이 카드에 적힌 범위만 사용한다",
                             section, cid)

    def test_every_character_resolves_to_their_corpus_speaker_name(self):
        """A card must be findable in the corpus by at least one of its names.

        `meta.name` is not always the speaker label: akari's card says
        `와니부치 아카리` while every line and folder in the corpus says `아카리`.
        Matching on `name` alone reported her as absent from a corpus she
        appears throughout, which made an audit read as complete when it had
        skipped her. Aliases have to be part of the lookup.
        """
        corpus = ROOT / "corpus" / "official_dialogue"
        if not corpus.is_dir():
            self.skipTest("corpus 없음")
        joined = "\n".join(path.read_text(encoding="utf-8", errors="replace")
                           for path in corpus.rglob("*.txt"))

        # akari is the pinned case. Her card used to carry the full name in
        # `name`, so a `name`-only lookup reported her as absent from a corpus
        # she appears throughout, and an audit skipped her while reading as
        # complete. Both the split and the alias fallback are checked.
        akari = self.project.characters["akari"]
        self.assertEqual("아카리", str(akari.meta.get("name")))
        self.assertEqual("와니부치 아카리", str(akari.meta.get("name_full")))

        missing = []
        for cid, ch in self.project.characters.items():
            if cid in ("sensei", "shiroko_terror_chroma"):
                continue
            labels = [str(ch.meta.get("name") or "")]
            labels += [str(a) for a in (ch.meta.get("aliases") or [])]
            labels = [x for x in labels if x and re.search(r"[가-힣]", x)]
            if labels and not any(f"\n{x}" in joined for x in labels):
                missing.append(cid)
        # a card with no corpus presence at all is a data question, not a bug,
        # so this only pins that the lookup itself still works
        self.assertIn("akari", self.project.characters)
        self.assertNotIn("akari", missing,
                         "akari 를 코퍼스에서 찾지 못한다 — 이름 해석이 다시 깨졌다")

    def test_special_campaign_mapping_matches_who_actually_lacks_favor_stories(self):
        """`campaign_relation` describes how the favour index was derived.

        A character with real favour stories must not be listed as having none:
        the importer would then write metadata that contradicts the story titles
        sitting right beside it. `shiroko_terror` was mis-flagged this way and
        the renderer no longer makes the mistake visible, so it is pinned here.
        """
        from import_relationship_memories import SPECIAL_CAMPAIGN_RELATION

        memories = (self.project.relationship_memories.get("characters") or {})
        self.assertNotIn(
            "shiroko_terror", SPECIAL_CAMPAIGN_RELATION,
            "시로코*테러는 공식 인연 스토리가 색인되어 있어 special mapping 대상이 아니다",
        )
        for cid, expected in SPECIAL_CAMPAIGN_RELATION.items():
            entry = memories.get(cid) or {}
            self.assertEqual(expected, entry.get("campaign_relation"), cid)
            if expected != "not_applicable_deceased":
                self.assertFalse(
                    entry.get("story_titles"),
                    f"{cid}: 인연 스토리가 있는데 special mapping 에 있다",
                )
        # and nobody outside the mapping carries a special value
        for cid, entry in memories.items():
            if not isinstance(entry, dict) or cid in SPECIAL_CAMPAIGN_RELATION:
                continue
            self.assertEqual(
                "all_published_at_cutoff_completed",
                entry.get("campaign_relation"),
                f"{cid}: special mapping 밖인데 특수 campaign_relation 을 갖고 있다",
            )

    def test_missing_relationship_memory_file_fails_validation(self):
        """A broken path must fail loudly, not validate an empty dict.

        The teacher-relation checks read this file. If loading it degraded to
        `{}` on error, every one of those checks would pass no matter what the
        YAML said — the exact silent-pass this loader was added to remove.
        """
        import validate as validate_module

        project = load_project()
        project.relationship_memories = {}
        project.config = {"bundles": {"broken": {"state": "src/15-timeline/states/does-not-exist.yaml"}}}
        with self.assertRaises(BuildError):
            validate_module.relationship_memories(project)

        # a state that exists but points at a missing memory file
        broken_state = ROOT / "build" / "_test_broken_state.yaml"
        broken_state.write_text(
            "campaign: test\ncontinuity:\n"
            "  relationship_memory_ref: src/15-timeline/nope.yaml\n",
            encoding="utf-8",
        )
        try:
            project.config = {"bundles": {"broken": {"state": "build/_test_broken_state.yaml"}}}
            with self.assertRaises(BuildError):
                validate_module.relationship_memories(project)

            # a state with no memory reference at all must not fall through to
            # an empty dict either
            broken_state.write_text("campaign: test\ncontinuity: {}\n",
                                    encoding="utf-8")
            with self.assertRaises(BuildError):
                validate_module.relationship_memories(project)
        finally:
            broken_state.unlink()

        project.config = {"bundles": {}}
        with self.assertRaises(BuildError):
            validate_module.relationship_memories(project)

    def test_reimporting_relationship_memories_keeps_curated_teacher_relation(self):
        """The importer rebuilds this file from the archive snapshot.

        `teacher_relation` is written by hand from official dialogue and cannot
        be derived from that snapshot, so a re-import must carry it through —
        otherwise the migration silently reverts the next time anyone refreshes
        the index. The legacy `relation_delta` must not come back alongside it.
        """
        from import_relationship_memories import merge_curated_memory

        def generated(**extra):
            base = {"name": "테스트", "relation_delta": "재생성된 값",
                    "story_titles": [], "index_status": "no_matching_student_in_local_snapshot"}
            base.update(extra)
            return base

        # 1) migrated entry: teacher_relation survives, legacy field is dropped
        curated = {"teacher_relation": {"current": "확정 관계", "behavior": "일상 태도"}}
        merged = merge_curated_memory(generated(), curated)
        self.assertEqual(curated["teacher_relation"], merged["teacher_relation"])
        self.assertNotIn("relation_delta", merged)

        # 2) not migrated: the curated legacy field wins over the regenerated one
        merged = merge_curated_memory(generated(), {"relation_delta": "손으로 쓴 값"})
        self.assertEqual("손으로 쓴 값", merged["relation_delta"])
        self.assertNotIn("teacher_relation", merged)

        # 3) a brand-new character keeps whatever was generated
        merged = merge_curated_memory(generated(), {})
        self.assertEqual("재생성된 값", merged["relation_delta"])

        # 4) every official index status is preserved, not just one spelling
        for status in ("indexed_from_official_dialogue_corpus",
                       "indexed_from_official_main_event_corpus",
                       "indexed_from_official_corpus_including_variants"):
            merged = merge_curated_memory(
                generated(),
                {"index_status": status, "story_titles": ["보존된 제목"]},
            )
            self.assertEqual(status, merged["index_status"], status)
            self.assertEqual(["보존된 제목"], merged["story_titles"], status)

        # 5) a non-official status does not override the fresh index
        merged = merge_curated_memory(
            generated(),
            {"index_status": "indexed_from_korean_scenario_titles",
             "story_titles": ["덮어써도 되는 제목"]},
        )
        self.assertEqual("no_matching_student_in_local_snapshot", merged["index_status"])

        # 6) the real file's migrated entries must round-trip unchanged
        memories = (self.project.relationship_memories.get("characters") or {})
        migrated = {cid: entry for cid, entry in memories.items()
                    if isinstance(entry, dict) and entry.get("teacher_relation")}
        self.assertTrue(migrated, "teacher_relation 을 가진 항목이 없다")
        for cid, entry in migrated.items():
            merged = merge_curated_memory(generated(), entry)
            self.assertEqual(entry["teacher_relation"], merged["teacher_relation"], cid)
            self.assertNotIn("relation_delta", merged, cid)

    def test_speech_contract_restatements_are_reported(self):
        """Report-only: `말투` bullets that only re-say the `말투 규칙` contract.

        frontmatter `speech` is the checked SSOT for form, self-reference,
        teacher term and verbal markers. A `말투` bullet earns its place by
        showing rhythm or a worked example; one that merely repeats a contract
        value in prose is a second, unchecked copy. Printed as a work list —
        these are hand-written and must be edited case by case, never swept.
        """
        flagged = []
        for cid, card in sorted(self.characters.items()):
            parts = self.sections(card)
            rules, body = parts.get("말투 규칙"), parts.get("말투")
            if not rules or not body:
                continue
            speech = self.project.characters[cid].meta.get("speech") or {}
            tokens = {str(speech.get(key)) for key in ("self_ref", "teacher_term")
                      if speech.get(key)}
            tokens |= {str(m) for m in (speech.get("markers") or [])}
            tokens |= {word for word in ("존댓말", "반말") if word in rules}
            tokens = {t for t in tokens if len(t) >= 2}
            for line in body.splitlines():
                stripped = line.strip()
                if not stripped.startswith("- "):
                    continue
                # A bullet carrying a quoted example is teaching rhythm, not
                # restating the contract.
                if any(mark in stripped for mark in ("`", "“", "‘")):
                    continue
                hits = sorted(t for t in tokens if t in stripped)
                if hits:
                    flagged.append((cid, hits, stripped[:60]))
        if flagged:
            cards = sorted({cid for cid, _hits, _text in flagged})
            print(
                f"\n[speech contract restated in prose] "
                f"{len(flagged)}줄 / 카드 {len(cards)}개"
            )
            for cid, hits, text in flagged[:15]:
                # 보고 전용이므로 콘솔 코덱(cp949)이 못 쓰는 글자가 섞여도
                # 스위트를 죽이지 않는다. `⋯` 하나로 전체가 ERROR 가 됐었다.
                line = f"  {cid}: {'|'.join(hits)} :: {text}"
                print(line.encode(sys.stdout.encoding or "utf-8",
                                  "replace").decode(sys.stdout.encoding
                                                    or "utf-8"))
            if len(flagged) > 15:
                print(f"  … 외 {len(flagged) - 15}줄")


class SpeechContractTests(unittest.TestCase):
    """Pins the 말투 계약 to what the characters actually say in the corpus.

    These are the values a mechanical audit got wrong before it was corrected,
    so each one is a trap the next audit can fall into again:

    * Korean puts the address term last. `잘 지내셨습니까, 선생님!` is 합니다체,
      but a regex anchored to the end of the line reads `선생님!` and calls it
      반말 — that is how fuyu was recorded as informal with the teacher.
    * 코노카 contracts 습니까/습니다 to 슴까/슴다. Polite, but invisible to a
      `습니다` search.
    * 츠루기 says `나` only inside parenthesised inner monologue. Out loud it is
      `제가`, `실례했습니다`, `안녕하십니까`.
    * A `register_note` and the template's exclusive clause contradicted each
      other: the card said 해요체를 쓰지 않는다 and then that 해요체가 섞인다.
    """

    @classmethod
    def setUpClass(cls):
        cls.project = load_project()
        config = load_yaml(ROOT / "build" / "config.yaml")
        spec = config["bundles"]["all-cast-after-stories-free"]
        cls.core, cls.characters = build_runtime(
            "all-cast-after-stories-free", spec, cls.project,
        )

    def speech(self, cid):
        return self.project.characters[cid].meta.get("speech") or {}

    def test_characters_who_are_plain_with_the_teacher_stay_plain(self):
        """미노리의 선생 대사 30줄에 존댓말은 0줄, 마리나는 66줄 중 0줄이다."""
        for cid in ("kokuriko", "kuzunoha", "marina", "minori",
                    "rena", "ritsu", "suou", "tsubasa"):
            with self.subTest(cid):
                self.assertEqual("informal", self.speech(cid).get("to_teacher"))
                self.assertIn("반말을 쓴다", self.characters[cid])

    def test_characters_who_are_polite_with_the_teacher_stay_polite(self):
        for cid in ("akemi", "hanako", "sumire", "tsurugi", "fuyu", "konoka"):
            with self.subTest(cid):
                self.assertEqual("formal", self.speech(cid).get("to_teacher"))
                self.assertIn("존댓말", self.characters[cid])

    def test_tsurugi_speaks_to_the_teacher_in_hapsyo_and_calls_herself_jeo(self):
        sp = self.speech("tsurugi")
        self.assertEqual("hapsyo", sp.get("register"))
        self.assertEqual("저", sp.get("self_ref"))
        self.assertIn('자신을 "저"라고 지칭한다', self.characters["tsurugi"])

    def test_konoka_keeps_her_contracted_polite_ending(self):
        self.assertIn("슴다", self.characters["konoka"])

    def test_register_is_absent_where_the_character_is_never_polite(self):
        """`register` renders as 존댓말은 …체를 쓴다, so it needs a 존댓말."""
        for cid in ("kokuriko", "minori", "suou", "tsubasa", "kuzunoha", "rena"):
            with self.subTest(cid):
                self.assertIsNone(self.speech(cid).get("register"))
                self.assertNotIn("존댓말은", self.characters[cid])

    def test_a_register_note_replaces_the_exclusive_clause(self):
        for cid, card in self.characters.items():
            note = (self.project.characters[cid].meta.get("speech") or {}
                    ).get("register_note")
            if not note:
                continue
            with self.subTest(cid):
                self.assertNotIn("어미는 쓰지 않는다", card)
                self.assertNotIn("격식체는 쓰지 않는다", card)

    def test_characters_who_speak_of_themselves_by_name_keep_doing_so(self):
        """이즈나 says `이즈나는` 219 times and `저는/제가` 11 times.

        The card said `self_ref: 저`, so the runtime instructed the opposite of
        what she does in every line she has. Third person is the whole texture
        of these characters, not a quirk to normalise away.
        """
        for cid, name in (("izuna", "이즈나"), ("pina", "피나"),
                          ("hikari", "히카리"), ("ibuki", "이부키"),
                          ("alice", "아리스")):
            with self.subTest(cid):
                sp = self.project.characters[cid].meta.get("speech") or {}
                self.assertEqual(name, sp.get("self_ref"))
                self.assertIn(f'자신을 "{name}"라고 지칭한다',
                              self.characters[cid])
                self.assertIn("자기 자신을 3인칭으로 부른다", self.characters[cid])

    def test_signature_habits_survive_on_the_card(self):
        """A long card can still be a generic one.

        Measured against the corpus, these were the words that separate the
        character from everyone else, and none of them were anywhere on her
        card: 레나 shrieks `샤아아악!` fourteen times, 체리노 names her rubber
        duck and recites every title she holds, 이즈미 slurps mid-sentence, and
        스바루 reasons in the vocabulary of the 경전.
        """
        for cid, word in (("rena", "샤아아악"), ("rena", "츠치노코"),
                          ("cherino", "러버덕"), ("cherino", "서기장이자"),
                          ("izumi", "츄릅"), ("izumi", "오세치"),
                          ("subaru", "계시록"), ("subaru", "나팔"),
                          ("mirai", "하이퍼 음이온")):
            with self.subTest(cid=cid, word=word):
                self.assertIn(word, self.characters[cid])

    def test_no_card_asks_for_japanese_sentence_endings(self):
        """이즈나's card asked for `~고자루`/`~데스`, which appear zero times.

        Those come from the Japanese script. Handed to the model they produce
        Japanese endings inside Korean dialogue; her actual marker is `닌닌`.
        """
        for cid, card in self.characters.items():
            for ending in ("고자루", "데스", "데구소", "나노다"):
                with self.subTest(cid=cid, ending=ending):
                    self.assertNotIn(ending, card)

    def test_every_declared_speech_exception_reaches_the_card(self):
        """`to_student` 는 카드에 적혀 있으면서 빌드가 읽지 않던 필드였다.

        그동안 학생에게 반말을 쓴다고 선언한 80장이 정반대 문장인
        `상대에 따라 형식을 바꾸지 않는다` 를 달고 나갔다. 필드를 되살린 뒤에도
        같은 일이 조용히 반복되지 않도록, 선언한 예외는 반드시 문장이 되고
        예외가 없을 때만 불변을 주장하도록 못박는다.
        """
        pair_exceptions = set()
        for data in self.project.relations.values():
            for row in data.get("register_between") or []:
                if row.get("subject"):
                    pair_exceptions.add(row["subject"])

        for cid, card in self.characters.items():
            sp = self.speech(cid)
            form = sp.get("form")
            if not form:
                continue
            with self.subTest(cid):
                exceptions = [audience for audience, key
                              in (("선생", "to_teacher"), ("학생", "to_student"))
                              if sp.get(key) and sp[key] != form]
                if exceptions:
                    self.assertNotIn("상대에 따라 형식을 바꾸지 않는다", card)
                    for audience in exceptions:
                        self.assertIn(f"{audience}에게는", card)
                elif cid in pair_exceptions:
                    # 짝별 예외가 있으면 불변을 주장할 수 없다. 시즈코 카드가
                    # `형식을 바꾸지 않는다` 뒤에 `우미카에게는 반말`을 달았다.
                    self.assertNotIn("상대에 따라 형식을 바꾸지 않는다", card)
                else:
                    self.assertIn("상대에 따라 형식을 바꾸지 않는다", card)

    def test_pair_register_exceptions_reach_the_card(self):
        """`register_between` 은 학생 전체에 값 하나인 to_student 로는 못 적는다.

        호시노는 후배에게 반말이면서 유메에게만 존댓말이고, 노도카는 반대로
        대부분에게 존댓말이면서 시구레에게만 반말이다. 상대를 특정할 수 있는
        공식 대사만 세어 관계 SSOT에 적었으므로, 카드까지 실제로 닿는지 본다.
        """
        seen = 0
        for data in self.project.relations.values():
            for row in data.get("register_between") or []:
                cid = row.get("subject")
                card = self.characters.get(cid)
                if not card:
                    continue
                for target, level in (row.get("forms") or {}).items():
                    name = self.project.subject_name(target)
                    with self.subTest(cid=cid, target=target):
                        self.assertIn(name, card)
                        self.assertIn(f"에게는 {level}을 쓴다", card)
                    seen += 1
        self.assertGreaterEqual(seen, 8)

    def test_students_who_never_drop_into_반말_are_not_marked_informal(self):
        """또래 반말이 코퍼스에 없는데 `to_student: informal` 이던 카드들.

        하스미는 선생 대사를 뺀 519줄이 전부 존댓말이고, 히마리는 961줄 중
        검증된 반말이 둘뿐이다. 반대로 니코·아야네는 같은 기준에서 또래 반말이
        분명하므로 남는다.
        """
        for cid in ("hasumi", "himari", "hifumi", "noa", "nonomi", "hiyori",
                    "momiji", "takane", "tomoe", "mashiro", "mine", "rin",
                    # 아래 넷은 동아리 스토리가 결정적이었다. 캐릭터 단위 집계로는
                    # 혼잣말이 반말로 잡혀 애매했지만, 부원끼리 말하는 장면에서는
                    # 급양부 주리 19:0, 인법연구부 이즈나 16:0,
                    # 세미나·C&C 아카네 19:0, 트레이닝부 레이 38:1 이다.
                    "juri", "izuna", "akane", "rei",
                    # 아래는 짝별 측정이 결정적이었다. 상대를 특정해서 세어 보니
                    # 측정된 모든 상대에게 존댓말이고, 남은 반말은 혼잣말이나
                    # 감탄이었다. 아야네 64:0, 칸나 22:6(코노카만 반말),
                    # 유키노 17:7(미야코만 반말), 니야 91:0, 카야 65:0.
                    "ayane", "kanna", "yukino", "niya", "kaya", "subaru",
                    "miyo", "sora", "kaguya", "mai", "nodoka", "shizuko",
                    "azami",
                    # Favor 를 빼고 다시 재니 이 넷도 상대를 특정한 대사가
                    # 전부 존댓말이었다. 니코 존댓상대 7명 대 반말 0명,
                    # 슈로 4대0, 우이 2대0, 코코나는 슌에게만 반말이다.
                    "niko", "shuro", "ui", "kokona"):
            with self.subTest(cid):
                self.assertEqual("formal", self.speech(cid).get("to_student"))
        # 츠루기는 한 번 formal 로 잘못 뒤집었다가 되돌렸다. 코퍼스 636줄 중
        # 344줄이 호감도라 선생 대상 대사가 학생 상대로 집계된 탓이다.
        # 부원에게는 `진정해.`, `……물러나, 마시로.`, `교대할까?` 로 반말이다.
        for cid in ("airi", "tsurugi"):
            with self.subTest(cid):
                sp = self.speech(cid)
                self.assertEqual("informal", sp.get("to_student"))
                # `학생에게는` 절은 form 과 갈릴 때만 찍힌다. 츠루기는 form
                # 자체가 informal 이라 `평소 반말을 쓰고, 선생에게는 존댓말`로 끝난다.
                if sp.get("form") != "informal":
                    self.assertIn("학생에게는 반말", self.characters[cid])
                else:
                    self.assertIn("평소 반말을 쓰고", self.characters[cid])

    def test_the_sensei_card_gives_the_model_nothing_to_speak_with(self):
        """선생의 대사는 사용자가 쓴다. 카드에 표본이 있으면 모델이 사칭한다.

        `## 말투` 절이 있으면 모델은 채울 자리가 있다고 읽고, 인용된 선생 대사는
        그대로 말투 표본이 된다. 실제로 `이 위치에서라면 이오리의 다리가 더 잘
        보이거든`, `반드시 그게 지금일 필요는 없잖아?` 가 카드에 있었다.
        학생이 선생에 대해 하는 말은 학생의 대사이므로 남긴다.
        """
        card = self.characters["sensei"]
        self.assertNotIn("**말투**", card)
        self.assertNotIn("말투 규칙", card)
        self.assertNotIn("말버릇", card)
        source = (ROOT / "src/20-characters/shale/sensei.md").read_text(encoding="utf-8")
        self.assertNotIn("## 말투", source)
        self.assertNotIn("speech:", source)

    def test_address_forms_space_the_honorific_but_keep_titles(self):
        """생성표가 관측 호칭을 공백 없이 정규화해 카드에 붙어 나왔다.

        `아즈사씨`, `키리노양`, `히나부장` 처럼 찍혔는데, 공식 대사는 이름 뒤
        접미어를 예외 없이 띄운다 — 쨩 1689:9, 씨 724:3, 선배 700:0, 님 306:11.
        생성표는 재생성되므로 데이터가 아니라 렌더링에서 띄운다.

        다만 접미어로 끝난다고 무조건 쪼개면 직함이 깨진다. `선도부장` 은
        선도부의 장이지 이름 + `부장` 이 아니다. 그래서 접미어를 뗀 앞부분이
        그 인물의 이름일 때만 띄우고, 이미 띄어 둔 것은 건드리지 않는다.
        """
        import re
        attached, doubled = [], []
        for cid, card in self.characters.items():
            for m in re.finditer(r'"([^"]+)"', card):
                term = m.group(1)
                # 가족어와 `님` 이 붙은 직함까지 본다. 앞의 목록만
                # 검사할 때 `레이죠언니`, `루미회장님`, `마리나위원장님`,
                # `세나선배님` 이 그대로 통과해 카드에 나갔다.
                if re.fullmatch(
                        r"[가-힣]{2,8}(씨|양|쨩|선배|공|언니|누나|오빠"
                        r"|회장님|위원장님|부장님|단장님|교관님|선배님|문주님)",
                        term):
                    attached.append((cid, term))
                if re.search(r"\s{2,}", term):
                    doubled.append((cid, term))
        self.assertEqual([], attached, "호칭 접미어가 이름에 붙어 있다")
        self.assertEqual([], doubled, "이미 띄어 둔 호칭을 또 띄웠다")
        # 성과 이름을 함께 쓴 호칭도 접미어만 떨어져야 한다.
        self.assertIn('"아지타니 히후미 씨"', self.characters["hasumi"])

    def test_no_card_prints_an_untranslated_speech_enum(self):
        for cid, card in self.characters.items():
            for enum in ("formal", "informal", "polite",
                         "haeyo", "hapsyo", "mixed"):
                with self.subTest(cid=cid, enum=enum):
                    self.assertNotIn(f"{enum}을 쓴다", card)
                    self.assertNotIn(f"{enum}를 쓴다", card)


class VariantIsClothingTests(unittest.TestCase):
    """A costume is not a second character, and not a switch for a personality.

    아이리(통상) and 아이리(밴드) are one student who grew. The band story is
    where she learns that the ordinary days she makes are her own strength, so
    that has to be true of her in her school uniform too. Three things used to
    say otherwise on the card: an anchor labelled `밴드·숨은 고집`, a quoted
    scene where the speaker is `아이리 밴드`, and a `변형` list that read like a
    menu of modes.
    """

    @classmethod
    def setUpClass(cls):
        cls.project = load_project()
        config = load_yaml(ROOT / "build" / "config.yaml")
        spec = config["bundles"]["all-cast-after-stories-free"]
        cls.core, cls.characters = build_runtime(
            "all-cast-after-stories-free", spec, cls.project,
        )

    def test_no_anchor_label_is_gated_behind_a_costume(self):
        failures = []
        for cid, card in self.characters.items():
            ch = self.project.characters[cid]
            labels = {"통상"} | {
                VARIANT_LABELS.get(str(k), str(k))
                for k in (ch.meta.get("variants") or {})
            }
            labels |= {
                raw[4:].split("—", 1)[1].strip()
                for raw in ch.sections.get("변형", [])
                if raw.startswith("### ") and "—" in raw
            }
            for line in card.splitlines():
                m = re.match(r"^- ([^:·・]{1,12})[·・]", line.strip())
                if m and m.group(1).strip() in labels:
                    failures.append(f"{cid}: {line.strip()[:50]}")
        self.assertFalse(failures, "\n".join(failures))

    def test_quoted_scenes_name_one_speaker_per_character(self):
        aliases = speaker_aliases(self.project)
        failures = []
        for cid, card in self.characters.items():
            for line in card.splitlines():
                m = re.match(r"^> ([^:\n]{1,24}):", line.strip())
                if not m:
                    continue
                who = m.group(1).strip()
                if base_speaker(who, aliases) != who and who not in aliases:
                    failures.append(f"{cid}: {who}")
        self.assertFalse(failures, "\n".join(sorted(set(failures))))

    def test_the_romance_disclaimer_is_not_stamped_onto_every_card(self):
        """core says it three times and core is read every turn.

        The renderer used to append "교제·고백은 미확정이다" to each character's
        teacher-relation line, which put the same sentence on 163 cards. A rule
        that applies to everyone belongs where everyone reads it, once.
        Characters whose own written relation mentions it are left alone.
        """
        self.assertIn("고백과 교제 성립은 사용자가 주도할 때만 진행한다",
                      self.core)
        memories = (self.project.relationship_memories.get("characters") or {})
        stamped = []
        for cid, card in self.characters.items():
            entry = memories.get(cid) or {}
            written = " ".join(str((entry.get("teacher_relation") or {})
                                   .get("current")
                                   or entry.get("relation_delta") or "").split())
            if "교제·고백은 미확정" in card and "교제" not in written:
                stamped.append(cid)
        self.assertFalse(stamped, f"카드에 다시 찍히고 있다: {stamped}")

    def test_no_card_shows_the_authoring_template_as_a_memory(self):
        """`선생과의 현재 관계` must be a memory, not a note to the writer.

        Six cards printed "…라는 핵심은 유지한다. 친밀함은 개인적인 부탁, 취향,
        약한 감정을 먼저 보여 주는 빈도의 변화로 나타난다." — instructions for
        whoever fills the card in, handed to the model as what the character
        remembers about the teacher.
        """
        template = ("친밀함은 개인적인 부탁, 취향, 약한 감정을 먼저 보여 주는 "
                    "빈도의 변화로 나타난다")
        for cid, card in self.characters.items():
            with self.subTest(cid):
                self.assertNotIn(template, card)
                self.assertNotIn("라는 핵심은 유지한다", card)

    def test_shiroko_terror_is_not_absorbed_into_shiroko(self):
        """`시로코 테러` is a separate card, not 시로코 in other clothes."""
        aliases = speaker_aliases(self.project)
        self.assertEqual("시로코*테러", base_speaker("시로코 테러", aliases))
        self.assertEqual("시로코*테러", base_speaker("시로코 테러 무소속", aliases))
        self.assertEqual("시로코", base_speaker("시로코 라이딩", aliases))

    def test_the_costume_list_says_it_is_only_appearance(self):
        listed = [cid for cid, card in self.characters.items()
                  if "**다른 복장**" in card]
        self.assertGreater(len(listed), 40)
        for cid in listed:
            with self.subTest(cid):
                self.assertIn("성장·성격·관계·기억은 위의 현재 상태를 그대로 "
                              "유지하며", self.characters[cid])
                self.assertNotIn("**변형**", self.characters[cid])


class CorpusAttributionTests(unittest.TestCase):
    """Quotes have to come from the mouth they are credited to.

    `[s]`, `[s3]`, `[ns5]` mark the teacher's choice bubbles and their
    continuations. They carry no speaker label, so once the tag is stripped
    they read as bare quoted lines - and a research pass that strips tags
    before looking cannot tell them from a student's line or from narration.
    That is how the teacher reading Saki's diary aloud ended up filed as
    Saki's own speech anchor.

    The existing anchor and scene tests only ask whether the quote appears
    somewhere in the cited file, so both would have passed it. These ask who
    actually says it.
    """

    CARDS = ROOT / "src" / "20-characters"
    CORPUS = ROOT / "corpus" / "official_dialogue"

    TAG = re.compile(r"\[[^\]]*\]")
    TEACHER_TAG = re.compile(r"^\s*(?:\[[^\]]*\]\s*)*\[n?s\d*\]")
    SPEAKER = re.compile(r"^([^:\n]{1,40}):\s*(.*)$")
    ANCHOR = re.compile(r'^- ([^:]+):\s*“(.+?)”\s*—\s*`([^`]+\.txt)`\s*$', re.M)
    SOURCE = re.compile(r"^- 출처: `([^`]+\.txt)`\s*$")
    TURN = re.compile(r"^> ([^:\n]{1,40}):\s*(.*)$")
    # A label can be prefixed by how the line is presented on screen.
    PRESENTATION = re.compile(r"^(?:(?:통신|복면|알바|무소속|꼬마|샤인캣)\s*)+")

    @classmethod
    def setUpClass(cls) -> None:
        cls._lines: dict[Path, list] = {}

    def bare(self, text: str) -> str:
        text = self.TAG.sub("", text).replace("#n", " ").replace("@", " ")
        text = re.sub(r"\s+", " ", text).strip()
        return text.strip("\"'“”‘’()（）―— ").strip()

    def lines_of(self, path: Path) -> list:
        """[(kind, speaker, text)] with kind in teacher/labelled/other."""
        if path not in self._lines:
            rows = []
            for raw in path.read_text(encoding="utf-8").splitlines():
                if self.TEACHER_TAG.match(raw):
                    rows.append(("teacher", "선생", self.bare(raw)))
                    continue
                line = self.bare(raw)
                if not line:
                    continue
                match = self.SPEAKER.match(line)
                if match:
                    rows.append(("labelled", match.group(1).strip(),
                                 self.bare(match.group(2))))
                else:
                    rows.append(("other", None, line))
            self._lines[path] = rows
        return self._lines[path]

    def speakers_of(self, path: Path, quote: str) -> set:
        want = self.bare(quote)
        if len(want) < 6:
            return set()
        return {kind for kind, _, text in self.lines_of(path) if want in text}

    def cards(self):
        for card in sorted(self.CARDS.rglob("*.md")):
            if card.name == "_schema.md":
                continue
            yield card, card.read_text(encoding="utf-8")

    def section(self, text: str, heading: str) -> str:
        if heading not in text:
            return ""
        return text.split(heading, 1)[1].split("\n## ", 1)[0]

    def test_no_anchor_quotes_a_teacher_choice_line(self) -> None:
        found = []
        for card, text in self.cards():
            for label, quote, rel in self.ANCHOR.findall(
                    self.section(text, "## 공식 대사 앵커")):
                path = self.CORPUS / Path(rel)
                if not path.is_file():
                    continue
                if self.speakers_of(path, quote) == {"teacher"}:
                    found.append(f"{card.name} [{label}] {quote} <- {rel}")
        self.assertFalse(found, "선생 선택지를 학생 앵커로 인용했다:\n"
                         + "\n".join(found))

    def test_no_scene_turn_puts_a_teacher_line_in_a_students_mouth(self) -> None:
        found = []
        for card, text in self.cards():
            source = None
            for line in self.section(text, "## 일상 RP 장면 앵커").splitlines():
                match = self.SOURCE.match(line)
                if match:
                    source = self.CORPUS / Path(match.group(1))
                    continue
                turn = self.TURN.match(line)
                if not turn or source is None or not source.is_file():
                    continue
                who, said = turn.group(1).strip(), turn.group(2)
                if who == "선생":
                    continue
                if self.speakers_of(source, said) == {"teacher"}:
                    found.append(f"{card.name} {who}: {said}")
        self.assertFalse(found, "선생 선택지를 학생 대사로 렌더했다:\n"
                         + "\n".join(found))

    def test_every_scene_has_its_own_character_speaking_in_it(self) -> None:
        """`카이` once carried three scenes it never appears in.

        A bare prefix test matched `카이저 제너럴` and `카이텐 레드`, the same
        way `키` once swallowed 키사키 and 키쿄. A scene the character says
        nothing in teaches the model someone else's voice.
        """
        project = load_project()
        found = []
        for card, text in self.cards():
            names = []
            for character in project.characters.values():
                if Path(character.path) == card:
                    names = [str(character.meta.get("name") or "")]
                    names += [str(a) for a in character.meta.get("aliases") or []]
                    break
            names = [n for n in names if n and re.search(r"[가-힣]", n)]
            if not names:
                continue
            source, speakers = None, []
            scenes = []
            for line in self.section(text, "## 일상 RP 장면 앵커").splitlines():
                match = self.SOURCE.match(line)
                if match:
                    if source:
                        scenes.append((source, speakers))
                    source, speakers = match.group(1), []
                    continue
                turn = self.TURN.match(line)
                if turn and source:
                    speakers.append(turn.group(1).strip())
            if source:
                scenes.append((source, speakers))

            for source, speakers in scenes:
                if not any(self._is_owner(self.PRESENTATION.sub("", who), names)
                           for who in speakers):
                    found.append(f"{card.name} <- {source} "
                                 f"({', '.join(sorted(set(speakers)))})")
        self.assertFalse(found, "카드 주인이 한 마디도 하지 않는 장면:\n"
                         + "\n".join(found))

    def test_no_scene_turn_credits_a_clubmate_under_someone_elses_name(self):
        """`니코 스바루` 는 니코가 아니라 스바루다.

        코퍼스는 화자 앞에 소속을 줄여 붙이기도 한다 - `니코메디아` 의 스바루는
        `니코 스바루` 로 나오고, 이 접두사가 SRT 의 니코와 글자까지 같다. 이름
        뒤에 공백이 오면 의상·상태 변형으로 보는 규칙이 여기서 깨져, 스바루의
        683 줄과 마이아의 58 줄이 통째로 니코의 것으로 넘어갈 수 있다.

        구분은 단순하다. 접두사 뒤에 오는 것이 `비무장` 같은 상태가 아니라
        다른 인물의 이름이면, 그 줄은 접두사 쪽 인물의 것이 아니다.
        """
        project = load_project()
        names = set()
        for character in project.characters.values():
            name = str(character.meta.get("name") or "")
            if name:
                names.add(name)
        found = []
        for card, text in self.cards():
            owner = next((c for c in project.characters.values()
                          if Path(c.path) == card), None)
            if owner is None:
                continue
            own = str(owner.meta.get("name") or "")
            if not own:
                continue
            for line in self.section(text, "## 일상 RP 장면 앵커").splitlines():
                turn = self.TURN.match(line)
                if not turn:
                    continue
                who = turn.group(1).strip()
                if not who.startswith(own + " "):
                    continue
                rest = who[len(own) + 1:].strip()
                if rest in names and rest != own:
                    found.append(f"{card.name}: `{who}` 는 {rest} 의 대사다")
        self.assertFalse(found, "소속 접두사를 인물로 오인했다:\n"
                         + "\n".join(found))

    def test_voice_line_sources_stay_a_narrow_registered_exception(self) -> None:
        """`ba.voice.ko` 출처는 원문 대조를 건너뛴다. 통로를 좁게 유지한다.

        기념일·카페·로비 보이스와 모모톡은 공식이지만 `corpus/official_dialogue/`
        에 없다 - 그 코퍼스는 스토리 대사만 담는다. 그래서 그런 인용은 대조에서
        빠지는데, 자유 문자열을 출처로 허용하면 검증을 피하려고 아무 줄에나 이
        표기를 붙일 수 있게 된다. 등록된 코드만 쓰게 하고, 전체 장면에서 차지하는
        비율에 상한을 둔다.
        """
        registered = re.compile(
            r"^- 출처: `(?:ba\.voice\.ko|ba\.momotalk)(?: /[^`]*)?`\s*$")
        loose = re.compile(r"^- 출처: (?!`[^`]+\.txt`\s*$)(.*)$")
        bad, voice, total = [], 0, 0
        for card, text in self.cards():
            for line in self.section(text, "## 일상 RP 장면 앵커").splitlines():
                if not line.startswith("- 출처:"):
                    continue
                total += 1
                if not loose.match(line):
                    continue
                if registered.match(line):
                    voice += 1
                else:
                    bad.append(f"{card.name}: {line.strip()}")
        self.assertFalse(bad, "등록되지 않은 출처 표기:\n" + "\n".join(bad))
        self.assertGreater(total, 100)
        self.assertLess(voice * 20, total,
                        f"보이스 출처가 너무 많다: {voice}/{total}")

    def test_club_scenes_come_from_the_cards_own_club(self) -> None:
        """`동아리 일상 티키타카` is the same-club everyday banter block.

        Group stories are filed by club, and characters turn up in other
        clubs' episodes all the time - 하루나 argues about karaage inside a
        선도부 meeting, 요시미 sits through a 정의실현부 one. So a phrase
        search alone will happily land in the wrong folder: 체리노's 행운의 편지
        scene is in `227호 특별반`, not `붉은겨울 사무국`. The block is only
        doing its job when the folder is a club the card actually belongs to.
        """
        project = load_project()
        clubs = project.orgs.get("clubs") or {}
        source = re.compile(r"- 출처: `(Group/([^/]+)/[^`]+)`")
        checked, found = 0, []
        for card, text in self.cards():
            if "**동아리 일상 티키타카**" not in text:
                continue
            block = text.split("**동아리 일상 티키타카**", 1)[1]
            match = source.search(block)
            self.assertIsNotNone(match, f"{card.name}: 출처가 Group 이 아니다")
            character = next(
                (c for c in project.characters.values()
                 if Path(c.path) == card), None)
            if character is None:
                continue
            academy = character.meta.get("academy")
            mine = [clubs.get(f"{academy}.{club}", str(club))
                    for club in (character.meta.get("club"),
                                 character.meta.get("club_secondary")) if club]
            checked += 1
            folder = match.group(2).replace(" ", "")
            if not any(folder == name.replace(" ", "") for name in mine):
                found.append(f"{card.name}: 소속={mine} 출처={match.group(2)}")
        self.assertGreater(checked, 0, "동아리 장면 블록이 하나도 없다")
        self.assertFalse(found, "남의 동아리 Group 을 동아리 장면으로 썼다:\n"
                         + "\n".join(found))

    @staticmethod
    def _is_owner(speaker: str, names: list) -> bool:
        for name in names:
            if speaker == name:
                return True
            # A costume or state suffix, never a longer character's name.
            if speaker.startswith(name) and re.match(
                    r"^[\s(（\[]|^ND\b|^\d", speaker[len(name):]):
                return True
        return False

class CanonicalNameTests(unittest.TestCase):
    """`고유 명칭` 절이 학원 문서와 코퍼스에서 떠내려가지 않게 잡는다.

    RP 중에 게헨나 선도부가 `풍기위원회`로 나온 적이 있다. 이것은 없는 것을
    지어낸 것이 아니라 다른 언어판의 실제 이름을 자신 있게 떠올린 것이라,
    `모르는 것을 채워 넣지 않는다` 계열의 금지가 전부 비껴간다. 방아쇠가
    당겨지려면 모델이 스스로 의심해야 하는데 이 경우에는 의심하지 않는다.

    그래서 정답을 항상 로드되는 자리에 두는 쪽으로 갔다. 표가 학원 문서와
    어긋나거나, 피해야 할 표기로 적어 둔 말이 실은 공식이었다면 그 자리는
    정답이 아니라 오답을 심는 자리가 된다. 두 방향을 모두 확인한다.
    """

    DOC = ROOT / "src" / "10-world" / "organizations.md"
    ACADEMIES = ROOT / "src" / "10-world" / "academies"
    CORPUS = ROOT / "corpus" / "official_dialogue"

    @classmethod
    def setUpClass(cls):
        cls.text = cls.DOC.read_text(encoding="utf-8")
        cls.titles = {}
        for path in sorted(cls.ACADEMIES.glob("*.md")):
            head = path.read_text(encoding="utf-8").splitlines()[0]
            cls.titles[head.lstrip("# ").split("(")[0].strip()] = path

    def rows(self):
        """`- **학원명**: 조직 · 조직` 줄을 (학원 문서, 학원명, 조직명) 으로 편다."""
        for line in self.text.splitlines():
            m = re.match(r"^- \*\*(.+?)\*\*:\s*(.+)$", line)
            if not m:
                continue
            academy, names = m.group(1).strip(), m.group(2)
            path = self.titles.get(academy)
            self.assertIsNotNone(path, f"학원 문서를 못 찾음: {academy}")
            for name in (n.strip() for n in names.split("·")):
                yield path, academy, name

    def test_every_listed_organisation_exists_in_its_academy_document(self):
        missing = []
        for path, academy, name in self.rows():
            if name not in path.read_text(encoding="utf-8"):
                missing.append(f"{academy}/{name}")
        self.assertEqual(missing, [], f"학원 문서에 없는 이름: {missing}")

    def test_names_to_avoid_never_appear_in_the_official_corpus(self):
        avoid = [a.strip() for a in
                 re.findall(r"^\| ([^|]+?) \| ", self.text, re.M)]
        avoid = [a for a in avoid if a != "쓰지 않는다"]
        self.assertGreaterEqual(len(avoid), 5)
        blob = "\n".join(
            f.read_text(encoding="utf-8", errors="replace")
            for f in self.CORPUS.rglob("*.txt"))
        wrong = [a for a in avoid if a in blob]
        self.assertEqual(
            wrong, [], f"공식 대사에 실제로 나오는데 금지어로 적혀 있다: {wrong}")

    def test_the_section_does_not_replace_reading_the_academy_document(self):
        """이름만 담았다는 사실을 절 자체가 밝혀야 한다.

        조직 목록이 core 에 생기면 학원 문서를 이미 읽은 셈이라고 넘겨짚기
        쉽다. 지역·시설은 여전히 core 에 없으므로 그 착각이 그대로 손실이다.
        """
        self.assertIn("이름을 안다는 이유로 학원 문서 열람을 건너뛰지 않는다",
                      self.text)
class StatusBarShapeTests(unittest.TestCase):
    """상태창 형식이 두 곳에 적혀 있으므로 둘이 어긋나지 않게 잡는다.

    `출력 계약`은 값을 채운 예시를, `모듈: 상태창`은 자리표시자를 담은
    틀을 갖는다. 턴 번호를 넣을 때 한쪽만 고치면 모델은 예시를 따라가고
    틀은 무시되거나 그 반대가 된다. 나무위키 추출기 둘이 같은 매칭 규칙을
    두 벌 갖고 있다가 한쪽만 고쳐져 케이가 통째로 빠졌던 것과 같은 모양의
    사고다.

    칸 자체를 비교하지 않고 각 칸을 여는 표지만 순서대로 본다. 예시에는
    `☀️ 화창함`이 들어가고 틀에는 `{날씨}`가 들어가므로 내용은 다르다.
    """

    MARKERS = ["🔢", "📅", "🕒", "🌐", "👥"]

    @classmethod
    def setUpClass(cls):
        cls.contract = (ROOT / "src" / "00-core" / "output-contract.md").read_text(
            encoding="utf-8")
        cls.module = (ROOT / "src" / "30-modules" / "statusbar.md").read_text(
            encoding="utf-8")

    def bar(self, text):
        m = re.search(r"^\*\*\[.+\]\*\*$", text, re.M)
        self.assertIsNotNone(m, "상태창 줄을 찾지 못했다")
        return m.group(0)

    def test_both_definitions_carry_the_same_fields_in_the_same_order(self):
        for name, text in (("출력 계약", self.contract), ("상태창 모듈", self.module)):
            bar = self.bar(text)
            found = [mk for mk in self.MARKERS if mk in bar]
            self.assertEqual(
                self.MARKERS, found,
                f"{name}의 상태창에 빠지거나 순서가 다른 칸이 있다: {bar}")
            self.assertLess(
                bar.index("🔢"), bar.index("📅"),
                f"{name}: 턴 번호가 날짜보다 앞에 와야 한다")

    def test_the_turn_number_is_defined_where_it_is_counted(self):
        """`T{번호}`가 무엇인지 어디에도 적혀 있지 않았다.

        장기 기억은 Event Log 를 `- T{번호} …` 로 쓰라고만 했고, 그 번호를
        어떻게 얻는지는 말하지 않았다. 그래서 기록할 때마다 다시 세게 되고
        회차마다 번호가 어긋났다.
        """
        self.assertIn("## 턴 번호", self.module)
        self.assertIn("상태창이 붙는 응답을 세어", self.module)
        memory = (ROOT / "src" / "30-modules" / "memory.md").read_text(
            encoding="utf-8")
        self.assertIn("상태창에 표시된 턴 번호", memory)

if __name__ == "__main__":
    unittest.main()
