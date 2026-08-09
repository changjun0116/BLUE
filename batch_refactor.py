import os
import re

def refactor_characters():
    char_dir = "src/20-characters"
    
    header_mapping = {
        r"##\s*Persona\b": "## 핵심 정체성 (Core Identity)",
        r"##\s*Core Identity\b": "## 핵심 정체성 (Core Identity)",
        r"##\s*핵심\s*정체성\b": "## 핵심 정체성 (Core Identity)",
        
        r"##\s*Personality & Traits\b": "## 성격 및 특징 (Personality & Traits)",
        r"##\s*성격\s*및\s*특징\b": "## 성격 및 특징 (Personality & Traits)",
        r"##\s*성격\b": "## 성격 및 특징 (Personality & Traits)",
        
        r"##\s*Relationships\b": "## 대인 관계 (Relationships)",
        r"##\s*주요\s*인간관계\b": "## 대인 관계 (Relationships)",
        
        r"##\s*Speech Patterns\b": "## 대사 및 말투 (Speech Patterns)",
        r"##\s*Dialogue Examples\b": "## 대사 및 말투 (Speech Patterns)",
        r"##\s*성격\s*및\s*말투\s*지침.*": "## 대사 및 말투 (Speech Patterns)",
        
        r"##\s*Anti-Meme.*": "## 취급 주의 및 금지 사항 (Anti-Meme & Guidelines)",
        r"##\s*주의\s*사항\b": "## 취급 주의 및 금지 사항 (Anti-Meme & Guidelines)",
        r"##\s*취급\s*주의.*": "## 취급 주의 및 금지 사항 (Anti-Meme & Guidelines)",
        
        r"##\s*Data Links\b": "## 🔗 관련 데이터링크 (AI Reference)"
    }
    
    mandatory_headers = [
        "## 핵심 정체성 (Core Identity)",
        "## 성격 및 특징 (Personality & Traits)",
        "## 대인 관계 (Relationships)",
        "## 대사 및 말투 (Speech Patterns)",
        "## 취급 주의 및 금지 사항 (Anti-Meme & Guidelines)"
    ]

    for root, dirs, files in os.walk(char_dir):
        for file in files:
            if not file.endswith(".md") or file == "_schema.md":
                continue
                
            filepath = os.path.join(root, file)
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
                
            original_content = content
            
            # Step 1: Replace headers
            for old_pat, new_h in header_mapping.items():
                content = re.sub(r"^" + old_pat + r".*$", new_h, content, flags=re.MULTILINE)
                
            # Step 2: Ensure mandatory headers exist
            # If the file doesn't have the new headers, we might just append them before Data Links
            missing = [h for h in mandatory_headers if h not in content]
            
            if missing:
                # Find where to append. Usually before Data Links or at the end.
                data_link_idx = content.find("## 🔗 관련 데이터링크")
                if data_link_idx == -1:
                    data_link_idx = len(content)
                
                append_text = "\n\n"
                for m in missing:
                    append_text += f"{m}\n- TBD (추가 예정)\n\n"
                    
                content = content[:data_link_idx] + append_text + content[data_link_idx:]
                
            if content != original_content:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(content)

def refactor_world():
    world_dir = "src/10-world/academies"
    rule_text = """
> **작업 규칙**: 목록에 없는 시설을 장면을 위해 함부로 만들지 않는다. 필요하면 위 장소 중에서 고르거나, "교실", "복도", "안뜰", "부실"처럼 일반적인 공간을 쓴다. **다른 학원의 시설을 이 학원에 옮겨 붙이지 않는다.**
"""
    for root, dirs, files in os.walk(world_dir):
        for file in files:
            if not file.endswith(".md"):
                continue
            
            filepath = os.path.join(root, file)
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
                
            if "목록에 없는 시설을 장면을 위해 함부로 만들지 않는다" not in content:
                # Append before data links or at the end
                data_link_idx = content.find("## 🔗 관련 데이터링크")
                if data_link_idx != -1:
                    content = content[:data_link_idx] + rule_text + "\n\n" + content[data_link_idx:]
                else:
                    content += "\n" + rule_text
                
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(content)

if __name__ == "__main__":
    refactor_characters()
    refactor_world()
