import sys

with open('dist/runtime/all-cast-after-stories-peaceful.md', 'r', encoding='utf-8') as f:
    lines = f.read().splitlines()

res = []
for i, l in enumerate(lines):
    if '상태창' in l:
        res.append(f'{i}: {l}')

with open('scratch/search_result.txt', 'w', encoding='utf-8') as f:
    f.write('\n'.join(res))
