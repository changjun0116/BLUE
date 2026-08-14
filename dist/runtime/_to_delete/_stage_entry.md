# BLUE runtime entrypoint

campaign: `all-cast-after-stories-free` / 자유 설정 - 스토리를 완료한 시점의 모든 학생

1. 먼저 `dist/runtime/all-cast-after-stories-free-core.md`를 전부 읽고 시스템·세계·상태 규칙으로 적용한다.
2. 한국어 이름·본명·별칭은 `dist/runtime/all-cast-after-stories-free-character-index.yaml`의 `lookup`에서 찾는다. 집단이 장면의 주체면 `group_lookup`의 구성원·객원 후보도 함께 확인한다.
3. 캐릭터가 실제로 말하거나 행동하기 전에 색인이 가리키는 `dist/runtime/all-cast-after-stories-free-characters/<id>.md`를 읽는다. 이름만 짧게 언급될 때는 생략할 수 있다.
4. 색인의 후보가 여러 개면 이름과 별칭을 비교하고, 그래도 구분되지 않을 때만 사용자에게 묻는다.
5. 다른 runtime entrypoint나 그 산출물을 현재 캠페인과 섞지 않는다.
6. `src/20-characters/`에만 있고 이 캐릭터 디렉터리에 없는 카드는 현재 phase에서 비활성이다.

캐릭터 디렉터리: `dist/runtime/all-cast-after-stories-free-characters/`
현재 빌드에 포함된 캐릭터 카드: 178개
