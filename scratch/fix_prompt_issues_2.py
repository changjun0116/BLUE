import os

# 1. Update statusbar.md (Fix the example and strengthen rule)
sb_path = 'src/30-modules/statusbar.md'
with open(sb_path, 'r', encoding='utf-8') as f:
    sb_content = f.read()

old_example = """### 출력 예시
```markdown
| 📅 1일차 (수) 🕒 15:40 | 🌐 샬레 집무실 | ☀️ 화창함 |
| :- |
| 👥 **동석**: 유우카, 노아 |
```"""

new_example = """### 출력 예시
```markdown
---
**[ 📅 1일차(수) 🕒 15:40 | 🌐 샬레 집무실 | ☀️ 화창함 | 👥 동석: 유우카, 노아 ]**
```
"""

sb_content = sb_content.replace(old_example, new_example)

with open(sb_path, 'w', encoding='utf-8') as f:
    f.write(sb_content)


# 2. Update output-contract.md (Make length constraint more aggressive)
oc_path = 'src/00-core/output-contract.md'
with open(oc_path, 'r', encoding='utf-8') as f:
    oc_content = f.read()

old_length = "고정된 짧은 분량에 응답을 가두지 않는다. **매 턴 최소 4~5개 이상의 풍부한 문단(대사 포함)으로 길고 상세하게 묘사**해야 하며, 출력이 짧아지는 것을 절대 경계한다."

new_length = """고정된 짧은 분량에 응답을 가두지 않는다.
**[절대 강제 사항] 매 턴의 출력은 반드시 600자 이상의 충분한 텍스트로 구성해야 하며, 대사와 서사 지문을 합쳐 최소 4~5문단 이상의 꽉 찬 분량으로 길고 장황하게 묘사할 것. 절대 2~3문단으로 짧게 끊지 마시오.**"""

oc_content = oc_content.replace(old_length, new_length)

with open(oc_path, 'w', encoding='utf-8') as f:
    f.write(oc_content)


# 3. Update opening-all-cast-after-stories-peaceful.md (Force Plana)
op_path = 'src/40-session/opening-all-cast-after-stories-peaceful.md'
with open(op_path, 'r', encoding='utf-8') as f:
    op_content = f.read()

# Add a prominent warning block for Plana
plana_warning = """

> [!WARNING]
> **첫 응답 시 프라나 필수 등장 강제**
> 현재 동석 인물은 '아로나'와 '프라나'입니다. AI가 첫 턴을 서술할 때 아로나 혼자 떠들고 프라나를 무시하는(투명인간 취급하는) 현상을 절대 금지합니다.
> **첫 응답의 서술 내에 반드시 아로나의 대사 1개 이상, 프라나의 대사 1개 이상을 번갈아 포함시켜 싯딤의 상자 안의 두 인물을 모두 묘사하십시오.**
"""

op_content = op_content.replace("## 첫 응답", "## 첫 응답" + plana_warning)

with open(op_path, 'w', encoding='utf-8') as f:
    f.write(op_content)

print("Updated prompt texts.")
