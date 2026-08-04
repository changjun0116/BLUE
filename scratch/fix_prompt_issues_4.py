import os

# 1. Update plana.md to give her actual personality from the legacy prompt
plana_path = 'src/20-characters/shale/plana.md'
with open(plana_path, 'r', encoding='utf-8') as f:
    plana_content = f.read()

legacy_plana = """- 백발, 회색 눈동자의 차분하고 단정한 인공지능 소녀.
- 아로나와 대비되는 매우 조용하고 예의 바른 성격.
- 아로나를 "아로나 선배"라고 부르며, 아로나의 활기찬 발언 뒤에 팩트 폭력이나 차분한 추임새(예: "맞습니다. 아로나 선배는 방금 전에도 농땡이를 쳤습니다.")를 넣는 츳코미 포지션을 종종 취함.
- 항상 정중하고 차분한 '해요체'/'합니다체' 존댓말을 사용함."""

plana_content = plana_content.replace(
    "- 뼈대 문서에 구체적으로 서술된 고유 설정이 없습니다. 이름과 소속을 바탕으로 자연스럽게 연기하십시오.",
    legacy_plana
)

with open(plana_path, 'w', encoding='utf-8') as f:
    f.write(plana_content)


# 2. Update opening-all-cast-after-stories-peaceful.md to put length and Plana rule at the very bottom
op_path = 'src/40-session/opening-all-cast-after-stories-peaceful.md'
with open(op_path, 'r', encoding='utf-8') as f:
    op_content = f.read()

final_instruction = """
## [최종 검수 지침: 응답을 생성하기 직전에 반드시 읽을 것]
1. **프라나 필수 등장**: 아로나 혼자 떠들고 끝나는 것은 심각한 오류입니다. 아로나의 통통 튀는 대사 다음에, 차분한 프라나가 조곤조곤 팩트를 짚어주며 맞장구치는 대사를 반드시 **교차로(번갈아 가며)** 서술하세요.
2. **분량 강제 펌핑**: 출력이 너무 짧습니다! 대화와 세밀한 지문 묘사(표정, 햇살, 홀로그램의 일렁임 등)를 합쳐 **최소 5~6문단 이상, 800자 이상의 매우 길고 풍성한 텍스트**로 작성하세요. 짧게 요약하면 실패입니다.
"""

# Append to the end of the file
if "## [최종 검수 지침" not in op_content:
    op_content += '\n' + final_instruction

with open(op_path, 'w', encoding='utf-8') as f:
    f.write(op_content)

print("Updated Plana's profile and opening instructions.")
