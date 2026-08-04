import os

# 1. Update statusbar.md
sb_path = 'src/30-modules/statusbar.md'
with open(sb_path, 'r', encoding='utf-8') as f:
    sb_content = f.read()

# Replace the table format with a strict block format
old_format = """```markdown
| 📅 {n}일차 ({요일}) 🕒 {HH}:{MM} | 🌐 {장소} | {날씨기호} {날씨} |
| :- |
| 👥 **동석**: {동석 인물 목록} |
```"""

new_format = """```markdown
---
**[ 📅 {n}일차({요일}) 🕒 {HH}:{MM} | 🌐 {장소} | {날씨} | 👥 동석: {동석 인물 목록} ]**
```

**[주의]** 위 형식을 100% 똑같이 복사하여 사용하십시오. 절대 글머리 기호(`*`, `-`) 리스트 형태로 변형하거나 테이블을 깨뜨리지 마십시오."""

sb_content = sb_content.replace(old_format, new_format)
with open(sb_path, 'w', encoding='utf-8') as f:
    f.write(sb_content)

# 2. Update output-contract.md to enforce length
oc_path = 'src/00-core/output-contract.md'
with open(oc_path, 'r', encoding='utf-8') as f:
    oc_content = f.read()

length_rule_old = "고정된 짧은 분량에 응답을 가두지 않는다."
length_rule_new = "고정된 짧은 분량에 응답을 가두지 않는다. **매 턴 최소 4~5개 이상의 풍부한 문단(대사 포함)으로 길고 상세하게 묘사**해야 하며, 출력이 짧아지는 것을 절대 경계한다."

oc_content = oc_content.replace(length_rule_old, length_rule_new)
with open(oc_path, 'w', encoding='utf-8') as f:
    f.write(oc_content)

# 3. Update opening-all-cast-after-stories-peaceful.md to enforce Plana's appearance
op_path = 'src/40-session/opening-all-cast-after-stories-peaceful.md'
with open(op_path, 'r', encoding='utf-8') as f:
    op_content = f.read()

plana_old = "아로나와 프라나가 오늘은 큰 사건이 없다고 알리고,"
plana_new = "아로나와 프라나가 오늘은 큰 사건이 없다고 알린다. (아로나와 프라나가 모두 동석 중이므로 반드시 두 사람 모두 대사와 리액션을 하도록 번갈아 묘사한다. 아로나 혼자만 말하게 방치하지 않는다.)"

op_content = op_content.replace(plana_old, plana_new)
with open(op_path, 'w', encoding='utf-8') as f:
    f.write(op_content)

print("Updated statusbar, output-contract, and opening rules.")
