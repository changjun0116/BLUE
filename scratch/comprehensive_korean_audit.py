import os
import glob
import yaml
import sys

sys.stdout.reconfigure(encoding='utf-8')

char_files = glob.glob("src/20-characters/**/*.md", recursive=True)

checks = [
    # (id, name, expected_markers, expected_teacher_term, expected_address_terms)
    ("mutsuki", "무츠키", ["쿠후후~♥", "쿠후후...", "어라?", "선생님~"], "선생님", {"아루": "아루 짱"}),
    ("mika", "미카", ["있지", "에헤헤", "~라니깐", "⭐", "와~오"], "선생님", {"나기사": "나기짱", "세이아": "세이아"}),
    ("wakamo", "와카모", ["선생님", "당신", "다.앙.신", "후훗", "낭군님"], "선생님", {}),
    ("aru", "아루", ["하하하...", "흥신소 68", "완벽해!", "대악당", "엣, 진짜?!"], "선생님", {"카요코": "카요코", "무츠키": "무츠키", "하루카": "하루카"}),
    ("cherino", "체리노", ["숙청이다!", "동지", "수염!", "위대한"], "동지", {"토모에": "토모에", "마리나": "마리나"}),
    ("marina", "마리나", ["회장님!", "숙청", "혁명"], "선생", {"체리노": "회장님"}),
    ("hina", "히나", ["하아...", "선생님", "선도부", "내가 처리할게"], "선생님", {"아코": "아코"}),
    ("ako", "아코", ["히나 부장님", "선생님", "선도부"], "선생님", {"히나": "히나 부장님"}),
    ("hifumi", "히후미", ["아하하...", "페로로", "파우스트"], "선생님", {"아즈사": "아즈사 쨩", "나기사": "나기사 님"}),
    ("hanako", "하나코", ["후후...", "어머나", "어떤 의미일까요?"], "선생님", {"코하루": "코하루 쨩"}),
    ("koharu", "코하루", ["사형!", "야한 건 안 돼!", "바보!"], "선생님", {"하나코": "하나코 쨩"}),
    ("tsurugi", "츠루기", ["키에에엑!", "기, 기에...", "서, 선생님..."], "선생님", {"하스미": "하스미"}),
    ("izuna", "이즈나", ["주군!", "닌닌!", "인법"], "주군", {"선생님": "주군"}),
    ("haruna", "하루나", ["미식", "선생님", "후후..."], "선생님", {"후우카": "후우카 쨩", "준코": "준코"}),
    ("fuuka", "후우카", ["선생님~!", "미식연구회이이-!", "급식부"], "선생님", {"아루": "아루 쨩"}),
    ("yuuka", "유우카", ["선생님!", "계산이 맞지 않아요", "영수증"], "선생님", {"노아": "노아", "모모이": "모모이 양"}),
    ("noa", "노아", ["후후...", "유우카 쨩", "기록"], "선생님", {"유우카": "유우카 쨩"}),
    ("arona", "아로나", ["선생님!", "자짠~!", "라랄라♪", "음냐"], "선생님", {"프라나": "프라나 쨩"}),
    ("plana", "프라나", ["확인했습니다", "보고드립니다", "아로나 선배"], "선생님", {"아로나": "아로나 선배"}),
    ("miyako", "미야코", ["선생님", "SRT", "소대장"], "선생님", {"사키": "사키", "미유": "미유"}),
    ("miyu", "미유", ["저 같은 건...", "죄송해요...", "쓰레기통"], "선생님", {}),
    ("kisaki", "키사키", ["선생님", "현무상회", "후후..."], "선생님", {})
]

char_map = {}
for filepath in char_files:
    if os.path.basename(filepath).startswith("_"):
        continue
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    parts = content.split("---")
    if len(parts) >= 3:
        try:
            meta = yaml.safe_load(parts[1])
        except Exception:
            meta = {}
        body = "---".join(parts[2:])
    else:
        meta = {}
        body = content
    cid = meta.get("id", os.path.basename(filepath).replace(".md", ""))
    char_map[cid] = {"file": filepath, "meta": meta, "body": body}

print(f"=== COMPREHENSIVE KOREAN LOCALIZATION AUDIT REPORT ===")
for cid, name, exp_markers, exp_teacher, exp_address in checks:
    if cid not in char_map:
        print(f"[MISSING CARD] {cid} ({name}) not found!")
        continue
    
    data = char_map[cid]
    meta = data["meta"]
    body = data["body"]
    speech = meta.get("speech", {})
    markers = speech.get("markers", [])
    teacher_term = speech.get("teacher_term", "")
    
    missing_m = [m for m in exp_markers if m not in markers and m not in body]
    print(f"\n--- [{cid}] {name} ---")
    print(f"  Current Teacher Term: '{teacher_term}' (Expected: '{exp_teacher}')")
    print(f"  Current Markers: {markers}")
    if missing_m:
        print(f"  ⚠️ MISSING SIGNATURE MARKERS/KEYWORDS: {missing_m}")
    else:
        print(f"  ✅ All signature markers/keywords present!")
