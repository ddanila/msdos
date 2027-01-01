#!/usr/bin/env python3
"""MEM /PAGE: pause after each screen, as MEM of MS-DOS 6.22 does."""
import os
from pathlib import Path
import re
import select
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
FLOPPY = Path(os.environ.get('FLOPPY_IMAGE') or ROOT / 'out/floppy.img')
PROMPT = 'Press any key to continue . . .'
# The BIOS keeps the number of the last row of the screen at 0040:0084.
ROWS = 'org 100h\nmov ax, 40h\nmov ds, ax\nmov byte [84h], %d\nret\n'
SWITCHES = ('', '/C', '/D', '/F', '/M COMMAND', '/M:COMMAND', '/PROGRAM')
PAGED = ('/P', '/C /P', '/D /PAGE', '/p /f', '/M COMMAND /P', '/M:COMMAND/page', '/PROGRAM /P')

# (name, command, key for the pauses, rows)
CASES = [('plain%d' % i, 'MEM ' + switch, None, 24) for i, switch in enumerate(SWITCHES)]
CASES += [('rows%d_%d' % (rows, i), 'MEM ' + switch, b' ', rows) for rows in (24, 9, 49) for i, switch in enumerate(PAGED)]
CASES += [
    ('joined', 'MEM /C/P', b' ', 9),
    ('function_key', 'MEM /C /P', b'\0H', 9),
    ('file', 'MEM /D /P > PAGED.TXT', None, 9),
    ('file_text', 'TYPE PAGED.TXT', None, 9),
    ('nul', 'MEM /D /P > NUL', None, 9),
    ('twice', 'MEM /P /P', None, 24),
    ('longer', 'MEM /PX', None, 24),
    ('help', 'MEM /P /?', None, 24),
    ('ctrl_c', 'MEM /D /P', b'\3', 9),    # the last one: it may end the batch file
]


def run(work):
    image = work / 'boot.img'
    shutil.copyfile(FLOPPY, image)
    environment = dict(os.environ, MTOOLS_NO_VFAT='1', MTOOLS_SKIP_CHECK='1')

    def put(name, data):
        subprocess.run(['mcopy', '-o', '-i', image, '-', '::' + name], input=data, env=environment, check=True)

    def assemble(name, source):
        subprocess.run(['nasm', '-f', 'bin', '-o', work / name, source], check=True)
        put(name, (work / name).read_bytes())

    assemble('QEXIT.COM', ROOT / 'tests/qemu_exit.asm')
    assemble('STATE.COM', ROOT / 'tests/loadhigh_state.asm')
    for rows in sorted({case[3] for case in CASES}):
        (work / 'rows.asm').write_text(ROWS % rows)
        assemble('ROWS%d.COM' % rows, work / 'rows.asm')
    put('CONFIG.SYS', b'DEVICE=A:\\HIMEM.SYS /TESTMEM:OFF\r\nDEVICE=A:\\EMM386.EXE NOEMS\r\nDOS=HIGH,UMB\r\n')
    lines = ['@ECHO OFF', 'CTTY AUX']
    for name, command, _, rows in CASES:
        lines += ['ROWS%d' % rows, 'ECHO BEGIN=' + name, command, 'IF ERRORLEVEL 1 ECHO FAILED', 'STATE', 'ECHO END=' + name]
    put('AUTOEXEC.BAT', '\r\n'.join(lines + ['QEXIT', '']).encode())

    machine = subprocess.Popen(
        ['qemu-system-i386', '-display', 'none', '-monitor', 'none', '-cpu', '486', '-m', '16', '-no-reboot', '-boot', 'a',
         '-drive', 'if=floppy,format=raw,file=%s' % image, '-serial', 'stdio',
         '-device', 'isa-debug-exit,iobase=0xf4,iosize=0x04'],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    keys = {name: key for name, _, key, _ in CASES}
    output, answered, end = '', 0, time.time() + 150
    try:
        while time.time() < end:
            if not select.select([machine.stdout], [], [], 1)[0]:
                continue
            data = os.read(machine.stdout.fileno(), 4096)
            if not data:
                break
            output += data.decode('latin1')
            while True:
                found = re.search(re.escape(PROMPT) + r'|Terminate batch job \(Y/N\)\?', output[answered:])
                if not found:
                    break
                case = re.findall(r'BEGIN=(\w+)', output[:answered + found.end()])[-1]
                answered += found.end()
                key = b'N\r' if found[0].startswith('Term') else keys[case]
                if key is None:
                    raise AssertionError('%s must not pause:\n%s' % (case, output[-1500:]))
                machine.stdin.write(key)
                machine.stdin.flush()
    finally:
        machine.kill()
        machine.wait()
    return output.replace('\r', '')


def main():
    if not FLOPPY.exists():
        raise SystemExit('ERROR: %s not found; run make deploy first' % FLOPPY)
    with tempfile.TemporaryDirectory(prefix='mem-page.', dir=ROOT / 'out') as work:
        output = run(Path(work))
    result, state = {}, {}
    for name, *_ in CASES:
        found = re.search(r'BEGIN=%s\n(.*?)(PARENT_STRATEGY.*?)END=%s\n' % (name, name), output, re.S)
        assert found, '%s did not finish:\n%s' % (name, output[-2500:])
        result[name], state[name] = found[1], found[2]
    assert state['plain0'] and set(state.values()) == {state['plain0']}, 'memory state changed: %s' % state

    pauses = 0
    for name, _, key, rows in CASES:
        if not name.startswith('rows'):
            continue
        plain = result['plain' + name.split('_')[1]]
        pages = result[name].split(PROMPT + '\n')
        pauses += len(pages) - 1
        assert ''.join(pages) == plain, '%s:\n%s\ninstead of:\n%s' % (name, result[name], plain)
        assert all(page.count('\n') == rows for page in pages[:-1]), (name, [page.count('\n') for page in pages])
        assert 0 < pages[-1].count('\n') <= rows, (name, [page.count('\n') for page in pages])
    assert pauses > 10, pauses
    print('  PASS: /P and /PAGE pause after each screen, of 25, 10 and 50 rows, and change nothing else')

    for name in 'joined', 'function_key':
        assert result[name] == result['rows9_1'], result[name]
    print('  PASS: /C/P is accepted, and a function key continues by one page')
    assert result['file'] == result['nul'] == '', (result['file'], result['nul'])
    assert result['file_text'] == result['plain2'], result['file_text']
    print('  PASS: output to a file or to NUL does not wait for a key')
    for name in 'twice', 'longer':
        assert 'Invalid switch' in result[name] and 'FAILED' in result[name], result[name]
    assert '/PAGE' in result['help'] and 'FAILED' not in result['help'], result['help']
    print('  PASS: a second /P and longer words are rejected')
    assert result['ctrl_c'].count(PROMPT) == 1 and 'Largest' not in result['ctrl_c'], result['ctrl_c']
    print('  PASS: Ctrl-C at a pause ends MEM and leaves the UMB link as it was')


if __name__ == '__main__':
    main()
