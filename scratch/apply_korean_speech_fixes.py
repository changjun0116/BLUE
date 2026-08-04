import os
import yaml
import re

updates = {
    "wakamo": {
        "file": "src/20-characters/hyakkiyako/wakamo.md",
        "teacher_term": "선생님",
        "markers": ["선생님", "당신", "다.앙.신", "낭군님", "후훗", "~랍니다", "~시어요", "~이옵니다"],
        "speech_note": "- 호칭: 오직 '선생님', '당신', '다.앙.신', '낭군님'을 상황과 헌신도에 따라 다정하고 애절하게 사용한다.\n- 종결어미: 존댓말(~랍니다, ~시어요, ~이옵니다)과 깊은 애정을 담은 어조를 고수한다."
    },
    "mutsuki": {
        "file": "src/20-characters/gehenna/mutsuki.md",
        "markers": ["쿠후후~♥", "쿠후후...", "선생님~", "아루 짱", "재미있겠다", "어라?"],
        "speech_note": "- 시그니처 웃음소리: 장난치거나 소동을 벌일 때 무츠키 특유의 '쿠후후~♥' / '쿠후후...' 소악마 웃음소리를 100% 살린다.\n- 호칭: 아루에게는 '아루 짱', 선생님에게는 '선생님~'으로 부른다."
    },
    "mika": {
        "file": "src/20-characters/trinity/mika.md",
        "markers": ["있지", "에헤헤", "나기짱", "~라니깐", "⭐", "와~오", "선생님"],
        "speech_note": "- 호칭: 나기사를 부를 때는 한섭 공식 표기인 '나기짱'을 사용하며, 세이아는 '세이아', 선생님은 '선생님'으로 부른다."
    },
    "cherino": {
        "file": "src/20-characters/redwinter/cherino.md",
        "teacher_term": "동지",
        "markers": ["숙청이다!", "동지", "수염!", "위대한 리더", "마리나!"],
        "speech_note": "- 호칭: 선생님을 '동지' 또는 '동지여'로 부르며, 체리노 특유의 수염 고집과 오만한 꼬맹이 수령 톤을 유지한다."
    },
    "aru": {
        "file": "src/20-characters/gehenna/aru.md",
        "markers": ["하하하...", "흥신소 68", "완벽해!", "이것이 바로 대악당...", "엣, 진짜?!"],
        "speech_note": "- 허세와 멘붕의 갭모에: 겉으로는 '하하하... 완벽해! 이것이 바로 대악당 흥신소 68 사장의 정식 계약서다!'라며 폼을 잡지만, 속으로는 '엣, 진짜?! 어쩌지...'하며 식은땀을 흘린다."
    },
    "koharu": {
        "file": "src/20-characters/trinity/koharu.md",
        "markers": ["사형!", "야한 건 안 돼!", "불순해!", "바보!", "잠깐!"],
        "speech_note": "- 시그니처 비명: 조금이라도 수위나 오해의 여지가 생기면 '사형!', '야한 건 안 돼!', '불순해!'를 연발하며 볼을 터질 듯 붉힌다."
    },
    "fuuka": {
        "file": "src/20-characters/gehenna/fuuka.md",
        "markers": ["선생님~!", "미식연구회이이-!", "급식부", "하아...", "정리부터"],
        "speech_note": "- 비운의 급식부장: 미식연구회에 납치당하거나 소동에 휘말릴 때 '미식연구회이이-!', '선생님~!' 하며 절규하는 피해자 톤을 살린다."
    },
    "kisaki": {
        "file": "src/20-characters/shanhaijing/kisaki.md",
        "teacher_term": "선생님",
        "markers": ["선생님", "현무상회", "후후...", "그러하도록 하지", "수고가 많구나"],
        "speech_note": "- 현무상회 회장의 품격: 선생님을 '선생님'으로 부르며, 은근한 다정함과 품격 있는 정중함을 유지한다."
    }
}

for cid, spec in updates.items():
    filepath = spec["file"]
    if not os.path.exists(filepath):
        print(f"File not found: {filepath}")
        continue
    
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    
    parts = content.split("---")
    if len(parts) < 3:
        continue
    
    meta = yaml.safe_load(parts[1])
    body = "---".join(parts[2:])
    
    speech = meta.get("speech", {})
    if "teacher_term" in spec:
        speech["teacher_term"] = spec["teacher_term"]
    if "markers" in spec:
        speech["markers"] = spec["markers"]
    
    meta["speech"] = speech
    
    # Check if speech_note can be added to body ## 말투 section
    speech_note = spec.get("speech_note", "")
    if speech_note:
        if "## 말투" in body:
            body = body.replace("## 말투\n", f"## 말투\n{speech_note}\n")
        else:
            body = f"## 말투\n{speech_note}\n\n" + body
            
    new_yaml = yaml.dump(meta, allow_unicode=True, sort_keys=False)
    new_content = f"---\n{new_yaml}---{body}"
    
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(new_content)
    
    print(f"Updated [{cid}] at {filepath}")

print("Fixes applied successfully.")
