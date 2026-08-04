import os
import re
import yaml

with open('scratch/all_legacy_text.txt', 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Parse tables
table_rows = re.findall(r'\|([^\|]+)\|([^\|]+)\|([^\|]*)\|([^\|]*)\|([^\|]*)\|([^\|]*)\|([^\|]*)\|([^\|]*)\|([^\|]*)\|', text)
char_data = {}
for row in table_rows:
    name = row[0].strip()
    if not name or name == '이름' or '-' in name or ':' in name: continue
    char_data[name] = {
        'code': row[1].strip(),
        'hair': row[2].strip(),
        'eyes': row[3].strip(),
        'personality': row[4].strip(),
        'speech': row[5].strip(),
        'hobby': row[6].strip(),
        'weapon': row[7].strip(),
        'grade': row[8].strip(),
    }

table_rows_7 = re.findall(r'\|([^\|]+)\|([^\|]+)\|([^\|]*)\|([^\|]*)\|([^\|]*)\|([^\|]*)\|([^\|]+)\|(?:\n|$)', text)
for row in table_rows_7:
    name = row[0].strip()
    if not name or name == '이름' or '-' in name or ':' in name or name in char_data: continue
    char_data[name] = {
        'code': row[1].strip(),
        'hair': row[2].strip(),
        'eyes': row[3].strip(),
        'personality': row[4].strip(),
        'speech': row[5].strip(),
        'hobby': '',
        'weapon': '',
        'grade': '',
        'extra': row[6].strip()
    }

# 2. Parse blocks
blocks = {}
current_name = None
current_block = []

for line in text.split('\n'):
    line = line.strip()
    if line.startswith('#') and not line.startswith('##') and not line.startswith('# ') and len(line) > 1:
        if current_name and current_block:
            blocks[current_name] = '\n'.join(current_block).strip()
        name_candidate = line.replace('#', '').split(':')[0].strip()
        if len(name_candidate) < 15:
            current_name = name_candidate
            current_block = []
    elif current_name:
        if line.startswith('[') and line.endswith(']'):
            if current_block:
                blocks[current_name] = '\n'.join(current_block).strip()
            current_name = None
            current_block = []
        else:
            current_block.append(line)

if current_name and current_block:
    blocks[current_name] = '\n'.join(current_block).strip()

def format_speech(speech_dict):
    if not speech_dict: return "지정되지 않음"
    form = speech_dict.get('form', 'informal')
    term = speech_dict.get('teacher_term', '선생')
    markers = speech_dict.get('markers', [])
    
    desc = "반말" if form == "informal" else "존댓말"
    res = f"기본적으로 {desc}을 사용하며, 선생님을 '{term}'이라 부릅니다."
    if markers:
        res += f" 특징적인 어휘/말버릇: {', '.join(markers)}"
    return res

def rebuild_file(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
    
    match = re.match(r'^---\n(.*?)\n---\n(.*)', content, re.DOTALL)
    if not match: return False
    
    fm_text = match.group(1)
    fm = yaml.safe_load(fm_text)
    
    name = fm.get('name')
    fullname = fm.get('name_full', '')
    aliases = fm.get('aliases', [])
    names = [name] + aliases + [fullname]
    
    exact_names = []
    for n in names:
        if n: exact_names.extend([n.strip(), n.split(' ')[-1].strip()])
    exact_names = list(set(exact_names))
    
    tdata = None
    bdata = None
    
    for n in exact_names:
        if not n: continue
        # Table data matching
        for k, v in char_data.items():
            if k == n or n in k.split(' '):
                tdata = v
                break
        if tdata: break
        
    for n in exact_names:
        if not n: continue
        # Block data matching
        for k, v in blocks.items():
            if k == n or n in k.split(' '):
                bdata = v
                break
        if bdata: break
        
    new_body = "## 핵심 뼈대 설정\n> [!IMPORTANT]\n> 아래 항목은 본 캐릭터의 정체성이자 우선 적용되어야 하는 핵심 설정입니다.\n\n"
    
    added_something = False
    
    if tdata:
        if tdata.get('hair') or tdata.get('eyes'):
            new_body += f"- **외형**: 머리카락({tdata.get('hair')}), 눈색({tdata.get('eyes')})\n"
        if tdata.get('personality'):
            new_body += f"- **성격**: {tdata.get('personality')}\n"
        if tdata.get('speech'):
            new_body += f"- **말투 특이사항**: {tdata.get('speech')}\n"
        if tdata.get('hobby'):
            new_body += f"- **취미**: {tdata.get('hobby')}\n"
        if tdata.get('extra'):
            new_body += f"- **특이사항**: {tdata.get('extra')}\n"
        new_body += "\n"
        added_something = True
        
    if bdata:
        for line in bdata.split('\n'):
            line = line.strip()
            if not line: continue
            if line.startswith('-'):
                new_body += f"{line}\n"
            elif line.startswith('*'):
                new_body += f"  {line}\n"
            else:
                new_body += f"- {line}\n"
        new_body += "\n"
        added_something = True
        
    if not added_something:
        new_body += "- 뼈대 문서에 구체적으로 서술된 고유 설정이 없습니다. 이름과 소속을 바탕으로 자연스럽게 연기하십시오.\n\n"
        
    new_body += "## 부가 지침\n"
    weapon = fm.get('weapon') or (tdata.get('weapon') if tdata else '알 수 없음')
    if weapon:
        new_body += f"- **무기**: {weapon}\n"
    new_body += f"- **말투 지침**: {format_speech(fm.get('speech'))}\n"
    
    new_content = f"---\n{fm_text}\n---\n\n{new_body}"
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(new_content)
    return True

count = 0
for root, _, files in os.walk('src/20-characters'):
    for file in files:
        if file.endswith('.md'):
            if rebuild_file(os.path.join(root, file)):
                count += 1

print(f"Rebuilt {count} character files with robust word matching.")
