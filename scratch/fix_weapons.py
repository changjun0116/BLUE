import os
import re

count = 0
for root, _, files in os.walk('src/20-characters'):
    for file in files:
        if file.endswith('.md') and file != 'plana.md':
            path = os.path.join(root, file)
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()
            if '우산총' in content:
                # Remove it from frontmatter
                content = re.sub(r'\nweapon: 우산총\n', '\n', content)
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(content)
                count += 1
print(f"Fixed {count} files with corrupted weapons.")
