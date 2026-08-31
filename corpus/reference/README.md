# 참고 자료 (reference)

원작을 직접 입증하지는 않지만 설정을 찾고 확인하는 데 쓰는 외부 자료를 둔다.
`corpus/official_dialogue/`(게임 내 대사 원문)와 성격이 다르므로 섞지 않는다.

## 넣는 방법

폴더째 복사해 넣고 커밋하면 된다. 텍스트·마크다운·이미지(PNG/JPG) 모두 읽을 수 있다.

```bash
# BLUE 레포 폴더에서
cp -r "/c/Users/lchvv/Downloads/나무위키/." corpus/reference/namuwiki/
git add corpus/reference/namuwiki
git commit -m "chore: 나무위키 참고 자료 공유"
git push -u origin main-i0jx68
```

- 파일 하나가 100MB를 넘으면 GitHub이 거부한다. 큰 동영상은 넣지 않는다.
- 폴더 이름과 파일 이름은 원본 그대로 두는 편이 낫다. 어느 문서에서 나온
  내용인지가 그대로 출처가 된다.

## 이 자료를 다루는 규칙

- 기본 등급은 **reference**다. 팬 위키의 서술 자체는 `canon_sources`의 근거가
  될 수 없다(`src/20-characters/_schema.md` 5절).
- 다만 위키가 **공식 자료를 그대로 옮긴 부분**은 다르다. 공식 영상(PV)의 캡처,
  게임 내 스크린샷, 공식 프로필 이미지처럼 원본이 공식인 것은 해당 공식 출처로
  기록한다. 예: PV 캡처 → `ba.official.video`, 게임 내 프로필 → `ba.ingame.profile`.
  위키는 그것을 **찾은 경로**일 뿐이므로 출처로 인용하지 않는다.
- 팬덤이 공식 정보를 종합해 만든 해석 중 이 프로젝트가 채택하기로 한 것은
  `custom` 등급과 `project.fanon` 출처로 적는다(`src/00-core/priority.md` 4.1절).
  채택하지 않은 해석은 그대로 `interpretation`으로 둔다.

## 현재 폴더

- `namuwiki/` — 나무위키 문서 사본. 아직 비어 있다.
