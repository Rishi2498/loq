#!/usr/bin/env python
"""Step 2: Instrument reviewer completion"""

import sys
sys.path.insert(0, r'C:\Users\rishikesh\loqai\backend')

with open(r'C:\Users\rishikesh\loqai\backend\agents\reviewer_agent.py') as f:
    lines = f.readlines()

print("=== reviewer_agent.py - reviewer execute method status/fix logic ===")
# Find the lines with needs_fix logic
for i, line in enumerate(lines, 1):
    if 'needs_fix' in line or 'fix_strategy' in line or 'review_completed' in line or 'fix_required' in line or 'state.status' in line:
        print(f'{i}: {line.rstrip()}')

print()
print("=== Key lines around needs_fix assignment ===")
# Print lines 488-510
for i in range(487, 515):
    if i < len(lines):
        print(f'{i}: {lines[i-1]}', end='')