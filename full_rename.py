#!/usr/bin/env python3
import os
import sys

root = r"d:\D\MyRemote-Admin-1.0-main"

# Comprehensive list of (old_text, new_text) pairs to replace
replacements = [
    # Directory paths
    ("MyRemote-Admin-1.0-main", "夜灵-AI-全球攻防"),
    # Project names
    ("MyRemote-Admin-1.0", "夜灵 AI 全球攻防"),
    ("AI Red Team", "夜灵 AI 全球攻防"),
    # Specific file references
    ("开发监控", "开发监控"),  # Keep as-is since it's a subproject name
]

count = 0
updated_files = []

for dirpath, dirnames, filenames in os.walk(root):
    for fname in filenames:
        fpath = os.path.join(dirpath, fname)
        try:
            # Read file with proper encoding
            try:
                with open(fpath, 'r', encoding='utf8') as f:
                    content = f.read()
            except UnicodeDecodeError:
                with open(fpath, 'r', encoding='gbk', errors='replace') as f:
                    content = f.read()
            
            original_content = content
            
            # Apply all replacements
            for old, new in replacements:
                content = content.replace(old, new)
            
            if content != original_content:
                with open(fpath, 'w', encoding='utf8') as f:
                    f.write(content)
                updated_files.append(fpath)
                count += 1
                print(f'Updated: {fpath}')
        except Exception as e:
            print(f'Error: {fpath}: {e}')

print(f'\nTotal files updated: {count}')
print(f'Total replacements made: {len(updated_files)}')