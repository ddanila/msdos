#!/usr/bin/env python3
"""Find checks in the shell tests that cannot fail.

Under set -e, bash never stops at a failed `! command`, and bash 3.2 (macOS)
does not stop at a failed `[[ ]]` or `(( ))` either. Such a line needs
`|| exit 1`, unless it is the last one and so gives the script its status.
"""

import pathlib
import re
import sys

CHECK = re.compile(r'\s*(! |\[\[ .*\]\]\s*$|\(\( .*\)\)\s*$)')
found = []
for path in sorted(pathlib.Path(__file__).parent.glob('*.sh')):
    text = path.read_text(encoding='utf-8', errors='replace').rstrip()
    if not re.search(r'^set -\w*e', text, re.M):
        continue                # it counts its failures itself
    lines = text.split('\n')
    for number, line in enumerate(lines[:-1], 1):
        part = lines[number - 2].endswith(('&&', '||', '\\')) if number > 1 else False
        if CHECK.match(line) and not part and not re.search(r'&&|\|\||\\$', re.sub(r'\[\[ .*\]\]', '', line)):
            found.append('%s:%d: %s' % (path.name, number, line.strip()))
if found:
    print('\n'.join(found))
    sys.exit('These checks are ignored when they fail; add `|| exit 1`')
print('PASS: no shell test has a check that cannot fail')
