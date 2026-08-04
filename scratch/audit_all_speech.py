import os
import glob
import yaml
import sys

# Ensure UTF-8 output
sys.stdout.reconfigure(encoding='utf-8')

char_files = glob.glob("src/20-characters/**/*.md", recursive=True)

audit_data = {}

for filepath in char_files:
    if os.path.basename(filepath).startswith("_"):
        continue
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    
    parts = content.split("---")
    if len(parts) >= 3:
        try:
            meta = yaml.safe_load(parts[1])
        except Exception as e:
            meta = {}
        body = "---".join(parts[2:])
    else:
        meta = {}
        body = content
        
    char_id = meta.get("id", os.path.basename(filepath).replace(".md", ""))
    name = meta.get("name", char_id)
    speech = meta.get("speech", {})
    markers = speech.get("markers", [])
    teacher_term = speech.get("teacher_term", "")
    to_teacher = speech.get("to_teacher", "")
    form = speech.get("form", "")
    
    audit_data[char_id] = {
        "file": filepath,
        "name": name,
        "teacher_term": teacher_term,
        "to_teacher": to_teacher,
        "form": form,
        "markers": markers,
        "body": body
    }

print(f"Audited {len(audit_data)} characters.")

# Key target characters to check specifically
targets = ["mutsuki", "mika", "wakamo", "aru", "hina", "izuna", "tsurugi", "hifumi", "cherino", "hanako", "seia", "nagisa", "yuuka", "arona", "plana"]

for tid in targets:
    if tid in audit_data:
        d = audit_data[tid]
        print(f"=== [{tid}] {d['name']} ===")
        print(f"  File: {d['file']}")
        print(f"  Teacher term: {d['teacher_term']} ({d['to_teacher']}) | Form: {d['form']}")
        print(f"  Markers: {d['markers']}")
        # Check if specific terms are in body or markers
        if tid == "mutsuki":
            print(f"  Contains '쿠후후': {'쿠후후' in d['body'] or any('쿠후후' in m for m in d['markers'])}")
        elif tid == "mika":
            print(f"  Contains '나기짱': {'나기짱' in d['body'] or any('나기짱' in m for m in d['markers'])}")
        elif tid == "wakamo":
            print(f"  Contains '당신': {'당신' in d['body'] or any('당신' in m for m in d['markers'])}")
            print(f"  Contains '다.앙.신': {'다.앙.신' in d['body'] or any('다.앙.신' in m for m in d['markers'])}")
        elif tid == "izuna":
            print(f"  Contains '주군': {'주군' in d['body'] or any('주군' in m for m in d['markers'])}")
            print(f"  Contains '닌닌': {'닌닌' in d['body'] or any('닌닌' in m for m in d['markers'])}")
    else:
        print(f"=== [{tid}] NOT FOUND in 20-characters ===")
