import os
import re

legacy_files = [
    '로어북_배경설정프롬프트.txt',
    '로어북_시스템프롬프트.txt',
    '로어북_캐릭터베이스프롬프트.txt',
    '로어북_캐릭터상세프롬프트.txt',
    '메인 프롬프트.txt',
    '시작상황 프롬프트.txt'
]

# Read all texts
content = ""
for file in legacy_files:
    if os.path.exists(file):
        with open(file, 'r', encoding='utf-8') as f:
            content += f.read() + "\n\n"
            
with open('scratch/all_legacy_text.txt', 'w', encoding='utf-8') as f:
    f.write(content)

print("Combined legacy texts into scratch/all_legacy_text.txt")
