import os
import re
import yaml
from glob import glob

with open('scratch/all_legacy_text.txt', 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Parse tables
# Format: |이름|캐릭터코드|머리카락|눈색|성격|말투|취미|무기|학년|
# Note: some tables might have different headers. We'll find all table rows and match them if they look like character data.
table_rows = re.findall(r'\|([^\|]+)\|([^\|]+)\|([^\|]*)\|([^\|]*)\|([^\|]*)\|([^\|]*)\|([^\|]*)\|([^\|]*)\|([^\|]*)\|', text)
char_data_from_table = {}
for row in table_rows:
    name = row[0].strip()
    if name == '이름' or name == '-': continue
    char_data_from_table[name] = {
        'code': row[1].strip(),
        'hair': row[2].strip(),
        'eyes': row[3].strip(),
        'personality': row[4].strip(),
        'speech': row[5].strip(),
        'hobby': row[6].strip(),
        'weapon': row[7].strip(),
        'grade': row[8].strip(),
    }

# Some tables might have less/different columns, like GSC
# |이름|캐릭터코드|머리카락|눈색|성격|말투|특이사항|
table_rows_7 = re.findall(r'\|([^\|]+)\|([^\|]+)\|([^\|]*)\|([^\|]*)\|([^\|]*)\|([^\|]*)\|([^\|]+)\|(?:\n|$)', text)
for row in table_rows_7:
    name = row[0].strip()
    if name == '이름' or name == '-' or name in char_data_from_table: continue
    char_data_from_table[name] = {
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

# 2. Parse blocks starting with `#`
blocks = {}
current_name = None
current_block = []

for line in text.split('\n'):
    line = line.strip()
    if line.startswith('#') and not line.startswith('##') and not line.startswith('# ') and len(line) > 1:
        # Check if it's a character block
        # Could be `#시이나 츠무기` or `#현룡문`
        name_candidate = line[1:].split(':')[0].strip()
        if current_name:
            blocks[current_name] = '\n'.join(current_block)
        current_name = name_candidate
        current_block = []
    elif current_name:
        if line.startswith('[') and line.endswith(']'):
            # This is a section change, end current block
            blocks[current_name] = '\n'.join(current_block)
            current_name = None
        else:
            current_block.append(line)

if current_name:
    blocks[current_name] = '\n'.join(current_block)

# Function to update a character markdown file
def update_char_file(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Extract frontmatter
    match = re.match(r'^---\n(.*?)\n---\n(.*)', content, re.DOTALL)
    if not match: return False
    
    frontmatter_text = match.group(1)
    body = match.group(2)
    fm = yaml.safe_load(frontmatter_text)
    
    name = fm.get('name')
    aliases = fm.get('aliases', [])
    names_to_check = [name] + aliases
    
    # Try to find table data
    tdata = None
    for n in names_to_check:
        # Exact or partial match (e.g. "시이나 츠무기" in aliases, table has "츠무기")
        for k in char_data_from_table:
            if k == n or k in n:
                tdata = char_data_from_table[k]
                break
        if tdata: break
        
    # Try to find block data
    bdata = None
    for n in names_to_check:
        for k in blocks:
            if k == n or n in k:
                bdata = blocks[k]
                break
        if bdata: break
        
    if not tdata and not bdata:
        return False
        
    # If the body already has rich content (not generic), maybe skip or append
    # Generic bodies usually have phrases like "본연의 소임과 동아리 목표를 성실히 수행하며"
    # or they are very short. Let's just rewrite the body nicely.
    
    new_body = ""
    
    if tdata:
        new_body += "## 기본 정보\n"
        if tdata.get('hair') or tdata.get('eyes'):
            new_body += f"- **외형**: 머리카락({tdata.get('hair')}), 눈색({tdata.get('eyes')})\n"
        if tdata.get('personality'):
            new_body += f"- **성격**: {tdata.get('personality')}\n"
        if tdata.get('speech'):
            new_body += f"- **말투**: {tdata.get('speech')}\n"
        if tdata.get('hobby'):
            new_body += f"- **취미**: {tdata.get('hobby')}\n"
        if tdata.get('weapon'):
            new_body += f"- **무기**: {tdata.get('weapon')}\n"
        if tdata.get('extra'):
            new_body += f"- **특이사항**: {tdata.get('extra')}\n"
        new_body += "\n"
        
        # update frontmatter if weapon is missing
        if tdata.get('weapon') and not fm.get('weapon'):
            frontmatter_text += f"\nweapon: {tdata.get('weapon')}"
            
    if bdata and bdata.strip():
        new_body += "## 상세 설정 및 연기 지침 (뼈대 문서 원본)\n"
        new_body += bdata.strip() + "\n\n"
        
    new_body += "## 시스템 및 세계관 규칙\n"
    new_body += "- 이 정보들은 캐릭터를 RP하기 위한 핵심 설정입니다. 원본 뼈대 문서의 설정을 최우선으로 반영하여 연기하십시오.\n"
    
    new_content = f"---\n{frontmatter_text}\n---\n\n{new_body}"
    
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(new_content)
        
    return True

# Process all character files
count = 0
for root, _, files in os.walk('src/20-characters'):
    for file in files:
        if file.endswith('.md'):
            if update_char_file(os.path.join(root, file)):
                count += 1

print(f"Updated {count} character files.")
