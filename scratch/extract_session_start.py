import sys

content = open('dist/runtime/all-cast-after-stories-peaceful.md', encoding='utf-8').read()
start = content.find('## 세션 시작 시점')
end = content.find('## 완료된 메인 스토리', start + 10)
if end == -1: end = start + 2000

with open('scratch/session_start.txt', 'w', encoding='utf-8') as f:
    f.write(content[start:end])
