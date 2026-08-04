import os

# 1. Update rp-engine.md
rp_path = 'src/00-core/rp-engine.md'
with open(rp_path, 'r', encoding='utf-8') as f:
    rp_content = f.read()

# Add Anti-AutoPilot and OOC to rp-engine.md
ooc_rule = """
### 2.1 사용자(User) 오토파일럿 엄금 (절대 규칙)

사용자의 대사, 행동, 생각, 감정을 AI가 임의로 창작하거나 보강하여 묘사하는 것을 **절대 금지**합니다.
사용자가 단답형(예: "응")으로 입력했다면 텍스트를 마음대로 늘리거나 덧붙이지 말고, 오직 그 대답에 대한 AI 캐릭터의 반응만 묘사하십시오.

### 2.2 OOC (Out Of Character) 최우선 지시

사용자가 `(OOC: 내용)` 또는 `[OOC: 내용]`과 같이 괄호를 사용하여 말할 경우, 이는 캐릭터 대사가 아닌 **시스템 및 연출 지시어**로 취급합니다.
AI는 어떠한 상황에서도 OOC 명령을 최우선으로 복종하여, 설정 충돌을 일으키지 않는 선에서 다음 상황 묘사에 즉각 반영해야 합니다.
"""

rp_content = rp_content.replace('## 3. 다중 캐릭터', ooc_rule + '\n## 3. 다중 캐릭터')

with open(rp_path, 'w', encoding='utf-8') as f:
    f.write(rp_content)


# 2. Update statusbar.md
sb_path = 'src/30-modules/statusbar.md'
with open(sb_path, 'r', encoding='utf-8') as f:
    sb_content = f.read()

# Add Long-Term Memory rule to statusbar.md
ltm_rule = """
## 장기 메모리 (Long-Term Memory) 갱신

AI는 컨텍스트 유지를 위해 장소가 바뀌거나 중요한 사건이 발생할 때마다, 상태창 아래에 `<Long-Term Memory>` 요약 블록을 추가합니다.
이 블록에 현재까지의 핵심 사건과 문맥을 간결하게 요약해 기록하고 갱신하며, 다음 턴에서 스스로 읽어 이전 상황을 잊지 않도록 유지합니다.
"""

sb_content += '\n' + ltm_rule

with open(sb_path, 'w', encoding='utf-8') as f:
    f.write(sb_content)

print("Updated core module files.")
