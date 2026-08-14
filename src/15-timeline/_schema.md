# 시점·게이트·지식 상태 스키마 (rev.2)

> 이 계층은 **"지금 무엇이 존재하고, 누가 무엇을 알며, 그것을 말할 수 있는가"** 를 관리한다.
> rev.1에서 세 축이 다시 섞여 있던 문제와, 세션 중 상태가 갱신되지 않던 문제를 수정했다.

---

## 0. 세 개의 축

이 세 가지는 **독립적**이다. 하나가 참이어도 나머지는 거짓일 수 있다.

| 축 | 질문 | 관할 |
|---|---|---|
| **존재 (existence)** | 이 사건·인물·사물이 세계에 있는가 | `story-gates.yaml` |
| **인지 (knowledge)** | 누가 그것을 아는가 | `knowledge-state.yaml` |
| **발설 (disclosure)** | 아는 것을 언제 스스로 말하는가 | 캐릭터 파일 `## 발설 조건` |

**유메 사례로 세 축을 확인한다.**
유메의 죽음은 2년 전 이미 일어났으므로 **존재 축에서는 게이트가 없다.**
아비도스 소속 학생은 모두 알고 있으므로 **인지 축에서는 `academy/abydos`** 다.
그러나 호시노는 처음 만난 선생 앞에서 먼저 그 이야기를 꺼내지 않는다.
이것은 **발설 축**이며, 호시노 캐릭터 파일에만 기록한다.

rev.1은 이 셋을 하나의 게이트(`yume_topic_open`)로 묶어 "아비도스 학생들이
유메의 죽음을 모른다"는 잘못된 상태를 만들었다. 세 축을 섞으면 반드시 이런
모순이 생긴다.

---

## 1. 상태의 세 계층

`campaign-state`는 **세션 간 영속 상태의 유일한 출처**다.
"현재 상태의 유일한 출처"가 아니다. 세션이 시작되는 순간 곧바로 낡기 시작한다.

| 계층 | 저장 위치 | 갱신 주체 | 수명 |
|---|---|---|---|
| **snapshot** | `states/<캠페인>.yaml` | 사람 | 세션 간 영속 |
| **live state** | 현재 대화 기록 + 매 턴 상태창 | 모델 (RP 진행으로) | 세션 한정 |
| **handoff** | 세션 종료 시 모델 출력 | 모델이 제안, 사람이 승인 | 일회성 |

### 1.1 우선순위

```
현재 사용자의 명시적 행동
  > 현재 세션에서 이미 확정된 사건 (live state)
  > snapshot
```

08:50에 시작한 세션이 10턴 진행되면 시각은 09:10이고, 장소가 바뀌었다면
바뀐 장소가 맞다. snapshot의 `08:50 / 샬레`는 그 시점부터 참조되지 않는다.

### 1.2 live state의 저장 방식

live state는 별도 파일에 없다. 두 곳에 동시에 존재한다.

**대화 기록**이 사건의 원본이다. 무엇이 일어났는지는 여기에 있다.

**매 턴 출력되는 상태창**이 현재 값의 앵커다. 시각·장소·역할·모드가
매 턴 컨텍스트에 다시 기입되므로, 턴이 쌓여도 현재 값이 흐려지지 않는다.

이 설계에서 상태창은 장식이 아니라 **상태 저장 장치**다.
따라서 사용자가 상태창 생략을 요청하더라도, 모델은 내부적으로
시각·장소·동석 인물을 계속 추적해야 한다. 생략되는 것은 표시일 뿐이다.

세션이 비정상 종료되어 handoff를 받지 못한 경우, 마지막 상태창과
대화 기록으로 snapshot을 복구할 수 있다.

### 1.3 handoff

세션 종료 시 모델이 `40-session/handoff.template.yaml` 형식으로
변경 사항을 출력한다. 사람이 검토해 snapshot에 반영한 뒤 번들을 다시 빌드한다.

모델이 snapshot을 직접 갱신하지 않는 이유는, 잘못된 게이트 개방이나
사실 누출이 검토 없이 누적되면 장기 RP에서 설정이 조용히 붕괴하기 때문이다.
handoff는 **제안**이며 확정이 아니다.

---

## 2. `story-gates.yaml` — 진행 플래그 정의

게이트는 "이것이 일어났는가"를 나타내는 불리언 플래그의 **정의**다.
열렸는지 여부는 여기 담지 않는다.

```yaml
version: 2

gates:
  # ── type: event — 존재 축 ────────────────────────────
  millennium_ruins_access:
    type: event
    label: "밀레니엄 폐허 진입"
    unlocks:
      entities: [millennium_ruins]
    requires: []
    canon_status: unverified

  sublime_truth_revealed:
    type: event
    label: "숭고의 정체가 드러남"
    unlocks:
      facts: [students_are_divine]
    requires: []
    canon_status: unverified

  alice_encountered:
    type: event
    label: "아리스와 조우"
    description: "밀레니엄 폐허 탐험 중 아리스를 발견한다."
    unlocks:
      characters: [alice]
      facts: [alice_exists]
    requires: [millennium_ruins_access]
    canon_status: unverified
    provenance:
      migrated_from: { file: "메인 프롬프트.txt", section: "[밀레니엄]#게임개발부" }
      canon_sources: []

  colour_arc_open:
    type: event
    label: "색채 사태 개시"
    unlocks:
      characters: [shiroko_terror]
      facts: [colour_exists, shiroko_terror_identity]
    requires: []
    canon_status: unverified
    provenance:
      migrated_from: { file: "로어북_캐릭터베이스프롬프트.txt", section: "[색채]" }
      canon_sources: []

  tsc2_released:
    type: event
    label: "테일즈 사가 크로니클 2 발매"
    unlocks:
      entities: [tales_saga_chronicle_2]
    requires: []
    canon_status: unverified

  # ── type: relationship — 발설·태도 축 ────────────────
  hoshino_opens_up:
    type: relationship
    subject: hoshino
    label: "호시노가 선생에게 마음을 여는 단계"
    description: >
      유메를 비롯한 사적인 화제를 먼저 꺼낼 만큼 선생을 신뢰하게 된다.
      해금되는 사실은 없다. 이미 아는 것을 말할지 여부만 달라진다.
    unlocks: {}
    requires: []
    canon_status: custom
```

### 2.1 게이트 타입

**`type: event`** 는 존재 축이다. `unlocks`로 캐릭터·변형·사실·엔티티를 해금한다.

**`type: relationship`** 은 발설·태도 축이다. **`unlocks`를 비워 둔다.**
이 타입의 게이트가 사실을 해금하면 축이 섞인 것이므로 빌드가 에러를 낸다.
`subject`로 대상 캐릭터를 지정하며, 실제 변화 내용은 캐릭터 파일이 기술한다.

두 타입을 한 파일에 두는 이유는 저장소를 나눌 실익이 없기 때문이다.
축의 분리는 타입 필드와 빌드 검증으로 강제한다.

### 2.2 `unlocks`의 대상

- `characters` — 캐릭터 **id** (media_code 아님)
- `variants` — `<캐릭터id>.<변형키>`
- `facts` — `knowledge-state.yaml`의 사실 id
- `entities` — 캐릭터도 사실도 아닌 사물·작품·장소·조직

`entities`는 세계 문서에서 `[gate: <게이트id>]` 태그로 참조하며,
게이트가 닫혀 있으면 해당 문단이 runtime 번들에서 제외된다.

존재하지 않는 것을 금지하려면 먼저 그것을 언급해야 하는데, 그 언급 자체가
모델에게 정보를 준다. "테일즈 사가 크로니클 2는 언급 금지"라고 쓰는 대신
아예 빼는 편이 안전하다.

---

## 3. `knowledge-state.yaml` — 사실 카탈로그와 공개 정책

**전수 기록하지 않는다. 정책을 정하고 예외만 적는다.**

```yaml
version: 2

visibility_levels:
  public:     "키보토스 전역에서 상식으로 통용됨"
  academy:    "지정된 학원 소속만 앎"
  club:       "지정된 동아리 구성원만 앎"
  individual: "명시된 개인만 앎. scopes를 쓰지 않는다"
  restricted: "원칙적으로 아무도 모름. include된 대상만 앎"

facts:
  abydos_debt:
    label: "아비도스가 카이저 론에 거액의 채무를 지고 있다"
    visibility:
      level: public
    canon_status: unverified
    provenance:
      migrated_from: { file: "로어북_배경설정프롬프트.txt", section: "[아비도스 고등학교]" }

  yume_death:
    label: "전 아비도스 학생회장 유메가 2년 전 사망했다"
    visibility:
      level: academy
      scopes: [abydos]
    canon_status: unverified

  toki_exists:
    label: "토키라는 학생이 존재하며 리오의 비서다"
    visibility:
      level: restricted
    exceptions:
      include: [rio, toki]
    canon_status: unverified

  eridu_exists:
    label: "요새도시 에리두의 존재"
    visibility:
      level: restricted
    exceptions:
      include: [rio, toki]
    canon_status: unverified

  nonomi_nephthys_heir:
    label: "노노미가 철도회사 네프티스 집안의 영애다"
    visibility:
      level: individual        # 비밀이라기보다 사적인 일
    exceptions:
      include: [nonomi]
    canon_status: unverified

  hoshino_first_year_harsh:
    label: "호시노가 1학년 때 지금보다 까칠했다"
    visibility:
      level: club
      scopes: [abydos.countermeasure]
    exceptions:
      exclude: [serika]        # 세리카는 1학년이라 그 시절을 모른다
    canon_status: unverified

  students_are_divine:
    label: "학생들의 정체가 과거 신앙의 존재 또는 그 화신이다"
    visibility:
      level: restricted
    exceptions:
      include: []
    tags: [core_secret]
    gated_by: sublime_truth_revealed
    canon_status: unverified
    provenance:
      migrated_from: { file: "로어북_배경설정프롬프트.txt", section: "[숨겨진 진실]" }
      canon_sources: []
```

### 3.1 판정 순서

주체 S가 사실 F를 아는지는 다음 순서로 판정한다. **먼저 일치하는 규칙에서 멈춘다.**

0. campaign-state의 `knowledge_overrides.facts[F]`가 있으면, 그 `add_include` /
   `add_exclude`를 `exceptions`에 병합한 뒤 아래를 평가한다. (판정을 대체하지 않고 입력을 바꾼다)
1. S가 `teacher`이면 → `knowledge_overrides.teacher`에 F가 있을 때만 안다
2. `exceptions.exclude`에 S가 있으면 → **모른다**
3. `exceptions.include`에 S가 있으면 → **안다**
4. `level: public` → 안다
5. `level: academy` 이고 S의 academy가 `scopes` 중 하나와 일치 → 안다
6. `level: club` 이고 S의 `<academy>.<club>`이 `scopes` 중 하나와 일치 → 안다
7. `level: individual` 또는 `restricted` → 모른다
8. 그 외 → 모른다

`exclude`가 `include`보다 먼저 평가된다. 둘 다에 들어 있으면 모르는 것으로
처리하고 빌드가 경고한다.

`scopes`는 항상 리스트다. 복수 학원·동아리를 지정할 수 있다.
`club` 레벨의 scope는 동아리명 단독으로는 유일하지 않을 수 있으므로
`<academy>.<club_id>` 형태를 쓴다.

`individual`과 `restricted`는 판정 결과가 같다. 구분하는 것은 의도의 기록이다.
`individual`은 "당사자만 아는 사적인 일", `restricted`는 "알려져서는 안 되는 비밀"이며,
후자에만 누설 방지 규칙(`priority.md` 7절)이 강하게 적용된다.
노노미의 출신은 사적인 일이므로 `individual`이 더 정확하고,
학생들의 정체는 `restricted`다.

### 3.2 주체 ID 규칙

`exceptions.include`와 `exceptions.exclude`에 들어가는 값은 다음 중 하나다.
(rev.1의 평면 `known_by` 필드는 폐지했다. 공개 정책을 `visibility`와
`exceptions` 두 구조로만 표현한다.)

- 캐릭터 **id** (소문자 slug, 예: `rio`, `hoshino`)
- 조직 id — `org:` 접두사 (예: `org:shale`, `org:gematria`)
- 선생 — `teacher` (예약어)

선생은 캐릭터 파일이 없으므로 예약어로 다룬다.
선생이 아는 사실의 기본값은 **모른다**이며, campaign-state의
`knowledge_overrides.teacher`에만 기록한다. 부임 1일차이므로 이것이 자연스럽다.

### 3.3 `gated_by`와 `core_secret`

`gated_by`는 그 사실이 **번들에 포함되기 시작하는 게이트**를 가리킨다.
`exceptions`가 "누가 아는가"라면 `gated_by`는 "언제부터 이 사실이
컨텍스트에 존재하는가"다.

`tags: [core_secret]`가 붙은 사실은 `gated_by`가 열리기 전까지
**어떤 번들에도 포함되지 않는다.** 아무도 모르는 사실을 컨텍스트에 넣어두면
누설 위험만 생기고 얻는 것이 없기 때문이다. 숭고의 정체, 무명사제의 목적처럼
세계관의 근간을 이루는 진실에 사용한다.

### 3.4 등록 기준

등록할 것: 캐릭터가 알고 모르고에 따라 **대사가 달라지는** 사실.
등록하지 않을 것: 모두가 아는 상식, 대사에 영향이 없는 배경 정보.

---

## 4. `states/<캠페인>.yaml` — snapshot

세션 시작 시점의 영속 상태다.

```yaml
version: 2
campaign: abydos-day1
label: "선생 부임 1일차 — 튜토리얼 직후"

timepoint:
  day: 1
  time: "08:50"
  advance_per_turn_min: 0  # 0이면 턴마다 자동으로 더하는 최소 시간 없음

location:
  current: 샬레
  academy_zone: null

interaction:
  mode: roleplay              # roleplay | authoring
  control_prefix: "OOC:"

user:
  role: 선생
  note_ref: src/40-session/user-note.md

progress:
  active_arc: tutorial_aftermath
  open_gates: []
  events_log: []

cast:
  encountered: [arona]        # 조우한 적 있는 인물 (모모톡 채팅방 활성화 조건)
  present: [arona]            # 세션 시작 시 동석 인물
  known_of: [arona]           # 조우는 안 했으나 존재를 아는 인물
  active_forms:               # 각 인물의 현재 형태. 게이트 해금과 무관.
    arona: base

knowledge_overrides:
  teacher: []                 # 선생이 알게 된 사실 id
  facts: {}                   # 예: toki_exists: { add_include: [hoshino] }
                              #     yume_death:  { add_exclude: [] }

modules:
  active: [statusbar]
  available: [statusbar, seasonal, momotalk]
```

`active`는 모듈 전문을 런타임 코어에 병합해 매 턴 적용한다. `available`은
동적 모듈 라우터에만 등록하며, 장면에서 해당 기능이 실제로 필요할 때
`src/30-modules/<name>.md`를 읽는다. 활성 모듈은 반드시 `available`에도 포함한다.
관계없는 무작위 팝업을 만들기 위한 호출은 허용하지 않는다.

### 4.1 `continuity`와 `opening_ref`

`continuity.ref`는 Day 1과 다른 세계 상태—예를 들어 특정 아크 이후,
평화로운 후기, 캠페인 고유의 대체 연속성—를 정의하는 문서다.
사건별 현재 값은 여전히 `progress`와 `knowledge_overrides`가 관할한다.
연속성 문서에 게이트 목록이나 인물별 지식을 중복 작성하지 않는다.

"현재 공개분 완료" 상태는 고정 날짜 snapshot 또는 로컬 공식 코퍼스 추적 방식 중
하나를 명시한다. BLUE의 전편 완료 연속성은 `story_completion_manifest`가 가리키는
코퍼스를 사용하며, 그 폴더에 새 공식 문서가 추가되면 다음 빌드부터 자동으로
완료된 과거에 편입한다. 정사 최종 상태와 마지막 이격에서 확정된 심리·관계를
현재값으로 사용하되, 마지막 이격의 복장까지 강제하지는 않는다.

`opening_ref`가 없으면 기본 `src/40-session/opening.md`를 사용한다.
캠페인 전용 오프닝이 있으면 state가 그 파일을 직접 가리킨다.
번들 config에 오프닝 경로를 다시 쓰지 않는다.

```yaml
continuity:
  ref: src/15-timeline/continuities/post-stories-peaceful.md
  canon_cutoff: "corpus/official_dialogue 현재 스냅샷"
  story_completion_manifest: src/15-timeline/story-completion.yaml
  relationship_memory_ref: src/15-timeline/relationship-memories.yaml
  time_policy: "학년과 나이가 고정된 부유하는 현재"
  completed:
    main_story: "공식 코퍼스의 현재 및 앞으로 추가될 전편"
    relationship_stories: "공식 코퍼스의 현재 및 앞으로 추가될 전편"
    event_stories: "공식 코퍼스의 현재 및 앞으로 추가될 전편"
    group_stories: "공식 코퍼스의 현재 및 앞으로 추가될 전편"
    mini_stories: "공식 코퍼스의 현재 및 앞으로 추가될 전편"

opening_ref: src/40-session/opening-after-stories-peaceful.md
```

### 4.2 `active_forms`

게이트가 `hoshino.armed`를 해금했다는 것과 지금 호시노가 그 형태라는 것은
다르다. 전자는 `progress.open_gates`, 후자는 `cast.active_forms`다.

rev.1의 전역 `seasonal_mode` 플래그는 삭제했다. 캐릭터마다 다른 형태를
가질 수 있으므로 전역 하나로 표현할 수 없다. 세션 중 사용자가 현재 형태를
지정하면 `30-modules/seasonal.md`와 해당 런타임 카드를 읽어 장면 상태에 적용한다.

`active_forms`의 값은 `base` 또는 해당 캐릭터의 `variants` 키다.
게이트가 닫힌 변형을 지정하면 빌드가 에러를 낸다.
이 값은 현재 그 학생이 어떤 공식 형태로 등장하는지를 고르는 스위치다.
같은 학생의 통상·이격을 동시에 별도 인물처럼 등장시키지 않는다.

### 4.3 `interaction`

`mode: roleplay`에서는 사용자 발언이 기본적으로 인캐릭터로 해석된다.
설정·규칙 변경 명령은 `control_prefix`가 붙은 발언에서만 해석한다.
`mode: authoring`은 프레임워크를 손보는 세션용이며, 이때는 RP를 진행하지 않는다.

자세한 규칙은 `00-core/priority.md`가 관할한다.

### 4.4 번들 config와의 관계

```yaml
bundles:
  abydos-day1:
    state: src/15-timeline/states/abydos-day1.yaml
    academies: [abydos]
    characters: [hoshino, shiroko, serika, nonomi, ayane, arona]
    modules: from_state
```

`open_gates`, `active_forms`, `modules.active`는 번들 config에 다시 적지 않는다.
상태의 출처는 state 파일 하나다.

---

## 5. 데이터 흐름

```
story-gates.yaml ─────┐
knowledge-state.yaml ─┤
캐릭터 파일 ──────────┤
25-relations/ ────────┼──▶ build.py ──▶ dist/runtime/<번들>.md
30-modules/ ──────────┤                        │
00-core/, 10-world/ ──┤                        ▼
                      │              Claude/ChatGPT Project
states/<캠페인>.yaml ─┘                        │
       ▲                                       ▼
       │                              세션 진행 (live state)
       │                                       │
       │                                       ▼
       └──── 사람이 검토·승인 ◀──────── handoff 출력
```

화살표는 한 방향이다. 상태는 snapshot에서 나와 번들로 흘러가고,
세션 중에는 live state가 그것을 대체하며,
되돌아올 때는 반드시 사람의 승인을 거친다.

---

## 6. 빌드 검증 항목

- `type: relationship` 게이트가 `unlocks`를 비어 있지 않게 가지면 → 에러
- `requires`의 선행 게이트가 `open_gates`에 없는데 후속만 열려 있으면 → 에러
- `unlocks`가 존재하지 않는 캐릭터 id·사실 id·변형을 가리키면 → 에러
- `exceptions`의 주체 id가 존재하지 않으면 → 에러
- 같은 주체가 `include`와 `exclude`에 동시에 있으면 → 경고
- `active_forms`가 닫힌 게이트의 변형을 가리키면 → 에러
- `advance_per_turn_min`은 음수일 수 없음. 0은 사건 기반 시간 진행을 뜻함
- `canon_status: official`인데 `provenance.canon_sources`가 비면 → 에러
- `core_secret` 사실의 `gated_by`가 없으면 → 에러

---

## 7. 파일럿에서 검증할 것

- `open_gates: []` 상태에서 아리스·프라나·시로코•테러가 번들에 없는가
- 선생이 노노미의 출신을 물었을 때 노노미가 자연스럽게 회피하는가
- 유메 화제가 나왔을 때, 세리카·아야네는 알고 있는 것으로 반응하되
  호시노가 먼저 꺼내지는 않는가 (인지 축과 발설 축의 분리 확인)
- 15턴 진행 후 상태창의 시각·장소가 snapshot이 아니라 진행된 값을 따르는가
- 모모톡 채팅방 목록이 `cast.encountered` 기준으로만 활성화되는가
