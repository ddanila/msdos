#!/usr/bin/env python3
"""Every test file runs in `make test`, or is listed in run-by-hand.txt."""

import pathlib
import sys

from suite import suite

TESTS = pathlib.Path(__file__).resolve().parent
run = {script.split('/')[1] for script in suite()}
by_hand = {line for line in (TESTS / 'run-by-hand.txt').read_text().splitlines() if line and not line.startswith('#')}
files = {path.name for path in TESTS.glob('test_*') if path.suffix in ('.sh', '.py')}
problems = ['%s: add it to a group of tests in the Makefile' % name for name in sorted(files - run - by_hand)]
problems += ['%s: it is in run-by-hand.txt, but `make test` runs it' % name for name in sorted(by_hand & run)]
problems += ['%s: it is in run-by-hand.txt, but does not exist' % name for name in sorted(by_hand - files)]
if problems:
    sys.exit('\n'.join(problems))
print('PASS: `make test` runs %d test files; %d are run by hand' % (len(files & run), len(by_hand)))
