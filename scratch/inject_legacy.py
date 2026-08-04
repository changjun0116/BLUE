import os
import yaml
import re

with open('scratch/all_legacy_text.txt', 'r', encoding='utf-8') as f:
    text = f.read()

# Parse blocks
blocks = {}
current_name = None
current_block = []

for line in text.split('\n'):
    line = line.strip()
    if line.startswith('#') and not line.startswith('##') and not line.startswith('# ') and len(line) > 1:
        if current_name and current_block:
            blocks[current_name] = '\n'.join(current_block).strip()
        current_name = line.replace('#', '').split(':')[0].strip()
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

# Print parsed block names
print("Parsed block names:", list(blocks.keys())[:20])

def inject_legacy(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
    
    match = re.match(r'^---\n(.*?)\n---\n(.*)', content, re.DOTALL)
    if not match: return False
    
    fm_text = match.group(1)
    body = match.group(2)
    fm = yaml.safe_load(fm_text)
    
    name = fm.get('name')
    fullname = fm.get('name_full', '')
    aliases = fm.get('aliases', [])
    
    names_to_check = [name] + aliases + [fullname]
    
    # Try to find a matching block
    found_block = None
    for n in names_to_check:
        if not n: continue
        for k, v in blocks.items():
            if n == k or (len(n)>1 and n in k) or (len(k)>1 and k in n):
                found_block = v
                break
        if found_block: break

    # Check if already injected
    if '## 핵심 뼈대 설정' in body:
        return False
        
    if found_block:
        # Clean up the block text for markdown
        cleaned_block = []
        for line in found_block.split('\n'):
            line = line.strip()
            if not line:
                cleaned_block.append("")
            elif line.startswith('-'):
                cleaned_block.append(f"{line}")
            elif line.startswith('*'):
                cleaned_block.append(f"  {line}")
            else:
                cleaned_block.append(line)
                
        injection = "\n## 핵심 뼈대 설정\n> [!IMPORTANT]\n> 아래 항목은 본 캐릭터의 핵심 정체성이자 우선 적용되어야 하는 기존 뼈대 문서의 설정입니다. 위쪽의 범용적인 지침과 충돌할 경우 아래 설정을 최우선으로 따르십시오.\n\n"
        injection += '\n'.join(cleaned_block) + "\n"
        
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(f"---\n{fm_text}\n---\n{body}\n{injection}")
        return True
    return False

count = 0
for root, _, files in os.walk('src/20-characters'):
    for file in files:
        if file.endswith('.md'):
            if inject_legacy(os.path.join(root, file)):
                count += 1
                
print(f"Injected legacy blocks into {count} character files.")
