# BLUE runtime entrypoint

campaign: `all-cast-after-stories-free` / 자유 설정 - 스토리를 완료한 시점의 모든 학생

1. 먼저 `dist/runtime/all-cast-after-stories-free-core.md`를 전부 읽고 시스템·세계·상태 규칙으로 적용한다.
2. 캐릭터가 등장하거나 언급될 때 `dist/runtime/all-cast-after-stories-free-characters/<id>.md`를 읽는다.
3. 다른 runtime entrypoint나 그 산출물을 현재 캠페인과 섞지 않는다.
4. 캐릭터 파일을 찾을 때 추측하지 말고 아래 디렉터리의 실제 파일명을 확인한다.
5. `src/20-characters/`에만 있고 이 캐릭터 디렉터리에 없는 카드는 현재 phase에서 비활성이다.

캐릭터 디렉터리: `dist/runtime/all-cast-after-stories-free-characters/`
현재 빌드에 포함된 캐릭터 카드: 178개
