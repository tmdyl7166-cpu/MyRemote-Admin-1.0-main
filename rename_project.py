import os

root = r"d:\D\MyRemote-Admin-1.0-main"
# Comprehensive renaming from MyRemote-Admin-1.0 to 夜灵 AI 全球攻防
# This covers both the short name and the full directory name

replacements = [
    # (old_text, new_text, file_skip_pattern)
    ("MyRemote-Admin-1.0-main", "夜灵-AI-全球攻防", None),
    ("MyRemote-Admin-1.0", "夜灵 AI 全球攻防", None),
    ("AI Red Team", "夜灵 AI 全球攻防", None),
    ("MyRemote-Admin", "夜灵 AI 全球攻防", None),
]

count = 0
for dirpath, dirnames, filenames in os.walk(root):
    # Also rename directories
    new_dirnames = []
    for dname in dirnames:
        new_dname = dname
        for old, new, _ in replacements:
            new_dname = new_dname.replace(old, new)
        if new_dname != dname:
            old_path = os.path.join(dirpath, dname)
            new_path = os.path.join(dirpath, new_dname)
            if not os.path.exists(new_path):
                os.rename(old_path, new_path)
                print(f'Renamed directory: {old_path} -> {new_path}')
                count += 1
        new_dirnames.append(new_dname if new_dname != dname else dname)
    # Update dirnames in-place to avoid re-walking renamed dirs
    dirnames[:] = new_dirnames
    
    for fname in filenames:
        fpath = os.path.join(dirpath, fname)
        try:
            with open(fpath, 'r', encoding='utf8') as f:
                content = f.read()
            new_content = content
            for old, new, _ in replacements:
                new_content = new_content.replace(old, new)
            if new_content != content:
                with open(fpath, 'w', encoding='utf8') as f:
                    f.write(new_content)
                print(f'Updated: {fpath}')
                count += 1
        except Exception as e:
            print(f'Error: {fpath}: {e}')

# Also rename the root directory if it exists
import shutil
root_new = root.replace("MyRemote-Admin-1.0-main", "夜灵-AI-全球攻防")
if os.path.exists(root) and not os.path.exists(root_new):
    shutil.move(root, root_new)
    print(f'Renamed root: {root} -> {root_new}')
    count += 1

print(f'\nTotal changes: {count}')