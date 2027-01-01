"""Which tests `make test` runs."""

import os
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEST = r'/?(tests/\w+\.(?:sh|py))\b'


def suite():
    """The scripts that `make test` starts, as 'tests/name'; CI runs the same ones in groups."""
    environment = {name: value for name, value in os.environ.items() if name not in ('MAKEFLAGS', 'MFLAGS', 'MAKELEVEL')}
    plan = subprocess.run(['make', '-n', 'test'], cwd=str(ROOT), env=environment, check=True,
                          stdout=subprocess.PIPE, universal_newlines=True).stdout
    scripts = set(re.findall(TEST, plan))
    # A shell test may start others.
    for script in sorted(scripts):
        if script.endswith('.sh'):
            scripts |= set(re.findall(r'^\s*(?:bash|python3) \S*' + TEST, (ROOT / script).read_text(encoding='utf-8', errors='replace'), re.M))
    return scripts
