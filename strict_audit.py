import os
import re
import json

def generate_audit_report():
    char_dir = "src/20-characters"
    world_dir = "src/10-world"
    
    report = {
        "format_non_compliant": [],
        "missing_dialogue_examples": [],
        "missing_anti_meme": [],
        "lore_meme_warnings": [],
        "yaml_inconsistencies": []
    }
    
    meme_keywords = ["100kg", "정실", "캬루", "페도", "암컷", "메스가키", "마망", "식충이", "대두", "똥로나", "허접", "빡통"]
    
    expected_headers = [
        r"##\s*핵심 정체성",
        r"##\s*성격",
        r"##\s*대인\s*관계",
        r"##\s*대사\s*및\s*말투",
        r"##\s*취급\s*주의"
    ]

    for root, dirs, files in os.walk(char_dir):
        for file in files:
            if not file.endswith(".md") or file == "_schema.md":
                continue
                
            filepath = os.path.join(root, file)
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
                
            # YAML check
            academy_match = re.search(r'^academy:\s*(.+)$', content, re.MULTILINE)
            if academy_match:
                academy = academy_match.group(1).strip().strip('"\'').lower()
                folder_academy = os.path.basename(root)
                if academy != folder_academy and folder_academy not in ["independent", "shale", "gsc"]:
                    report["yaml_inconsistencies"].append(f"{filepath}: YAML academy '{academy}' vs Folder '{folder_academy}'")
                    
            # Header check
            missing_headers = []
            for h in expected_headers:
                if not re.search(h, content):
                    missing_headers.append(h.replace(r"\s*", " ").replace(r"## ", ""))
            
            if missing_headers:
                report["format_non_compliant"].append({
                    "file": filepath,
                    "missing": missing_headers
                })
                
            # Dialogue examples check
            if not re.search(r"대사 예시|Dialogue Examples", content, re.IGNORECASE):
                report["missing_dialogue_examples"].append(filepath)
                
            # Anti-meme check
            if not re.search(r"주의 사항|Anti-Meme", content, re.IGNORECASE):
                report["missing_anti_meme"].append(filepath)
                
            # Meme warning check (if it contains memes but doesn't have anti-meme section, it's very dangerous)
            found_memes = [m for m in meme_keywords if m in content]
            if found_memes:
                report["lore_meme_warnings"].append({
                    "file": filepath,
                    "memes": found_memes,
                    "has_guard": bool(re.search(r"주의 사항|Anti-Meme", content, re.IGNORECASE))
                })

    # write out json
    with open("full_audit.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    generate_audit_report()
