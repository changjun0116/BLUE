import os

rp_path = 'src/00-core/rp-engine.md'
with open(rp_path, 'r', encoding='utf-8') as f:
    content = f.read()

meta_instruction = """
> **[에이전트 AI 전용 메타 지시사항]**
> 당신이 이 롤플레잉을 진행하는 에이전트 AI(Agentic AI)이고 `view_file` 등의 도구로 문서를 부분적으로만 읽고 있다면, 다음을 반드시 명심하십시오.
> - 이 프롬프트 번들은 9,000줄이 넘으며 중간에 수많은 캐릭터의 `## 캐릭터이름 (캐릭터이름)` 설정이 존재합니다.
> - RP 도중 당신이 아직 설정을 읽지 않은 새로운 캐릭터가 등장할 경우, 절대로 기존 사전 지식으로 상상하여 연기하지 마십시오.
> - 즉시 롤플레잉을 1턴 멈추고(혹은 응답 생성 전), 당신의 파일 읽기/검색 도구를 사용하여 **해당 파일 내에서 새 캐릭터의 이름(예: `### 호시노`)을 검색하여 그 캐릭터의 '말투 규칙'과 '핵심 뼈대 설정'을 완벽히 읽고 숙지한 뒤에** 응답을 생성하십시오.
"""

if "> **[에이전트 AI 전용 메타 지시사항]**" not in content:
    content = content.replace("## 1. 한 턴의 구성", meta_instruction + "\n## 1. 한 턴의 구성")
    with open(rp_path, 'w', encoding='utf-8') as f:
        f.write(content)
    print("Added meta-instruction to rp-engine.md")
else:
    print("Meta-instruction already exists.")
