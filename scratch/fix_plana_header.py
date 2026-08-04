import os

plana_path = 'src/20-characters/shale/plana.md'
with open(plana_path, 'r', encoding='utf-8') as f:
    content = f.read()

content = content.replace("## 공식 대사 및 말투 (반드시 반영)", "## 공식 대사 및 말투")

with open(plana_path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Fixed header in plana.md")
