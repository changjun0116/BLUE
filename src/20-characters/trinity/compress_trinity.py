import glob, re, os

def compress_line(line):
    if not line.strip(): return line
    
    # Strip basic markdown list markers if present so we can rebuild it
    line = re.sub(r'^-\s*\*\*', '- ', line)
    line = re.sub(r'^-\s*', '', line)
    line = re.sub(r'^\*\*\s*', '', line)
    line = re.sub(r'\*\*', '', line)

    replacements = [
        (r'매우 좋아(?:하며|하고|하는|한다)', '好(極)'),
        (r'좋아하(?:며|고|는|다)', '好'),
        (r'싫어하(?:며|고|는|다)', '嫌'),
        (r'금지합니(?:다|까\?)', 'X'),
        (r'금지(?:한다|됨)', 'X'),
        (r'하지 마세요', 'X'),
        (r'하지마세요', 'X'),
        (r'그리고', '+'),
        (r'하지만', '/'),
        (r'그래서', '→'),
        (r'선생님', '선생'),
        (r'이명은', '이명:'),
        (r'특징적인 어휘/말버릇:', '말버릇:'),
        (r'기본적으로 존댓말을 사용하며,', '존댓말.'),
        (r'기본적으로 반말을 사용하며,', '반말.'),
        (r'~라고 부릅니다\.', '호칭.'),
        (r'(입니다|합니다|한다|이다|입니다\.|합니다\.|한다\.|이다\.)$', ''),
        (r'하는 성격', '성격'),
        (r'하는 모습', '모습'),
        (r'가지고 있', '보유'),
        (r'대한 깊은 애정', '애정+'),
        (r'자신을', '본인'),
        (r'지극히 평범하다고 여기며', '평범함 콤플렉스'),
        (r'개성이 뚜렷하고 특별한 점이 있는', '개성있는'),
        (r'다른 사람들을 내심 부러워한다', '타인부러워함'),
    ]
    for old, new in replacements:
        line = re.sub(old, new, line)
    
    line = re.sub(r'\s*\+\s*', '+', line)
    line = re.sub(r'\s*→\s*', '→', line)
    line = re.sub(r'\s*/\s*', '/', line)
    
    # Prefix with bullet
    if not line.startswith('>'):
        line = '- ' + line.strip()
        
    return line

def process_file(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # Match frontmatter
    fm_match = re.search(r'^---.*?^---\n', content, re.MULTILINE | re.DOTALL)
    if not fm_match: return
    frontmatter = fm_match.group(0)

    # Match links
    links_match = re.search(r'^## 🔗 관련 데이터링크.*', content, re.MULTILINE | re.DOTALL)
    links = links_match.group(0) if links_match else "## 🔗 관련 데이터링크 (AI Reference)\n- 소속 동아리 및 학원 인물: `src\\20-characters\\trinity\\` 내 존재\n- 주요 활동 장소: `src\\10-world\\academies\\trinity.md` 참조\n"

    # The middle part
    middle = content[fm_match.end():links_match.start() if links_match else len(content)]
    
    lines = middle.split('\n')
    
    core, personality, rel, speech, anti = [], [], [], [], []
    current_section = core
    
    for line in lines:
        if line.startswith('#'):
            line_lower = line.lower()
            if 'persona' in line_lower or 'identity' in line_lower or '핵심' in line_lower or '정체성' in line_lower or '뼈대' in line_lower:
                current_section = core
            elif 'personal' in line_lower or '성격' in line_lower or 'trait' in line_lower or '특징' in line_lower:
                current_section = personality
            elif 'relation' in line_lower or '관계' in line_lower:
                current_section = rel
            elif 'speech' in line_lower or 'dialogue' in line_lower or '대사' in line_lower or '말투' in line_lower or '지침' in line_lower:
                current_section = speech
            elif 'anti-meme' in line_lower or '주의' in line_lower or '금지' in line_lower:
                current_section = anti
            else:
                pass 
            continue
        
        if not line.strip(): continue
        
        compressed = compress_line(line)
        current_section.append(compressed)
        
    # Remove empty indicators, if a section is empty we just drop it or leave it minimal
    new_middle = "## 핵심 뼈대 설정\n"
    new_middle += "\n".join(core) if core else ""
    new_middle += "\n\n## 성격\n"
    new_middle += "\n".join(personality) if personality else ""
    new_middle += "\n\n## 관계\n"
    new_middle += "\n".join(rel) if rel else ""
    new_middle += "\n\n## 말투\n"
    new_middle += "\n".join(speech) if speech else ""
    new_middle += "\n\n## 연기 시 주의\n"
    new_middle += "> [!WARNING]\n> 본 캐릭터의 성격과 서사를 훼손하는 인터넷 밈, 과도한 2차 창작 설정의 차용을 금지합니다.\n"
    new_middle += "\n".join(anti) if anti else ""
    
    # Remove extra spaces
    new_middle = re.sub(r'\n{3,}', '\n\n', new_middle)
    
    new_content = frontmatter + new_middle + "\n\n" + links
    
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(new_content)
    print(f"Compressed {filepath}")

for f in glob.glob('c:/Users/ChangJun/Documents/antigravity/sharp-chandrasekhar/BLUE/src/20-characters/trinity/*.md'):
    process_file(f)
print("Finished compression.")
