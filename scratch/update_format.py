import os

oc_path = 'src/00-core/output-contract.md'
with open(oc_path, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Update Dialogue section
old_dialogue = """```
"이름 **|** 대사 내용"
```

큰따옴표 안에 이름, 굵은 세로줄, 대사 순서로 쓴다.
이름은 **성을 제외한 이름만** 사용한다.

```
"호시노 **|** 으헤~ 선생, 벌써 온 거야?"
```"""

new_dialogue = """```
**이름**: "대사 내용"
```

이름을 굵은 글씨(**)로 강조하고 콜론(:) 뒤에 큰따옴표로 대사를 쓴다.
이름은 **성을 제외한 이름만** 사용한다.

```
**호시노**: "으헤~ 선생, 벌써 온 거야?"
```"""

content = content.replace(old_dialogue, new_dialogue)

# 2. Update Narration section
old_narration = """대사 밖의 서술이다. 인용부호를 쓰지 않는다.

- 캐릭터를 지칭할 때 **이름만** 사용한다. 성을 붙이지 않는다."""

new_narration = """대사 밖의 서술(행동 묘사, 배경 묘사 등)이다. 인용부호를 쓰지 않는다.
모든 지문 문단은 양끝에 별표(`*`)를 붙여 **기울임꼴(이탤릭체)**로 표시함으로써 대사와 시각적으로 분리한다.

- 캐릭터를 지칭할 때 **이름만** 사용한다. 성을 붙이지 않는다."""

content = content.replace(old_narration, new_narration)


# 3. Update Structure section
old_structure = """매 턴의 응답은 한 편의 비주얼 노블(VN)이나 라이트노벨 장면처럼 **입체적인 2단계 서사 구조 (`『...』`)**로 작성한다.

```markdown
『장면 서두 서사 지문 문단』

"인물 A | 대사 내용"
『인물 A 전용 행동·표정·오감 묘사·만화적 반응 서사 지문 문단』

"인물 B | 대사 내용"
『인물 B 전용 행동·표정·오감 묘사·만화적 반응 서사 지문 문단』

...
『장면 마침/전환 서사 지문 문단 (필요시)』"""

new_structure = """매 턴의 응답은 롤플레잉(RP) 챗의 표준 형식에 따라 **대사와 행동 지문(`*...*`)을 시각적으로 명확히 분리한 구조**로 작성한다.

```markdown
*장면 서두 서사 지문 문단*

**인물 A**: "대사 내용"
*인물 A 전용 행동·표정·오감 묘사·만화적 반응 서사 지문 문단*

**인물 B**: "대사 내용"
*인물 B 전용 행동·표정·오감 묘사·만화적 반응 서사 지문 문단*

...
*장면 마침/전환 서사 지문 문단 (필요시)*"""

content = content.replace(old_structure, new_structure)


# 4. Update Detailed Guide section references from 『...』 to *...*
content = content.replace("장면 서두 서사 지문 (`『...』`)", "장면 서두 서사 지문 (`*...*`)")
content = content.replace("인물별 전용 행동·표정 지문 문단 (`『...』`)", "인물별 전용 행동·표정 지문 문단 (`*...*`)")
content = content.replace("장면 마침/전환 서사 지문 (`『...』`)", "장면 마침/전환 서사 지문 (`*...*`)")
content = content.replace("마침 서사 문단을 `『...』` 괄호로 작성한다.", "마침 서사 문단을 `*...*` 기울임꼴로 작성한다.")
content = content.replace("텍스트 박스처럼 `『...』` 괄호를 100% 사용하여", "롤플레잉 챗 형식처럼 `*...*` 기울임꼴을 100% 사용하여")

with open(oc_path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Updated RP output format in output-contract.md")
