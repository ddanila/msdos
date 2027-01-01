#!/usr/bin/env python3
"""Compare the environment of the first COMMAND.COM with that of MS-DOS 6.22."""

from concurrent.futures import ThreadPoolExecutor
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
FLOPPY = pathlib.Path(os.environ.get('FLOPPY_IMAGE', ROOT / 'out/floppy.img'))
BOOT = 'A:\\COMMAND.COM'
OTHER = 'A:\\SUB\\COMMAND.COM'
LARGE = ['V%d=%s' % (number, 'x' * 90) for number in range(10)]


def defaults(comspec=BOOT):
    return ['PATH=', 'PROMPT=$P$G', 'COMSPEC=' + comspec]


# name, CONFIG.SYS, commands, what they print
CASES = (
    ('no SET', [], ['SET'], defaults()),
    ('SET', ['SET FOO=1'], ['SET'], ['FOO=1'] + defaults()),
    ('SET, shell in high memory',
     ['DEVICE=A:\\HIMEM.SYS', 'DEVICE=A:\\EMM386.EXE NOEMS', 'DOS=HIGH,UMB', 'SET FOO=1'],
     ['SET'], ['FOO=1'] + defaults()),
    ('SHELL without a directory', ['SET FOO=1', 'SHELL=%s /E:512 /P' % BOOT],
     ['SET'], ['FOO=1'] + defaults()),
    ('SHELL with a directory', ['SET FOO=1', 'SET PATH=C:\\DOS', 'SHELL=%s A:\\SUB /E:800 /P' % OTHER],
     ['SET'], ['FOO=1', 'PATH=C:\\DOS', 'PROMPT=$P$G', 'COMSPEC=' + OTHER]),
    ('a directory replaces COMSPEC', ['SET COMSPEC=' + OTHER, 'SET FOO=1', 'SHELL=%s A:\\ /P' % BOOT],
     ['SET'], ['FOO=1'] + defaults()),
    ('everything set', ['SET COMSPEC=' + OTHER, 'SET PATH=C:\\DOS', 'SET PROMPT=HI'],
     ['SET'], ['COMSPEC=' + OTHER, 'PATH=C:\\DOS', 'PROMPT=HI']),
    ('boot menu', ['[menu]', 'menuitem=one,First', 'menudefault=one,0', '[one]', 'SET Foo=Bar'],
     ['SET'], ['CONFIG=one', 'FOO=Bar'] + defaults()),
    ('large environment', ['SET ' + line for line in LARGE] + ['SHELL=%s A:\\ /P' % BOOT],
     ['SET'], LARGE + defaults()),
    # 6.22 has room for this one; CONFIG.SYS gets 1024 bytes here.
    ('a value that does not fit', ['SET PATH=C:\\DOS'] + ['SET ' + line for line in LARGE] +
     ['SET PATH=C:\\' + 'Y' * 90, 'SET LAST=1'], ['SET'],
     ['PATH=C:\\DOS'] + LARGE + ['LAST=1', 'PROMPT=$P$G', 'COMSPEC=' + BOOT]),
    ('secondary shells', ['SET FOO=1'],
     ['A:\\COMMAND /C SET', 'A:\\COMMAND A:\\SUB /C SET', 'SET COMSPEC=', 'A:\\COMMAND /C SET'],
     ['FOO=1'] + defaults() + ['PATH=', 'COMSPEC=' + OTHER] + ['FOO=1', 'PATH=', 'PROMPT=$P$G']),
)


def run(work, number):
    name, config, commands, expected = CASES[number]
    image = work / ('%d.img' % number)
    shutil.copy(FLOPPY, image)

    def put(target, data):
        subprocess.run(['mcopy', '-o', '-i', image, '-', '::' + target], input=data, check=True)

    shell = subprocess.run(['mcopy', '-i', image, '::COMMAND.COM', '-'],
                           stdout=subprocess.PIPE, check=True).stdout
    subprocess.run(['mmd', '-i', image, '::SUB'], check=True)
    put('SUB/COMMAND.COM', shell)
    put('QEXIT.COM', (work / 'qexit.com').read_bytes())
    put('CONFIG.SYS', ''.join(line + '\r\n' for line in config).encode())
    put('AUTOEXEC.BAT', ''.join(line + '\r\n' for line in
                                ['@ECHO OFF', 'CTTY AUX'] + commands + ['QEXIT.COM']).encode())
    try:
        output = subprocess.run(
            ['qemu-system-i386', '-display', 'none', '-m', '8', '-boot', 'a', '-serial', 'stdio',
             '-drive', 'if=floppy,index=0,format=raw,file=%s' % image,
             '-device', 'isa-debug-exit,iobase=0xf4,iosize=0x04'],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=60).stdout
    except subprocess.TimeoutExpired as error:
        return name, ['timeout'] + [repr(error.stdout)], expected
    lines = output.decode('ascii', 'replace').split('\r\n')
    return name, [line.strip() for line in lines if line.strip()], expected


def main():
    failed = 0
    with tempfile.TemporaryDirectory() as directory:
        work = pathlib.Path(directory)
        subprocess.run(['nasm', '-f', 'bin', '-o', work / 'qexit.com', ROOT / 'tests/qemu_exit.asm'],
                       check=True)
        with ThreadPoolExecutor(4) as pool:
            for name, result, expected in pool.map(lambda n: run(work, n), range(len(CASES))):
                if result == expected:
                    print('  PASS:', name)
                else:
                    failed += 1
                    print('  FAIL: %s\n    expected %s\n    got      %s' % (name, expected, result))
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
