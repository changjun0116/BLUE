import os

bp_path = 'build/build.py'
with open(bp_path, 'r', encoding='utf-8') as f:
    content = f.read()

# Add our missing sections to compact_sections
old_compact = 'compact_sections = {\n'
new_compact = 'compact_sections = {\n        "핵심 뼈대 설정", "말투 규칙", "공식 대사 및 말투", "부가 지침",\n'

if "핵심 뼈대 설정" not in content:
    content = content.replace(old_compact, new_compact)
    with open(bp_path, 'w', encoding='utf-8') as f:
        f.write(content)
    print("Updated build.py successfully.")
else:
    print("Already updated.")
