import os
import glob
import yaml

char_files = glob.glob("src/20-characters/**/*.md", recursive=True)
print(f"Total character files found: {len(char_files)}")

results = []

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
    
    results.append({
        "file": filepath,
        "id": char_id,
        "name": name,
        "teacher_term": teacher_term,
        "to_teacher": to_teacher,
        "markers": markers,
        "body_len": len(body)
    })

print(f"Parsed {len(results)} characters successfully.")
for r in results[:15]:
    print(f"ID: {r['id']} ({r['name']}) | Teacher: {r['teacher_term']} ({r['to_teacher']}) | Markers: {r['markers']}")
