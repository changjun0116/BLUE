# Blue Archive RP 말투 조사 패키지 — 102명

## 산출물

- `BLUE_RP_speech_profiles_full_102_v1.yaml`: Claude/빌드용 통합 구조화 데이터
- `BLUE_RP_student_address_book_full_102_v1.yaml`: 102명 공통 호칭 규칙과 스토리 근거 예외
- `BLUE_RP_student_address_book_full_102_v1.md`: 사람이 검토하는 학생 간 호칭 가이드
- `BLUE_RP_speech_guide_shale_v1.md`: 샬레 3명
- `BLUE_RP_speech_guide_chroma_v1.md`: 색채 2명
- `BLUE_RP_speech_guide_abydos_v1.md`: 아비도스 6명
- `BLUE_RP_speech_guide_millennium_v1.md`: 밀레니엄 24명
- `BLUE_RP_speech_guide_trinity_v1.md`: 트리니티 25명
- `BLUE_RP_speech_guide_gehenna_v1.md`: 게헨나 24명
- `BLUE_RP_speech_guide_hyakkiyako_v1.md`: 백귀야행 18명

## 조사 범위와 근거

- 기존 `메인 프롬프트.txt`의 코드 기준 총 102명.
- 공개 게임 보이스 엔드포인트 확보: 99명.
- 한국어 보이스 1문장 이상: 98명.
- 직접 보이스 근거가 없는 유메·쿠즈노하·아야메, 한국어 문장이 비어 있는 에리카는 `low`로 분리했다.
- A.R.O.N.A는 프라나와 동일 기반 보이스를 참고하되 아군화 전 인격·게이트 규칙을 별도로 적용했다.
- 신뢰도 분포: high 95명 / medium 3명 / low 4명.
- 기존 기호표의 호칭과 실제 한국어 보이스가 충돌한 항목은 보이스를 우선했다. 이치카·히나·카스미의 기본 호칭은 `선생님`으로 교정했다.
- 학생 간 호칭은 한국어 스토리 1,847개에서 이름 뒤의 명시적 호칭을 집계했다. 직접 이름 호명과 단순 언급은 자동 확정에서 제외했다.
- 키라라는 친근한 장면의 `쌤`을 핵심 호칭으로 유지하되, 진지하거나 정식으로 감사할 때 `선생님`이 섞일 수 있다.
- 이즈나는 처음 부를 때 `선생님`을 거쳐도 관계가 자리 잡은 뒤의 핵심 호칭은 `주군`이다.

## 출처 계층

1. BA L10N Viewer의 한국어 게임 보이스 문장과 캐릭터 색인: <https://ba-l10n.cnfast.top/>
2. 블루 아카이브 한국 공식 YouTube 채널의 학생 소개·보이스 영상: <https://www.youtube.com/@bluearchive_kr>
3. 공개 스토리 아카이브의 장면 구조와 캐릭터 등장 맥락: <https://github.com/ba-archive/blue-archive>
4. Blue Archive Wiki/Fandom의 대화·관계 정리: <https://bluearchive.fandom.com/wiki/Blue_Archive_Wiki>

- BA L10N Viewer는 팬 운영 서비스이므로 공식 출판물로 취급하지 않고, 게임 내 한국어 문자열을 확인하는 색인으로 사용했다.
- 공개 스토리 아카이브의 `story/ai` 계열 번역은 공식 한국어 대사가 아니므로 말투 근거로 직접 사용하지 않았다.
- 원문 대사의 대량 재배포를 피하기 위해 통계와 짧은 표지만 추출했고, 각 캐릭터의 검수 예시는 새로 작성했다.

## Claude에 넣는 법

1. 실제 runtime bundle에는 현재 등장 가능한 캐릭터만 선택해서 넣는다.
2. 각 캐릭터의 `address`, `voice_core`, `cadence`, `modes`, `avoid`를 캐릭터 카드의 말투 절에 병합한다.
3. `evidence` 통계와 `synthetic_examples`는 개발·검수용이며 매 턴 프롬프트에는 생략해도 된다.
4. `low` 신뢰도 항목은 확정 규칙이 아니라 보수적 임시값으로 취급한다.

## 품질 해석

- 표본 수가 많아도 이벤트·전투·시즈널 보이스가 섞여 있으므로 하나의 어미 비율을 절대 규칙으로 쓰지 않는다.
- 같은 캐릭터의 기본·시즈널 복장은 말투 핵심을 공유하지만 상황별 텐션은 다를 수 있다.
- 원작의 특정 대사를 그대로 모사하는 것보다 호칭, 문장 길이, 감탄 밀도, 당황 시 변화, 피해야 할 오연기를 함께 주는 편이 장기 RP에 안정적이다.
