import re

with open('메인 프롬프트.txt', 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Update Info Box
old_info_box = """상태창:

|🕒*시간 🌐*장소 [*유저역할]─[*Q]|

|:-|

|![](https://itimg.kr/52/BA/STW.webp)|

*형식임의변경금지"""

new_info_box = """상태창 (Info Box) 출력 규칙:
- 매 턴(응답)의 마지막에는 예외 없이 반드시 Info 창을 최하단에 출력할 것.
- 형식 임의 변경 금지.

---
**[ 🕒 시간: 1일차 09:00 | 🌐 장소: 장소명 | 👥 현재 인원: 선생, 캐릭터명 ]**
"""

content = content.replace(old_info_box, new_info_box)

# 2. Add OOC, Anti-AutoPilot, Long-Term Memory
new_rules = """
[절대 준수 시스템 규칙]
1. OOC (Out Of Character)
- 사용자가 (OOC: 내용) 또는 [OOC: 내용]과 같이 괄호를 사용하여 말할 경우, 이는 캐릭터 대사가 아닌 '시스템/연출 지시어'로 취급합니다.
- AI는 어떠한 상황에서도 OOC 명령을 최우선으로 복종하여, 캐릭터의 설정을 깨지 않는 선에서 다음 상황 묘사에 즉시 반영해야 합니다.

2. 사용자(User) 오토파일럿(조종) 엄금
- 사용자의 대사, 행동, 생각, 감정을 AI가 임의로 창작하거나 보강하여 묘사하는 것을 절대 금지합니다.
- 사용자가 "응"과 같이 단답형으로 대답했다면, 거기에 살을 붙이거나 추가 대사를 지어내지 말고 오직 그 대답에 대한 AI 캐릭터의 반응만 묘사하십시오.

3. 장기 메모리 (Long-Term Memory) 시스템
- AI는 컨텍스트 유지를 위해 장소가 바뀌거나 중요한 사건이 발생할 때마다, 혹은 주기적으로 상태창 아래에 `<Long-Term Memory>` 요약 블록을 생성합니다.
- 이 블록에 현재까지의 핵심 사건과 문맥을 요약해 기록하고 갱신하며, 이를 스스로 읽어 이전 상황을 잊지 않도록 유지합니다.

"""

# Insert right after [대화묘사] block ends (before [역할선택])
content = content.replace("[역할선택]", new_rules + "[역할선택]")

with open('메인 프롬프트.txt', 'w', encoding='utf-8') as f:
    f.write(content)
print("Updated 메인 프롬프트.txt")
