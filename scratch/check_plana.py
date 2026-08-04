import sys

content = open('dist/runtime/all-cast-after-stories-peaceful.md', encoding='utf-8').read()
start = content.find('### 프라나')
end = content.find('###', start + 10)
if end == -1: end = start + 1000

with open('scratch/check_plana.txt', 'w', encoding='utf-8') as f:
    f.write(content[start:end])
