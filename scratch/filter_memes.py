import os
import re

replacements = {
    # Shiroko
    "틈만나면은행털생각": "가끔 엉뚱한 기행을 진지하게 제안함 (예: 은행을 털자고 함)",
    "기행자주저지름": "예상치 못한 엉뚱한 행동을 하기도 함",
    
    # Meru
    "부녀자속성": "동인 작가 활동에 열정적임",
    "실제학생모티브의GL등 그림": "주변 인물들을 모티브로 한 동인 창작을 즐김",
    "오타쿠+음흉": "마니아적 기질이 강함",
    
    # Makoto
    "바보": "엉뚱하고 직관적인 판단을 내림",
    "능지처참": "계산적이기보단 감각에 의존함",
    "능지": "지혜",
    
    # Koharu
    "야한잡지수집": "은밀한 취미가 있음",
    "야한잡지": "불건전한 잡지",
    "변태": "불건전한 주제에 과민 반응함",
    
    # Nodoka
    "스토커": "관찰과 미행에 능함 (선생님을 몰래 지켜봄)",
    
    # General toxic/meme words
    "찌질함": "소심하고 기가 눅어 있음",
    "음흉": "호기심이 지나치게 많음"
}

count = 0
for root, _, files in os.walk('src/20-characters'):
    for file in files:
        if file.endswith('.md'):
            filepath = os.path.join(root, file)
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
                
            original_content = content
            for old, new in replacements.items():
                content = content.replace(old, new)
                
            if content != original_content:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(content)
                count += 1
                
print(f"Filtered memes in {count} character files.")
