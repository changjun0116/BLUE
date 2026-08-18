# BLUE — Blue Archive Roleplay Framework

Claude Project와 ChatGPT Project에서 같은 실행 번들로 구동하는
블루 아카이브 자유 RP 프레임워크.
소스를 구조화해 관리하고, 빌드가 실행용 번들을 조립한다.

현재 상태: **179개 네이티브 캐릭터·서사 단계 카드 / Day 1 / 아비도스 후기 / 전 캐릭터 후기 완전판 구축**

---

## 사용법

처음 한 번만 빌드 도구의 YAML 의존성을 설치한다.

```bash
python3 -m pip install -r requirements.txt
```

```bash
python3 build/validate.py --state src/15-timeline/states/abydos-day1.yaml
python3 build/validate.py --state src/15-timeline/states/abydos-after-stories-peaceful.yaml
python3 build/validate.py --state src/15-timeline/states/all-cast-after-stories-peaceful.yaml
python3 build/build.py
```

RP용 AI에 BLUE 폴더 전체 읽기 권한을 주고, 원하는 시작점의 entrypoint
**하나만** 활성 runtime으로 지정한다.

- `dist/runtime/abydos-day1.md` — 선생 부임 1일차
- `dist/runtime/abydos-after-stories-peaceful.md` — 아비도스 중심의 평화로운 후기
- `dist/runtime/all-cast-after-stories-peaceful.md` — 현재 프로젝트의 네이티브 캐릭터 전원을
  참조할 수 있는 메인·인연 스토리 완료 후기 완전판 entrypoint

분리 번들의 entrypoint는 같은 이름의 `-core.md`와 `-characters/` 디렉터리를
가리킨다. AI는 core를 먼저 전부 읽고, 장면에 필요한 캐릭터 카드를 직접 찾는다.
`src/20-characters/`의 원본은 세부 배경 참조용이며, 현재 `-characters/`에 빠진
카드나 서사 단계는 해당 runtime에서 비활성으로 취급한다.
실행 지침에는 루트의 `PROJECT_INSTRUCTIONS.md` 내용을 사용한다. 같은 대화에서
두 runtime entrypoint를 동시에 활성화하지 않는다. 시작 시점과 게이트가 충돌해
모델이 두 상태를 섞을 수 있다.

`dist/project/`는 개발·검토용이며 runtime으로 활성화하지 않는다.
AI가 폴더를 읽을 수 있어도 `FULL.md`를 상시 프롬프트처럼 읽히면 컨텍스트가
비대해져 분리 번들의 의미가 사라진다.

```bash
python3 build/validate.py --strict   # 마이그레이션 완료 후 사용
python3 build/build.py --project     # 개발용 전체 번들도 생성
```

---

## 구조

```
src/00-core/        매 턴 적용되는 규칙. 설정을 담지 않는다.
src/10-world/       세계 상수·법칙·호칭·학원
src/15-timeline/    게이트 정의, 지식 정책, 캠페인 상태
src/20-characters/  캐릭터. 1인 1파일. 코드·말투 계약의 SSOT
src/25-relations/   관계와 호칭 예외. 일반 규칙으로 도출되는 것은 적지 않는다
src/30-modules/     상태창·기억 및 필요할 때 읽는 통신·매체·업무 규칙
src/40-session/     오프닝, User Note, handoff 형식
src/90-meta/        출처·예약 코드·조직명·마이그레이션 추적
build/              validate.py, build.py, config.yaml
dist/runtime/       Project에 올리는 실행 번들
dist/project/       개발·검토용 (로컬 전용)
```

기존 6개 txt는 루트에 그대로 보존한다. 마이그레이션이 끝날 때까지 삭제하지 않는다.

---

## 기존 102명 말투·호칭 조사 자료

`src/90-meta/research/`에는 최초 102명 기본 캐릭터 카드의 말투·호칭 근거로 사용한
조사 팩이 있다.

- `BLUE_RP_speech_profiles_full_102_v1.yaml`: 캐릭터별 말투 계약과
  평상시·압박 상황의 창작 검수 예시
- `BLUE_RP_student_address_book_full_102_v1.yaml`: 공통 학년 규칙과
  한국어 스토리에서 반복 확인된 학생 간 호칭
- 학원별 `BLUE_RP_speech_guide_*_v1.md`: 사람이 검토하기 쉬운 문서

조사 자료 전체를 runtime에 넣지는 않는다. 필요한 항목만 캐릭터 카드와
`25-relations/address-book-generated.yaml`에 반영한다. 호칭표의 `contextual` 항목은
장면에 따라 형태가 달라지는 관찰값이므로 단일 강제 규칙으로 쓰지 않는다.

조사 자료나 생성 규칙을 수정한 뒤 기본 카드를 다시 만들 때는 다음을 실행한다.

```bash
python3 build/import_roster.py --refresh
python3 build/import_relationship_memories.py
```

기존에 사람이 직접 다듬은 아비도스 6명과 아로나 카드는 덮어쓰지 않는다.
그 밖의 자동 생성 카드를 직접 수정하면 `--refresh` 때 사라질 수 있으므로,
반복 적용할 수정은 조사 자료나 `build/import_roster.py`에 반영한다.

---

## 설계의 핵심 세 가지

### 1. 세 축의 분리

**존재**(게이트) / **인지**(지식 정책) / **발설**(캐릭터의 의사)은 독립이다.
아비도스 학생들이 유메의 죽음을 아는 것과, 호시노가 처음 만난 선생 앞에서
그 이야기를 꺼내는 것은 다른 문제다. 이 셋을 섞으면
"아비도스 학생들이 유메의 죽음을 모른다" 같은 모순이 생긴다.

### 2. 상태의 세 계층

| 계층 | 위치 | 갱신 | 수명 |
|---|---|---|---|
| snapshot | `states/<캠페인>.yaml` | 사람 | 세션 간 영속 |
| live state | 대화 기록 + 매 턴 상태창 | 모델 (RP 진행) | 세션 한정 |
| handoff | 세션 종료 시 모델 출력 | 모델 제안 → 사람 승인 | 일회성 |

우선순위는 `사용자 행동 > live state > snapshot`이다.
snapshot은 세션이 시작되는 순간부터 낡는다.

상태창은 장식이 아니라 live state의 저장 장치다.
매 턴 시각·장소가 컨텍스트에 재기입되므로 턴이 쌓여도 현재 값이 흐려지지 않고,
세션이 비정상 종료돼도 마지막 상태창으로 복구할 수 있다.

### 3. 출처 등급

`migrated_from`(어디서 옮겨왔는가)과 `canon_sources`(무엇이 공식임을 입증하는가)는
전혀 다른 정보다. 기존 프롬프트에서 옮겨왔다는 사실은 그것이 공식 설정임을
입증하지 않는다. 이 둘을 합치면 검증되지 않은 팬 해석이 `official`로 세탁된다.

마이그레이션 기본값은 `unverified`이며, 원작 출처를 확인한 항목만
사람이 승격한다. `official`인데 `canon_sources`가 비면 빌드가 실패한다.

`meta` 등급(작품 외적·게임 시스템적 해석)은 runtime에서 완전히 배제된다.
기존 배경설정 파일의 어른의 카드 항목에는 기능 설명, 대가에 대한 해석,
"유저가 게임에 투자하는 시간과 돈을 상징한다"는 메타 해석이 한 층위에 섞여 있다.
구분하지 않으면 캐릭터가 청휘석 과금을 언급하는 사고가 발생한다.

---

## 모듈 on/off

`states/<캠페인>.yaml`의 `modules.active`는 전문을 코어에 넣어 매 턴 적용할
모듈을 정한다. `modules.available`은 전문을 넣지 않고 짧은 호출 조건과 경로만
코어에 싣는다. AI는 해당 기능이 실제 장면의 중심이 될 때 원본 모듈을 읽는다.
따라서 상시 규칙은 작게 유지하면서 모모톡·SNS·게시판 같은 기능을 필요할 때만
사용할 수 있다.

주요 모듈:

- `statusbar` — 매 턴 응답 끝에 시각·장소·날씨·동석을 찍는 live state 저장 장치.
- `memory` — 중요한 장면·약속·관계 변화를 외부 장기 기억 파일에만 보존한다.
- `seasonal` — 사용자가 지정한 현재 복장·형태를 캐릭터 카드의 변형 범위에서 적용한다.
- `momotalk` — 동석하지 않은 인물과의 모모톡 대화 형식.
- `sns`, `community` — 공개 SNS와 익명 게시판 열람 형식.
- `schale_work`, `kronos_news` — 샬레 업무 문서와 실제로 시청하는 크로노스 보도.

현재 런타임은 `statusbar`, `memory`만 상시 활성화한다. 나머지는 자동 팝업이나
무작위 퀘스트로 발동하지 않고, 장면 또는 `OOC: [모듈: 이름]` 요청에 따라 읽는다.

---

## 평화로운 후기 캠페인

`abydos-after-stories-peaceful`은 2026-07-30까지 공개된 스토리를 기준으로
삼는 프로젝트 고유의 스냅샷이다. 라이브 서비스가 영구 완결되었다고 가정하지
않으며, 새 공식 스토리가 나오면 기준일과 상태를 검토해 새로 빌드한다.

이 캠페인에서 인연 스토리 완료는 깊은 신뢰와 친숙함을 뜻한다.
전 학생과 자동으로 연애 중인 상태가 아니며, 비밀도 전 학생에게 자동 공유되지 않는다.
학년과 나이는 부유하는 현재로 유지해 졸업과 진급을 임의로 만들지 않는다.

아비도스 후기 번들은 아비도스 인물과 아로나·프라나만 싣는 가벼운 실행판이다.
`all-cast-after-stories-peaceful`은 전체 카드와 확인된 인연 스토리 제목 색인을
core와 개별 캐릭터 파일로 나눈 완전판이다. 이름을 말해 어느 인물이든 바로 장면에
연결할 수 있지만, 필요한 카드만 읽어 상시 컨텍스트가 불필요하게 커지지 않게 한다.

캐릭터 수록 범위는 `src/90-meta/roster-scope.yaml`이 정한다. 하츠네 미쿠,
미사카 미코토, 쇼쿠호 미사키, 사텐 루이코를 포함한 외부 IP 콜라보 캐릭터는
영구 제외하며, 사용자가 이 정책을 명시적으로 바꾸기 전에는 이후 콜라보도 추가하지 않는다.

---

## 작업 규칙

- **`dist/`를 직접 편집하지 않는다.** 빌드가 덮어쓴다.
- **`## 관계` 섹션을 캐릭터 파일에 쓰지 않는다.** `25-relations/`가 SSOT이고
  빌드가 생성한다. 관계는 양방향이라 두 파일에 적으면 반드시 어긋난다.
- **`registry.yaml`을 손으로 고치지 않는다.** 캐릭터 frontmatter가 SSOT다.
- **기호 범례(`☆♡♤♧`, `○◇□■△◐`)를 쓰지 않는다.** 모델이 범례를 참조하는
  간접 단계가 장기 RP에서 말투 붕괴의 원인이 된다.
- **캐릭터를 추가하면 `migration-map.yaml`의 `pending_ids`에서 제거한다.**
- 설정을 옮길 때마다 `migration-map.yaml`의 해당 블록 status를 갱신한다.
- 자동 생성 카드에는 조사 근거가 약한 항목을 임의로 확정하지 않는다.
  `canon_status: unverified` 상태에서 보수적으로 연기하고, 공식 출처를 확인한 뒤 승격한다.

---

## RP 전사를 개발 세션으로 넘기기

RP는 사용자 PC의 Claude Code에서 돌고, 프레임워크 수정은 클라우드 세션에서 한다.
클라우드 세션은 RP 세션의 전사를 읽을 수 없으므로, 실제 출력을 근거로 카드나 규칙을
고치려면 전사를 저장소에 올려 공유한다.

RP를 돌린 PC에서 실행한다.

```bash
python3 build/export_rp_transcripts.py            # 어떤 세션이 있는지 본다
python3 build/export_rp_transcripts.py --apply    # state/rp-logs/ 에 기록한다
git checkout -B rp-logs && git add state/rp-logs && git commit -m "chore: RP 전사 공유"
git push -u origin rp-logs
```

기록에서 대화만 뽑는다. 시스템 프롬프트, 도구 호출, 내부 사고, 서브에이전트 기록은
제외되고 사용자 입력과 RP 응답만 남는다. `INDEX.md`에 세션별 턴 수와 응답 길이가
정리되므로, 분량 문제를 볼 때는 이 표부터 본다.

전사는 `main`에 합치지 않고 `rp-logs` 브랜치에 둔다. 프레임워크 이력과 플레이 기록은
서로 다른 물건이다.

---

## 파일럿 이후

`90-meta/test-cases.md`의 정적 검증과 RP 검증을 모두 통과하면
해당 학원용 runtime 번들을 추가한다. 카드가 존재하는 것과,
모든 인물이 장기 RP 품질 검증을 통과했다는 것은 같은 뜻이 아니다.
통과하지 못한 항목은 카드 또는 스키마 수정 대상이다.

`migration-map.yaml`의 미이전 블록이 남은 작업량이다.
