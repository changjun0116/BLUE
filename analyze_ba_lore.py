import os
import re
import json

def analyze():
    world_dir = "src/10-world"
    char_dir = "src/20-characters"
    
    issues = {
        "critical_issues": [],
        "warnings": [],
        "rp_suggestions": []
    }
    
    # Common fan-memes that might indicate OOC or excessive memeing if not handled carefully
    meme_keywords = ["100kg", "정실", "캬루", "페도", "암컷", "메스가키", "마망", "식충이", "대두", "똥로나", "허접"]
    
    def check_file(filepath):
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
            
        filename = os.path.basename(filepath)
        
        # 1. Check YAML consistency (rudimentary)
        academy_match = re.search(r'academy:\s*(.+)', content)
        if academy_match:
            academy = academy_match.group(1).strip().strip('"\'').lower()
            # If the file is in 20-characters, the parent folder should match the academy
            parts = filepath.split(os.sep)
            if "20-characters" in parts:
                folder_academy = parts[parts.index("20-characters") + 1]
                # Special cases where folder doesn't exactly match metadata, handle loosely
                if academy != folder_academy and folder_academy != "independent" and folder_academy != "shale":
                    issues["critical_issues"].append(f"[{filepath}] YAML academy '{academy}' does not match folder '{folder_academy}'")

        # 2. Check for Memes
        found_memes = []
        for meme in meme_keywords:
            if meme in content:
                found_memes.append(meme)
        if found_memes:
            issues["warnings"].append(f"[{filepath}] Contains potential fan-meme keywords: {', '.join(found_memes)}. Check for OOC.")

        # 3. RP Optimization Check
        rp_keywords = ["행동", "말투", "어조", "지침", "예시", "상황극"]
        has_rp_guide = any(kw in content for kw in rp_keywords)
        if not has_rp_guide and "20-characters" in filepath and filename != "_schema.md":
            issues["rp_suggestions"].append(f"[{filepath}] Lacks clear action/speech guidelines for RP.")
            
        # 4. Check for '귀엽다', '차갑다' without context (too simple)
        abstract_adjectives = ["귀엽다", "차갑다", "착하다", "나쁘다"]
        found_abstract = []
        for adj in abstract_adjectives:
            if adj in content and not has_rp_guide:
                found_abstract.append(adj)
        if found_abstract:
             issues["warnings"].append(f"[{filepath}] Uses abstract adjectives like {', '.join(found_abstract)} without clear behavioral guidelines.")

    for root, dirs, files in os.walk(world_dir):
        for file in files:
            if file.endswith(".md"):
                check_file(os.path.join(root, file))
                
    for root, dirs, files in os.walk(char_dir):
        for file in files:
            if file.endswith(".md"):
                check_file(os.path.join(root, file))
                
    with open("lore_analysis_report.json", "w", encoding='utf-8') as f:
        json.dump(issues, f, ensure_ascii=False, indent=2)
        
if __name__ == "__main__":
    analyze()
