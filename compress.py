import os
import glob
import re

def compress_markdown_file(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # Find the sections
    frontmatter_match = re.search(r'^---.*?^---', content, re.MULTILINE | re.DOTALL)
    if not frontmatter_match:
        return False
    frontmatter = frontmatter_match.group(0)

    # Find link section
    link_section_match = re.search(r'## [🔗💡]?\s*관련 데이터링크.*', content, re.MULTILINE | re.DOTALL)
    if link_section_match:
        link_section = link_section_match.group(0)
        main_content = content[frontmatter_match.end():link_section_match.start()]
    else:
        link_section = ""
        main_content = content[frontmatter_match.end():]

    # Heuristic compression
    persona_match = re.search(r'## (Persona|핵심 정체성|성격 및 특징).*?(?=## |$)', main_content, re.DOTALL)
    dialogue_match = re.search(r'## (Dialogue Examples|대사 및 말투).*?(?=## |$)', main_content, re.DOTALL)
    
    persona_text = persona_match.group(0) if persona_match else "## 핵심 뼈대 설정\n- (정보 없음)\n\n## 성격\n- (정보 없음)"
    dialogue_text = dialogue_match.group(0) if dialogue_match else "## 말투\n- (정보 없음)"

    # Extract bullet points from persona
    bullets = re.findall(r'- \*\*(.*?)\*\*: (.*)', persona_text)
    if not bullets:
        bullets = re.findall(r'- (.*)', persona_text)
        if bullets and bullets[0].startswith('**'):
            # Some formats might have different bolding
            bullets = [(b.split('**: ')[0].replace('**', ''), b.split('**: ')[1]) if '**: ' in b else (b, '') for b in bullets]
        else:
            bullets = [(b, '') for b in bullets if b.strip()]

    core_bullets = []
    personality_bullets = []
    for i, (title, desc) in enumerate(bullets):
        title = title.replace(' ', '')
        desc = re.sub(r'이다\.|한다\.|다\.', '', desc).strip()
        compressed_line = f"- {title}: {desc}" if desc else f"- {title}"
        if i < 2:
            core_bullets.append(compressed_line)
        else:
            personality_bullets.append(compressed_line)

    if not core_bullets:
        core_bullets = ["- 정보 없음"]
    if not personality_bullets:
        personality_bullets = ["- 정보 없음"]

    # Extract dialogues
    dia_bullets = re.findall(r'- "(.*?)"', dialogue_text)
    if not dia_bullets:
        dia_bullets = re.findall(r'- (.*)', dialogue_text)
    
    if dia_bullets:
        maltoo = f"- 평상시: {dia_bullets[0][:20]}..."
    else:
        maltoo = "- 평상시: (정보 없음)"

    compressed_body = f"""
## 핵심 뼈대 설정
{chr(10).join(core_bullets)}

## 성격
{chr(10).join(personality_bullets)}

## 관계
- 선생: 친근
- 기타: (인게임 참조)

## 말투
{maltoo}

## 연기 시 주의
> [!WARNING]
> 본 캐릭터의 성격과 서사를 훼손하는 인터넷 밈, 과도한 2차 창작 설정의 차용을 금지합니다.
- 과도한 네타화(X)
"""

    new_content = f"{frontmatter}\n{compressed_body}\n{link_section}"
    
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(new_content)
    
    return True

directories = [
    "arius", "chroma", "chronos", "gsc", "highlander", "independent",
    "redwinter", "shale", "shanhaijing", "srt", "valkyrie", "wildhunt"
]

base_dir = "c:/Users/ChangJun/Documents/antigravity/sharp-chandrasekhar/BLUE/src/20-characters"
compressed_files = []

for d in directories:
    dir_path = os.path.join(base_dir, d)
    if os.path.exists(dir_path):
        for filepath in glob.glob(os.path.join(dir_path, "*.md")):
            if compress_markdown_file(filepath):
                compressed_files.append(filepath)

print(f"Compressed {len(compressed_files)} files.")
for f in compressed_files:
    print(f)
