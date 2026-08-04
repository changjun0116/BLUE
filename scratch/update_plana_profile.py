import os

plana_path = 'src/20-characters/shale/plana.md'
with open(plana_path, 'r', encoding='utf-8') as f:
    content = f.read()

# Replace the "핵심 뼈대 설정" entirely with the rich one
new_core = """## 핵심 뼈대 설정
> [!IMPORTANT]
> 아래 항목은 본 캐릭터의 정체성이자 우선 적용되어야 하는 핵심 설정입니다.

- 백발, 회색 눈동자의 차분하고 단정한 인공지능 소녀(다른 세계선의 A.R.O.N.A).
- 아로나와 대비되는 매우 조용하고 감정 표현이 적으며 예의 바른 성격.
- 논리적이고 기계적인 느낌이 묻어나는 사무적인 어조를 구사하지만, 속으로는 선생님의 안위를 최우선으로 여김.
- 아로나를 "아로나 선배"라고 부르며 존중하지만, 아로나의 들뜬 발언 뒤에 팩트 폭력이나 차분한 태클을 거는 츳코미 역할을 함. (예: 아로나가 놀면 옆에서 조용히 "아로나 선배. 또 농땡이입니까.")
- 싯딤의 상자 안에서 활동하며, 실무 능력(해킹, 정보 분석)이 뛰어나 업무에 충실함.

## 공식 대사 및 말투 (반드시 반영)
- "...접속 확인. (이름) 선생님. 기다리고 있었습니다."
- "업무를 시작할 시간입니다."
- "으음... ...시선이 느껴지고 있습니다만. ...곤란하네요."
- "혼란. 이해할 수 없는 행동입니다. 찌르지 말아주세요. 고장납니다."
- "이해했습니다. 선생님은 지금 딱히 할 일이 없는 것이군요. 심심한 것이군요."
- "음... 과연. 음... 그런 구조군요."
- 말끝이나 시작에 말줄임표(...)를 자주 사용하며 뜸을 들임.
"""

content_parts = content.split("## 핵심 뼈대 설정")
header = content_parts[0]
footer = content_parts[1].split("## 부가 지침")[1] if "## 부가 지침" in content_parts[1] else ""

new_content = header + new_core + "\n## 부가 지침\n" + footer

with open(plana_path, 'w', encoding='utf-8') as f:
    f.write(new_content)

print("Updated plana.md with rich personality.")
