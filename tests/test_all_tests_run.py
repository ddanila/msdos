#!/usr/bin/env python3
"""Every test file runs in `make test`, or is listed in run-by-hand.txt."""

import os
import pathlib
import re
import subprocess
import sys

TESTS = pathlib.Path(__file__).parent
environment = {name: value for name, value in os.environ.items() if name not in ('MAKEFLAGS', 'MFLAGS', 'MAKELEVEL')}
plan = subprocess.run([os.environ.get('MAKE', 'make'), '-n', 'test'], cwd=TESTS.parent, env=environment, check=True,
                      stdout=subprocess.PIPE, universal_newlines=True).stdout
run = set(re.findall(r'\btests/(test_\w+\.(?:sh|py))\b', plan))
# A shell test may start others.
for name in sorted(run):
    if name.endswith('.sh'):
        run |= set(re.findall(r'/tests/(test_\w+\.(?:sh|py))\b', (TESTS / name).read_text(encoding='utf-8', errors='replace')))
by_hand = {line.strip() for line in (TESTS / 'run-by-hand.txt').read_text().splitlines() if line.strip() and not line.startswith('#')}
files = {path.name for path in TESTS.glob('test_*') if path.suffix in ('.sh', '.py')}
problems = ['%s: add it to a group of tests in the Makefile' % name for name in sorted(files - run - by_hand)]
problems += ['%s: it is in run-by-hand.txt, but `make test` runs it' % name for name in sorted(by_hand & run)]
problems += ['%s: it is in run-by-hand.txt, but does not exist' % name for name in sorted(by_hand - files)]
if problems:
    sys.exit('\n'.join(problems))
print('PASS: `make test` runs %d test files; %d are run by hand' % (len(files & run), len(by_hand)))
