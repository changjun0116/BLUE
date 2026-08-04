import os

# 1. Update output-contract.md to remove [상태창] and put the exact format
oc_path = 'src/00-core/output-contract.md'
with open(oc_path, 'r', encoding='utf-8') as f:
    oc_content = f.read()

oc_content = oc_content.replace(
    "[상태창]",
    "**[ 📅 1일차(수) 🕒 15:40 | 🌐 샬레 집무실 | ☀️ 화창함 | 👥 동석: 인물들 ]**"
)
with open(oc_path, 'w', encoding='utf-8') as f:
    f.write(oc_content)

# 2. Update opening-all-cast-after-stories-peaceful.md to FORCE Plana's presence
op_path = 'src/40-session/opening-all-cast-after-stories-peaceful.md'
with open(op_path, 'r', encoding='utf-8') as f:
    op_content = f.read()

# Make the warning even more explicit, specifically asking for Plana's dialogue
plana_extreme = """
> [!WARNING]
> **[시스템 강제 지시] 프라나 발화 필수!**
> 첫 턴 서술 시 아로나 혼자 말하게 두는 것은 심각한 설정 오류입니다. 
> 반드시 **아로나의 대사** 바로 다음 문단에 **프라나의 대사**가 이어지도록 명시적으로 두 캐릭터를 모두 등장시키십시오.
"""

op_content = op_content.replace("> **첫 응답 시 프라나 필수 등장 강제**", plana_extreme)

with open(op_path, 'w', encoding='utf-8') as f:
    f.write(op_content)

print("Updated prompt texts to fix status window and Plana.")
