#!/usr/bin/env python3
"""MOUSE.COM with the PS/2 mouse and the serial mouse of QEMU."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
FLOPPY = Path(os.environ.get('FLOPPY_IMAGE') or ROOT / 'out/floppy.img')
LEFT, RIGHT, MIDDLE = 1, 2, 4
NAMES = {LEFT: 'left', RIGHT: 'right', MIDDLE: 'middle'}
UPPER = b'DEVICE=A:\\HIMEM.SYS /TESTMEM:OFF\r\nDEVICE=A:\\EMM386.EXE NOEMS\r\nDOS=HIGH,UMB\r\n'


class Machine:
    """A PC that runs the lines of a batch file; PROBE in them waits for us."""

    def __init__(self, work, lines, arguments=(), config=b'', files={}):
        self.work = work
        work.mkdir()
        image = work / 'boot.img'
        shutil.copyfile(FLOPPY, image)
        environment = dict(os.environ, MTOOLS_NO_VFAT='1', MTOOLS_SKIP_CHECK='1')
        for name, source in ('QEXIT.COM', 'qemu_exit.asm'), ('PROBE.COM', 'mouse_probe.asm'):
            subprocess.run(['nasm', '-f', 'bin', '-o', work / name, ROOT / 'tests' / source], check=True)
            subprocess.run(['mcopy', '-o', '-i', image, work / name, '::' + name], env=environment, check=True)
        text = '\r\n'.join(['@ECHO OFF', 'CTTY AUX', *lines, 'ECHO THE-END', 'QEXIT', ''])
        for name, data in ('AUTOEXEC.BAT', text.encode()), ('CONFIG.SYS', config), *files.items():
            subprocess.run(['mcopy', '-o', '-i', image, '-', '::' + name], input=data, env=environment, check=True)
        # A socket path has to be short.
        self.sockets = tempfile.TemporaryDirectory(prefix='mouse', dir='/tmp')
        listeners = []
        for name in 'serial', 'qmp':
            listener = socket.socket(socket.AF_UNIX)
            listener.bind(self.sockets.name + '/' + name)
            listener.listen(1)
            listener.settimeout(20)
            listeners.append(listener)
        self.process = subprocess.Popen(
            ['qemu-system-i386', '-display', 'none', '-monitor', 'none', '-cpu', '486', '-m', '16', '-no-reboot', '-boot', 'a',
             '-drive', 'if=floppy,format=raw,file=%s' % image,
             '-chardev', 'socket,id=com1,path=%s/serial' % self.sockets.name, '-serial', 'chardev:com1',
             '-qmp', 'unix:%s/qmp' % self.sockets.name,
             '-device', 'isa-debug-exit,iobase=0xf4,iosize=0x04', *arguments],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=open(work / 'qemu.log', 'wb'))
        self.serial, self.control = [listener.accept()[0] for listener in listeners]
        for listener in listeners:
            listener.close()
        self.serial.settimeout(20)
        self.control.settimeout(20)
        self.answers = self.control.makefile('r')
        self.answers.readline()
        self.command('qmp_capabilities')
        self.text = b''

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.process.kill()
        self.process.wait()
        self.serial.close()
        self.control.close()
        self.sockets.cleanup()

    def command(self, name, **arguments):
        self.control.sendall(json.dumps({'execute': name, 'arguments': arguments}).encode())
        while True:
            answer = json.loads(self.answers.readline())
            assert 'error' not in answer, answer
            if 'return' in answer:
                return answer['return']

    def until(self, mark):
        """The text up to mark."""
        while mark not in self.text:
            try:
                data = self.serial.recv(4096)
            except socket.timeout:
                data = b''
            assert data, 'the machine stopped: %r' % self.text[-2000:]
            self.text += data
        text, _, self.text = self.text.partition(mark)
        return text.decode('latin1').replace('\r', '')

    def take(self, count):
        while len(self.text) < count:
            data = self.serial.recv(4096)
            assert data, 'the machine stopped'
            self.text += data
        data, self.text = self.text[:count], self.text[count:]
        return data

    def probe(self):
        """Wait for the next PROBE; what was on the screen before it."""
        text = self.until(b'PROBE!')
        self.segment, self.handler, self.record, self.escape = struct.unpack('<4H', self.take(8))
        return text

    def quit(self):
        self.serial.sendall(b'Q')

    def call(self, number, ax, bx=0, cx=0, dx=0, si=0, di=0, es=0):
        registers = [value & 0xFFFF for value in (ax, bx, cx, dx, si, di, es)]
        self.serial.sendall(struct.pack('<cB7H', b'I', number, *registers))
        return struct.unpack('<7H', self.take(14))

    def mouse(self, ax, *registers, **named):
        return self.call(0x33, ax, *registers, **named)

    def memory(self, segment, offset, length):
        self.serial.sendall(struct.pack('<c3H', b'P', segment, offset, length))
        return self.take(length)

    def poke(self, segment, offset, word):
        self.serial.sendall(struct.pack('<c3H', b'W', segment, offset, word))
        assert self.take(1) == b'W'

    def port(self, address, value=0xffff):
        self.serial.sendall(struct.pack('<cHH', b'V', address, value))
        return self.take(1)[0]

    def pixels(self, x, y, fill=None):
        self.serial.sendall(struct.pack('<cBBHHB', b'G', 13 if fill is None else 12, 0, x, y, fill or 0))
        result = self.take(400) if fill is None else None
        assert self.take(1) == b'G'
        return result

    def cell(self, column, row, columns=80, page=0):
        return struct.unpack('<H', self.memory(0xB800, page + 2 * (row * columns + column), 2))[0]

    def send(self, x=0, y=0, press=None, release=None):
        events = [{'type': 'rel', 'data': {'axis': axis, 'value': value}} for axis, value in (('x', x), ('y', y)) if value]
        events += [{'type': 'btn', 'data': {'button': NAMES[button], 'down': down}}
                   for button, down in ((press, True), (release, False)) if button]
        self.command('input-send-event', events=events)

    def wait(self, read, expected):
        end = time.time() + 15
        while True:
            value = read()
            if value == expected:
                return
            assert time.time() < end, '%s instead of %s' % (value, expected)

    def status(self):
        return self.mouse(3)[1:4]

    def calls(self):
        return struct.unpack('<7H', self.memory(self.segment, self.record, 14))


def signed(value):
    return value - 0x10000 if value & 0x8000 else value


def check_hardware(machine, kind, irq):
    """Movement and buttons, the same for both kinds of mouse."""
    assert machine.mouse(0)[:2] == (0xFFFF, 3)
    assert machine.mouse(0x24)[1:3] == (0x0700, kind << 8 | irq)
    machine.wait(machine.status, (0, 320, 96))
    machine.mouse(0x0B)
    machine.send(x=40, y=32)                    # 8 mickeys for 8 pixels, 16 in Y
    machine.wait(machine.status, (0, 360, 112))
    assert machine.mouse(0x0B)[2:4] == (40, 32)
    machine.send(x=-100, y=-64)
    machine.wait(machine.status, (0, 256, 80))  # 260 in the cell at 256
    assert [signed(value) for value in machine.mouse(0x0B)[2:4]] == [-100, -64]

    held = 0
    for button in LEFT, MIDDLE, RIGHT:
        held |= button
        machine.send(press=button)
        machine.wait(machine.status, (held, 256, 80))
    machine.send(x=8)
    machine.wait(machine.status, (7, 264, 80))
    for button in LEFT, MIDDLE, RIGHT:
        held &= ~button
        machine.send(release=button)
        machine.wait(machine.status, (held, 264, 80))
    for number in range(3):
        assert machine.mouse(5, number)[:4] == (0, 1, 256, 80), number
        assert machine.mouse(6, number)[:4] == (0, 1, 264, 80), number
        assert machine.mouse(5, number)[1] == 0, number

    machine.poke(machine.segment, machine.record, 0)
    machine.mouse(0x0C, cx=0x7F, dx=machine.handler, es=machine.segment)
    machine.mouse(0x0B)
    machine.send(x=16)
    machine.wait(lambda: machine.calls()[:6], (1, 1, 0, 280, 80, 16))
    for count, (arguments, event, buttons) in enumerate((
            ({'press': LEFT}, 2, 1), ({'release': LEFT}, 4, 0), ({'press': RIGHT}, 8, 2), ({'release': RIGHT}, 16, 0),
            ({'press': MIDDLE}, 32, 4), ({'release': MIDDLE}, 64, 0)), 2):
        machine.send(**arguments)
        machine.wait(lambda: machine.calls()[:5], (count, event, buttons, 280, 80))
    old = machine.mouse(0x14, cx=4, dx=machine.handler, es=machine.segment)
    assert (old[2], old[3], old[6]) == (0x7F, machine.handler, machine.segment), old
    machine.send(x=16, press=LEFT)              # only the release is wanted
    machine.wait(machine.status, (1, 296, 80))
    assert machine.calls()[0] == 7
    machine.send(release=LEFT)
    machine.wait(lambda: machine.calls()[:2], (8, 4))
    machine.mouse(0)
    machine.send(press=LEFT)
    machine.send(release=LEFT)
    machine.wait(lambda: machine.mouse(6, 0)[1], 1)
    assert machine.calls()[0] == 8, 'reset must forget the handler'
    if kind == 2:                               # the BIOS needs its PS/2 handler to return
        machine.mouse(0x0C, cx=1, dx=machine.escape, es=machine.segment)
        machine.send(x=8)
        machine.wait(lambda: machine.calls()[0], 9)
        machine.mouse(0)
        machine.mouse(0x0C, cx=1, dx=machine.handler, es=machine.segment)
        machine.send(x=8)
        machine.wait(lambda: machine.calls()[0], 10)
        machine.mouse(0)


    # Off and on. A serial mouse must not say again what it is.
    machine.mouse(0)
    machine.mouse(0x1F)
    machine.send(x=40)
    time.sleep(0.3)
    assert machine.status() == (0, 320, 96), 'off'
    assert machine.mouse(0x20)[0] == 0x20
    time.sleep(0.3)
    assert machine.status() == (0, 320, 96), 'on'
    machine.send(x=40)
    machine.wait(machine.status, (0, 360, 96))


def check_cursor_lifetime(m):
    # Both hardware drivers must move the shape and erase it on disable.
    m.call(0x10, 0x13)
    m.mouse(0)
    m.mouse(4, cx=0, dx=0)
    m.mouse(1)
    assert m.memory(0xa000, 641, 1) == b'\xff'
    m.send(x=40)
    m.wait(m.status, (0, 40, 0))
    assert m.memory(0xa000, 641, 1) == b'\0'
    assert m.memory(0xa000, 661, 1) == b'\xff'
    m.mouse(0x1f)
    assert m.memory(0xa000, 661, 1) == b'\0'
    m.mouse(0x20)
    m.call(0x10, 3)
    m.mouse(0)


def check_cursor_state(m):
    for mode, colour in ((4, 3), (0x12, 15), (0x13, 255)):
        m.call(0x10, mode)
        m.mouse(0)
        m.mouse(4, cx=0, dx=0)
        m.mouse(1)
        # Replacing a visible shape must copy both masks. The probe's
        # storage is reused immediately after calling function 09h.
        for i in range(32):
            m.poke(m.segment, 0x1000+2*i, 0 if i < 16 else 0xffff)
        m.mouse(9, -1, -1, 0x1000, es=m.segment)
        m.poke(m.segment, 0x1020, 0)
        m.mouse(0x16, dx=0, es=0x7000)
        m.mouse(0)
        m.mouse(0x17, dx=0, es=0x7000)
        assert m.pixels(0, 0)[20:23] == bytes([0, colour, colour])
        m.mouse(0x10, cx=0, dx=0, si=8, di=8)
        assert m.pixels(0, 0) == bytes(400)
        m.mouse(1)
        # Change only a single colour bit under the cursor.
        m.call(0x10, 0x0c00 | (colour >> 1), cx=2, dx=1)
        m.mouse(2)
        expected = bytearray(400)
        expected[22] = colour >> 1
        assert m.pixels(0, 0) == expected, mode
        m.mouse(2)
        m.mouse(1)
        assert m.pixels(0, 0) == expected
        m.mouse(1)
        m.call(0x10, 3)
        m.mouse(2)
        assert m.cell(0, 0) == 0x0720


def check_registers(m, shadow=False):
    port = m.port
    m.call(0x10, 0x12)
    m.mouse(0)
    # Use non-BIOS settings including write mode 2, read mode 1 and XOR.
    registers = [(0x3c4, 2, 5), (0x3ce, 1, 3), (0x3ce, 3, 0x1b),
                 (0x3ce, 4, 2), (0x3ce, 5, 10), (0x3ce, 8, 0xa5)]
    for address, index, value in registers:
        port(address, index)
        if shadow:
            m.call(0x10, 0xf100, bx=(value << 8) | index, dx=8 if address == 0x3c4 else 16)
        else:
            assert port(address+1, value) == value
    port(0x3c4, 1)
    port(0x3ce, 7)
    m.mouse(1)
    m.mouse(4, cx=91, dx=65)
    m.mouse(2)
    if not shadow:
        assert (port(0x3c4), port(0x3ce)) == (1, 7)
    for address, index, value in registers:
        port(address, index)
        assert port(address+1) == value, (address, index)
    m.call(0x10, 3)


def check_graphics(m, mode, width, height, colour):
    m.call(0x10, mode)
    m.mouse(0)
    scale = 640 // width
    # Deliberately asymmetric masks exercise all four operations and bit order.
    masks = [(0xCCCC, 0x5555 ^ (1 << row)) for row in range(16)]
    screen_rows, cursor_rows = zip(*masks)
    for i, word in enumerate(screen_rows + cursor_rows):
        m.poke(m.segment, 0x1000 + 2*i, word)
    for x, y, hx, hy in [(37, 39, 3, 2), (0, 0, 7, 9), (width-1, 0, 4, 5),
                         (0, height-1, 5, 6), (width-1, height-1, 7, 8), (31, 31, -2, -2)]:
        u, v = x-hx, y-hy
        a, b = max(0, min(u-2, width-20)), max(0, min(v-2, height-20))
        m.mouse(9, hx, hy, 0x1000, es=m.segment)
        m.mouse(4, cx=x*scale, dx=y)
        m.pixels(a, b, fill=colour & 127)
        before = m.pixels(a, b)
        expected = bytearray(before)
        for i, old in enumerate(before):
            col, row = a + i%20 - u, b + i//20 - v
            if 0 <= col < 16 and 0 <= row < 16:
                screen, cursor = masks[row]
                bit = 0x8000 >> col
                expected[i] = (old if screen & bit else 0) ^ (colour if cursor & bit else 0)
        m.mouse(1)
        actual = m.pixels(a, b)
        if actual != expected:
            i = next(i for i, c in enumerate(actual) if c != expected[i])
            raise AssertionError((mode, x, y, i, actual[i], expected[i]))
        m.mouse(4, cx=(x+1)*scale, dx=y+1)
        m.mouse(2)
        assert m.pixels(a, b) == before, (mode, x, y, 'restore')
    m.mouse(0)
    m.call(0x10, 3)


def check_alternates(m):
    m.mouse(0)
    addr = dict(es=m.segment, dx=m.handler)
    original, = struct.unpack('<H', m.memory(0x40, 0x17, 2))
    assert m.mouse(0x18, cx=1, **addr)[0] == 0xffff
    for mask in (0x21, 0x41, 0x81):
        assert m.mouse(0x18, cx=mask, **addr)[0] == 0x18
        assert m.mouse(0x19, cx=mask)[1:4] == (m.segment, mask, m.handler)
    assert m.mouse(0x18, cx=0x61, **addr)[0] == 0xffff
    m.mouse(0x0c, cx=1, **addr)
    m.poke(m.segment, m.record, 0)
    for count, (flags, mask) in enumerate(((1, 33), (2, 33), (4, 65), (8, 129), (6, 1)), 1):
        m.poke(0x40, 0x17, (original & 0xfff0) | flags)
        m.send(x=8)
        m.wait(lambda: m.calls()[:2], (count, mask))
    m.poke(0x40, 0x17, original)
    assert m.mouse(0x18, cx=0x22, **addr)[0] == 0x18
    assert m.mouse(0x19, cx=0x21)[2] == 0
    assert m.mouse(0x18, cx=0x22)[0] == 0x18
    assert m.mouse(0x19, cx=0x22)[2] == 0
    assert m.mouse(0x18, **addr)[0] == 0x18
    m.mouse(0)
    assert m.mouse(0x19, cx=0x81)[2] == 0


def check_functions(machine):
    """What does not depend on the kind of mouse."""
    # Limits
    machine.mouse(0)
    machine.mouse(7, cx=200, dx=100)            # in the wrong order
    machine.mouse(8, cx=40, dx=80)
    assert machine.status() == (0, 200, 80)
    for x, y, place in (-127, -127, (96, 40)), (127, 127, (200, 80)):
        for _ in range(3):
            machine.send(x=x, y=y)
        machine.wait(machine.status, (0, *place))
    machine.mouse(4, cx=0, dx=0)
    assert machine.status() == (0, 96, 40)
    machine.mouse(0x0F, cx=16, dx=32)           # half the speed
    machine.send(x=32, y=32)
    machine.wait(machine.status, (0, 112, 48))

    machine.mouse(0)                            # as wide as numbers allow
    for number in 7, 8:
        machine.mouse(number, cx=0x8000, dx=0x7FFF)
    for x, y, place in (0x7FF8, 0x7FF8, (0x7FF8, 0x7FF8)), (0x8001, 0x8001, (0x8000, 0x8000)):
        machine.mouse(4, cx=x, dx=y)
        machine.mouse(0x0B)
        step = 64 if x < 0x8000 else -64
        machine.send(x=step, y=step)
        machine.wait(lambda: signed(machine.mouse(0x0B)[2]), step)
        assert machine.status() == (0, *place)

    # The cursor: a cell with other colours, and the cell itself when it leaves
    machine.call(0x10, 3)
    machine.mouse(0)
    machine.poke(0xB800, 2 * (80 * 12 + 40), 0x1741)
    machine.poke(0xB800, 2 * (80 * 12 + 41), 0x1742)
    machine.mouse(1)
    assert machine.cell(40, 12) == 0x6041
    machine.send(x=8)
    machine.wait(lambda: machine.cell(41, 12), 0x6042)
    assert machine.cell(40, 12) == 0x1741
    machine.mouse(2)
    machine.mouse(2)
    machine.mouse(1)
    assert machine.cell(41, 12) == 0x1742, 'hidden twice, shown once'
    machine.mouse(0x0A, 0, 0xFF00, 0x0058)      # an X, as VC does for its arrows
    machine.mouse(1)
    assert machine.cell(41, 12) == 0x1758
    machine.mouse(1)
    machine.mouse(2)
    assert machine.cell(41, 12) == 0x1742, 'showing twice counts once'
    machine.mouse(1)
    machine.poke(0xB800, 2 * (80 * 12 + 41), 0x1E43)
    machine.mouse(2)
    assert machine.cell(41, 12) == 0x1E43, 'text written over the cursor must stay'

    machine.mouse(0x0A, 0, 0xFFFF, 0x7700)
    machine.mouse(1)
    machine.mouse(0x10, cx=320, dx=90, si=340, di=100)
    assert machine.cell(41, 12) == 0x1E43, 'the cursor is in the excluded rectangle'
    machine.mouse(4, cx=0, dx=0)
    assert machine.cell(0, 0) == 0x7020
    machine.mouse(1)
    machine.mouse(4, cx=328, dx=96)
    assert machine.cell(41, 12) == 0x6943, 'function 1 ends the exclusion'

    # Save, change and restore
    size = machine.mouse(0x15)[1]
    assert 0 < size < 1024, size
    machine.mouse(0x16, dx=0, es=0x7000)
    machine.mouse(0)
    assert machine.cell(41, 12) == 0x1E43
    machine.mouse(0x17, dx=0, es=0x7000)
    assert machine.status() == (0, 328, 96) and machine.cell(41, 12) == 0x6943

    # A video mode clears the screen; the cursor must not put back old text.
    machine.call(0x10, 3)
    machine.mouse(2)
    assert machine.cell(41, 12) == 0x0720
    for mode, columns, place, limit in (1, 40, (320, 96), (639, 199)), (3, 80, (320, 96), (639, 199)):
        machine.call(0x10, mode)
        machine.mouse(0)
        assert machine.mouse(0x26)[2:4] == limit
        machine.mouse(1)
        assert machine.cell(place[0] * columns // 640, 12, columns) == 0x7020, mode
        machine.mouse(2)
    machine.call(0x10, 0x1112)                  # 50 rows
    machine.mouse(0)
    assert machine.status() == (0, 320, 200) and machine.mouse(0x26)[2:4] == (639, 399)
    machine.mouse(1)
    assert machine.cell(40, 25) == 0x7020
    machine.call(0x10, 3)

    # Another page of the screen
    machine.mouse(0)
    machine.mouse(0x1D, 1)
    assert machine.mouse(0x1E)[1] == 1
    machine.mouse(1)
    assert (machine.cell(40, 12), machine.cell(40, 12, page=0x1000)) == (0x0720, 0x7020)
    machine.mouse(0)

    check_cursor_state(machine)
    check_registers(machine)
    # SeaBIOS pixel services ignore BH on some adapters. Read plane 0
    # directly and verify the cursor never touches the other page.
    machine.call(0x10, 0x0d)
    machine.mouse(0)
    machine.mouse(4, cx=0, dx=0)
    machine.mouse(0x1d, 1)
    machine.mouse(1)
    assert machine.memory(0xa000, 80, 1) == b'\0'
    assert machine.memory(0xa000, 0x2000+80, 1) == b'@'
    machine.mouse(0x1d, 0)
    assert machine.memory(0xa000, 80, 1) == b'@'
    assert machine.memory(0xa000, 0x2000+80, 1) == b'\0'
    machine.mouse(2)
    for mode, height in ((0x0d, 200), (0x0e, 200), (0x0f, 350),
                         (0x10, 350), (0x11, 480), (0x12, 480)):
        check_graphics(machine, mode, 320 if mode == 0x0d else 640, height, 15)
    check_graphics(machine, 0x13, 320, 200, 255)
    for mode in (4, 5, 6):
        check_graphics(machine, mode, 640 if mode == 6 else 320, 200, 1 if mode == 6 else 3)

    # Graphics: positions in pixels and a hidden cursor leaves the picture alone
    for mode, limit, place in (0x12, (639, 479), (321, 240)), (0x13, (639, 199), (320, 100)), (6, (639, 199), (321, 100)):
        machine.call(0x10, mode)
        machine.mouse(0)
        assert machine.mouse(0x26)[2:4] == limit, mode
        machine.mouse(1)
        machine.send(x=1)
        machine.wait(lambda: machine.mouse(0x0B)[2], 1)
        assert machine.status() == (0, *place), mode
        machine.mouse(2)
        segment = 0xB800 if mode == 6 else 0xA000
        assert machine.memory(segment, 0, 0x4000) == bytes(0x4000), mode
    machine.call(0x10, 3)

    # Programs with a cursor of their own may set the mode last, and never show ours.
    machine.mouse(0)
    machine.call(0x10, 0x12)
    machine.send(x=1)
    machine.wait(machine.status, (0, 321, 100))
    machine.call(0x10, 3)
    assert machine.status() == (0, 320, 96)

    # The limits follow the screen, unless a program has set others.
    machine.call(0x10, 0x12)
    machine.mouse(4, cx=639, dx=479)
    assert machine.status() == (0, 639, 479)
    machine.call(0x10, 3)
    assert machine.status() == (0, 632, 192)
    machine.mouse(7, cx=80, dx=160)
    machine.mouse(8, cx=40, dx=80)
    machine.call(0x10, 0x12)
    machine.mouse(4, cx=639, dx=479)
    assert machine.status() == (0, 160, 80)
    machine.call(0x10, 3)

    # Sensitivity, language, and the reset by software
    machine.mouse(0x1A, 30, 40, 50)
    assert machine.mouse(0x1B)[1:4] == (30, 40, 50)
    machine.call(0x10, 0x12)
    machine.mouse(0)
    machine.mouse(0x1a, 25, 100, 65535)
    machine.send(x=21, y=12)
    machine.wait(machine.status, (0, 330, 252))
    machine.send(x=1)
    machine.wait(machine.status, (0, 331, 252))
    assert machine.mouse(0x0b)[2:4] == (22, 12)
    machine.mouse(0)
    machine.mouse(0x13, dx=1)
    machine.send(x=-21, y=-8)
    machine.wait(machine.status, (0, 278, 232))
    assert tuple(map(signed, machine.mouse(0x0b)[2:4])) == (-21, -8)
    machine.call(0x10, 3)
    assert machine.mouse(0x23)[1] == 0
    assert machine.mouse(0x21)[:2] == (0xFFFF, 3) and machine.status() == (0, 320, 96)
    registers = (0x0055, 1, 2, 3, 4, 5, 6)
    assert machine.mouse(*registers[:6], es=6) == registers, 'an unknown function changes nothing'


def vectors(machine, *numbers):
    return [machine.memory(0, 4 * number, 4) for number in numbers]


def session(work, name, options, arguments, found, kind, irq, functions):
    lines = ['MEM /C > A.TXT', 'PROBE', 'ECHO 1', 'MOUSE' + options, 'IF ERRORLEVEL 1 ECHO FAILED', 'PROBE', 'ECHO 2', 'MOUSE', 'IF ERRORLEVEL 1 ECHO SECOND-REFUSED', 'PROBE',
             'ECHO 3', 'MOUSE OFF', 'IF ERRORLEVEL 1 ECHO FAILED', 'PROBE', 'MEM /C > B.TXT', 'ECHO 4',
             'MOUSE off', 'IF ERRORLEVEL 1 ECHO OFF-REFUSED', 'FC A.TXT B.TXT', 'PROBE', 'LH MOUSE' + options, 'PROBE', 'MEM /C', 'MOUSE OFF']
    numbers = 0x10, 0x19, 0x33, 0x0B, 0x0C
    with Machine(work / name, lines, arguments, UPPER) as machine:
        machine.probe()
        before = vectors(machine, *numbers)
        machine.quit()
        text = machine.probe()
        assert found in text and 'FAILED' not in text, text
        check_hardware(machine, kind, irq)
        check_cursor_lifetime(machine)
        check_alternates(machine)
        if functions:
            check_functions(machine)
        machine.quit()
        text = machine.probe()
        assert 'already installed' in text and 'SECOND-REFUSED' in text, text
        machine.mouse(0x0B)
        machine.send(x=8)                       # and it still works
        machine.wait(lambda: machine.mouse(0x0B)[2], 8)
        machine.quit()
        text = machine.probe()
        assert 'Mouse driver removed' in text and 'FAILED' not in text, text
        assert vectors(machine, *numbers) == before
        machine.send(x=8, press=LEFT)           # nobody listens, nothing breaks
        machine.send(release=LEFT)
        machine.quit()
        text = machine.probe()
        assert 'not installed' in text and 'OFF-REFUSED' in text, text
        assert 'no differences' in text.lower(), text
        machine.quit()
        assert found in machine.probe()
        machine.wait(lambda: machine.mouse(0)[:2], (0xFFFF, 3))
        machine.send(x=40)
        machine.wait(machine.status, (0, 360, 96))
        machine.quit()
        text = machine.until(b'THE-END')
        line = re.search(r'^ *MOUSE +(.*)$', text, re.M)
        assert line, text
        total, conventional, upper = [int(size) for size in line[1].split()]
        assert total <= 6144, total
        assert conventional == 0 and upper == total, 'LH did not use upper memory: ' + text
        assert 'Mouse driver removed' in text, text
    return '%s: movement, buttons, event handler, second copy, removal, upper memory (%s bytes)' % (name, total)


def reboot(work, name, command, arguments):
    """INT 19h loads DOS again and leaves the memory and most vectors alone."""
    lines = ['IF EXIST AGAIN.TAG GOTO AGAIN', 'PROBE', command, 'ECHO 1 > AGAIN.TAG', 'PROBE', 'BOOT19', ':AGAIN', 'PROBE', command]
    with Machine(work / name, lines + ['PROBE'], arguments, UPPER, {'BOOT19.COM': b'\xcd\x19'}) as machine:
        machine.probe()
        video = vectors(machine, 0x10)
        machine.quit()
        machine.probe()
        machine.quit()
        machine.probe()
        assert vectors(machine, 0x10) == video, 'INT 10h still leads to the old driver'
        assert machine.call(0x33, 0x4D4F, 0x5553)[1] != 0x5355, 'the old driver still answers'
        machine.send(x=8, press=LEFT)
        machine.send(release=LEFT)
        machine.quit()
        text = machine.probe()
        assert 'installed for a' in text, text
        machine.send(x=40)
        machine.wait(machine.status, (0, 360, 96))
    return name + ': works again after INT 19h'


# A resident program that says it is a mouse driver.
OTHER = """org 100h
mov dx, driver
mov ax, 2533h
int 21h
mov dx, 20h
mov ax, 3100h
int 21h
driver: or ax, ax
jnz .done
dec ax
.done: iret
"""


# The BIOS starts the PS/2 mouse but reports an error.
BAD_START = """org 100h
mov ax, 3515h
int 21h
mov [old], bx
mov [old + 2], es
mov dx, service
mov ax, 2515h
int 21h
mov dx, 20h
mov ax, 3100h
int 21h
service: cmp ax, 0C200h
jne .pass
cmp bh, 1
jne .pass
pushf
call far [cs:old]
mov ah, 4
stc
retf 2
.pass: jmp far [cs:old]
old: dd 0
"""


# Advertise an EGA instead of a VGA. EGA.SYS still handles the RIL
# calls and QEMU lets the probe inspect the actual hardware afterwards.
EGA_BIOS = """org 100h
mov ax, 3510h
int 21h
mov [old], bx
mov [old+2], es
mov dx, service
mov ax, 2510h
int 21h
mov dx, 20h
mov ax, 3100h
int 21h
service:
cmp ax, 1A00h
je .done
cmp ah, 12h
jne .pass
cmp bl, 10h
jne .pass
mov bx, 3
.done: iret
.pass: jmp far [cs:old]
old: dd 0
"""


def ega_shadow(work):
    (work / 'ega.asm').write_text(EGA_BIOS)
    subprocess.run(['nasm', '-f', 'bin', '-o', work / 'ega.com', work / 'ega.asm'], check=True)
    with Machine(work / 'shadow', ['MASKVGA', 'MOUSE /Z', 'PROBE'],
                 config=b'DEVICE=A:\\EGA.SYS\r\n',
                 files={'MASKVGA.COM': (work / 'ega.com').read_bytes()}) as m:
        assert 'installed for a PS/2 mouse' in m.probe()
        assert m.call(0x2f, 0xbc00)[1] == 0x5456
        check_registers(m, shadow=True)
        check_graphics(m, 0x10, 640, 350, 15)
        m.quit()
        m.until(b'THE-END')
    return 'EGA.SYS register shadow and planar cursor'


def wheel(work):
    lines = ['PROBE', 'MOUSE /Z /WHEEL /SCROLL:ARROWS /LINES:2', 'PROBE',
             'MOUSE /SCROLL:PAGE /LINES:1', 'MOUSE /STATUS', 'PROBE', 'MOUSE OFF', 'PROBE']
    with Machine(work / 'wheel', lines) as m:
        def spin(direction):
            m.command('input-send-event', events=[
                {'type': 'btn', 'data': {'button': 'wheel-' + direction, 'down': down}}
                for down in (True, False)])
        m.probe()
        old = vectors(m, 0x74, 0x33)
        m.quit()
        assert 'installed' in m.probe()
        spin('up')
        for _ in range(2):
            assert m.call(0x16, 0)[0] == 0x4800
        m.quit()
        assert 'Scroll: page    Lines: 1' in m.probe()
        spin('down')
        assert m.call(0x16, 0)[0] == 0x5100
        assert m.mouse(0x11)[:3] == (0x574d, 0, 1)
        m.mouse(0x0c, cx=0x80, dx=m.handler, es=m.segment)
        spin('down')
        m.wait(lambda: m.calls()[:3], (1, 128, 256))
        assert m.mouse(3)[1] == 256
        assert m.mouse(3)[1] == 0
        spin('up')
        m.wait(lambda: m.calls()[0], 2)
        assert m.mouse(5, -1)[1:4] == (65535, 320, 96)
        assert m.mouse(6, -1)[1] == 0
        m.send(x=24, press=LEFT)
        m.wait(m.status, (LEFT, 344, 96))
        m.quit()
        assert 'removed' in m.probe()
        assert vectors(m, 0x74, 0x33) == old
        m.quit()
        m.until(b'THE-END')
    return 'wheel negotiation, key translation, native API and IRQ restoration'


def placement(work):
    lines = ['PROBE', 'MOUSE /Z', 'MOUSE /STATUS', 'PROBE', 'MOUSE OFF',
             'MOUSE /E /Z', 'MOUSE /STATUS', 'PROBE', 'MOUSE OFF']
    with Machine(work / 'placement', lines, config=UPPER) as m:
        m.probe()
        def strategy():
            return m.call(0x21, 0x5800)[0], m.call(0x21, 0x5802)[0] & 255
        before = strategy()
        for where in ('upper', 'conventional'):
            m.quit()
            text = m.probe()
            assert 'bytes ' + where in text, text
            assert strategy() == before
        m.quit()
        m.until(b'THE-END')
    return 'automatic UMB placement, conventional override and allocation policy'


def diagnostics(work):
    lines = ['MOUSE /Z /S75', 'PROBE', 'MOUSE /TEST', 'PROBE', 'MOUSE OFF']
    with Machine(work / 'diagnostics', lines) as m:
        def screen(raw=False):
            path = m.work.resolve() / 'screen.bin'
            m.command('human-monitor-command', **{'command-line': f'pmemsave 0xb8000 4000 "{path}"'})
            cells = path.read_bytes()
            return cells if raw else cells[::2]

        def key(code):
            m.command('send-key', keys=[{'type': 'qcode', 'data': code}])

        m.probe()
        m.poke(0xb800, 324, 0x4f41)
        m.mouse(4, cx=120, dx=40)
        before = screen(raw=True)
        m.quit()
        m.wait(lambda: b'MOUSE diagnostics' in screen(), True)
        m.send(x=16, press=LEFT)
        m.wait(lambda: b'Held: 1' in screen(), True)
        m.send(release=LEFT)
        m.wait(lambda: b'Releases  L / R / M    1' in screen(), True)
        key('f1')
        m.wait(lambda: b'Move the pointer' in screen(), True)
        key('f2')
        m.wait(lambda: b'Releases  L / R / M    0' in screen(), True)
        key('esc')
        m.probe()
        assert screen(raw=True) == before
        assert m.status() == (0, 120, 40)
        m.quit()
        m.until(b'THE-END')
    return 'interactive diagnostics, keyboard controls, screen and state restoration'


def settings(work):
    lines = ['MOUSE /Z /Q /S75 /V25 /P2 /L', 'PROBE', 'MOUSE /P3 /RIGHT /H50',
             'MOUSE /STATUS', 'MOUSE /S10 /P4', 'PROBE', 'MOUSE /RESET', 'MOUSE /STATUS', 'PROBE', 'MOUSE OFF']
    with Machine(work / 'settings', lines) as m:
        assert 'installed' not in m.probe()
        assert m.mouse(0x1b)[1:3] == (75, 25)
        m.send(x=32, press=LEFT)
        m.wait(m.status, (RIGHT, 416, 96))
        m.quit()
        text = m.probe()
        assert '50/25  Profile: 3  Right-handed' in text and 'Invalid parameter' in text, text
        assert m.status() == (LEFT, 416, 96)
        m.send(x=16, release=LEFT)
        m.wait(m.status, (0, 464, 96))
        assert m.mouse(5, 0)[1] == 0  # no phantom press on remapping
        m.quit()
        assert '75/25  Profile: 2  Left-handed' in m.probe()
        m.quit()
        m.until(b'THE-END')
    return 'runtime settings, acceleration, button swap and reset'


def wheel_fallback(work):
    # Simulate a device that remains a standard mouse after the rate sequence.
    source = BAD_START.split('service:')[0] + """service: cmp ax, 0C204h
jne .pass
xor bx, bx
xor ah, ah
clc
retf 2
.pass: jmp far [cs:old]
old: dd 0
"""
    (work / 'basic.asm').write_text(source)
    subprocess.run(['nasm', '-f', 'bin', '-o', work / 'basic.com', work / 'basic.asm'], check=True)
    lines = ['BASIC', 'PROBE', 'MOUSE /Z /WHEEL', 'MOUSE /STATUS', 'PROBE', 'MOUSE OFF']
    with Machine(work / 'basic', lines, files={'BASIC.COM': (work / 'basic.com').read_bytes()}) as m:
        m.probe()
        before = vectors(m, 0x74)
        m.quit()
        assert 'Wheel: off' in m.probe()
        assert vectors(m, 0x74) == before
        m.send(x=16, press=LEFT)
        m.wait(m.status, (LEFT, 336, 96))
        m.quit()
        m.until(b'THE-END')
    return 'standard PS/2 fallback after wheel negotiation'


def bad_start(work):
    (work / 'bad.asm').write_text(BAD_START)
    subprocess.run(['nasm', '-f', 'bin', '-o', work / 'bad.com', work / 'bad.asm'], check=True)
    lines = ['BAD', 'PROBE', 'MOUSE /Z', 'PROBE']
    with Machine(work / 'bad', lines, files={'BAD.COM': (work / 'bad.com').read_bytes()}) as machine:
        machine.probe()
        machine.quit()
        text = machine.probe()
        assert 'No mouse found' in text, text
        segment, = struct.unpack('<H', machine.memory(0x40, 0x0E, 2))
        handler = machine.memory(segment, 0x22, 4)   # in the extended data of the BIOS
        assert handler == bytes(4), 'the BIOS still calls %s' % handler.hex()
        machine.send(x=8, press=LEFT)
        machine.send(release=LEFT)
        machine.quit()
        machine.until(b'THE-END')
    return 'a PS/2 mouse that does not start is let go'


def other_driver(work):
    (work / 'other.asm').write_text(OTHER)
    subprocess.run(['nasm', '-f', 'bin', '-o', work / 'other.com', work / 'other.asm'], check=True)
    lines = ['OTHER', 'PROBE', 'MOUSE', 'IF ERRORLEVEL 1 ECHO REFUSED', 'PROBE']
    with Machine(work / 'other', lines, files={'OTHER.COM': (work / 'other.com').read_bytes()}) as machine:
        machine.probe()
        before = vectors(machine, 0x10, 0x19, 0x33)
        machine.quit()
        text = machine.probe()
        assert 'Another mouse driver' in text and 'REFUSED' in text, text
        assert vectors(machine, 0x10, 0x19, 0x33) == before
    return 'another mouse driver is left alone'


def mouseman(work):
    args = ('-serial', 'null', '-serial', 'null', '-chardev', 'msmouse,id=logi',
            '-device', 'isa-serial,index=3,irq=3,chardev=logi')
    with Machine(work / 'mouseman', ['MOUSE /C4 /LOGI', 'MOUSE /STATUS', 'PROBE', 'MOUSE OFF'], args) as m:
        assert 'COM4 IRQ3 MouseMan' in m.probe()
        check_hardware(m, 2, 3)
        m.quit()
        assert 'removed' in m.until(b'THE-END')
    return 'MouseMan three-button extension on COM4'


def check_hercules(m):
    # Map VGA plane 0 onto each monochrome page. Exercise physical
    # addresses for all four scanline banks, including the final row.
    for bios, segment, window in ((6, 0xb000, 9), (5, 0xb800, 13)):
        m.call(0x10, 0x12)
        m.port(0x3ce, 6)
        m.port(0x3cf, window)
        m.poke(0x40, 0x49, bios | 0x5000)
        m.mouse(0)
        assert m.mouse(0x26)[2:4] == (719, 347)
        m.mouse(4, cx=718, dx=342)
        m.mouse(1)
        for y in range(344, 348):
            offset = (y % 4) * 8192 + (y // 4) * 90 + 89
            assert m.memory(segment, offset, 1) == b'\x01', (bios, y)
        m.mouse(2)
        assert m.memory(segment, offset, 1) == b'\x00'
    m.call(0x10, 3)


def check_blinking(m):
    def cursor():
        values = []
        for register in (10, 11, 14, 15):
            m.port(0x3d4, register)
            values.append(m.port(0x3d5))
        return values
    m.call(0x10, 3)
    m.call(0x10, 0x0200, dx=0x0307)
    m.mouse(0)
    old = cursor()
    m.mouse(10, 1, 5, 7)
    m.mouse(1)
    assert cursor() == [5, 7, 3, 232], cursor()
    m.mouse(2)
    assert cursor() == old, (cursor(), old)
    m.mouse(0)
    m.call(0x10, 0x1112)
    assert m.mouse(0x26)[3] == 399
    # Model a 350-line EGA BIOS with the same 8-pixel font.
    m.poke(0x40, 0x84, 0x082a)
    m.mouse(0)
    assert m.mouse(0x26)[3] == 343
    m.mouse(4, cx=639, dx=399)
    assert m.status() == (0, 632, 336)
    m.call(0x10, 3)


def extended_video(work):
    with Machine(work / 'extended', ['MOUSE /Z /VESA /HERC /WHEEL', 'MOUSE /STATUS', 'PROBE', 'MOUSE OFF']) as m:
        text = m.probe()
        check_hercules(m)
        check_blinking(m)
        size = int(re.search(r'Resident: (\d+)', text)[1])
        assert size <= 8192, size
        for mode, width, height in ((0x101, 640, 480), (0x103, 800, 600), (0x105, 1024, 768)):
            assert m.call(0x10, 0x4f02, bx=mode)[0] == 0x4f
            m.mouse(0)
            limit = m.mouse(0x26)[2:4]
            assert limit == (width-1, height-1), (mode, limit)
            # Straddle the first 64K window boundary. Start in a different
            # bank so a missing bank restore cannot go unnoticed.
            y, x = divmod(65536, width)
            x, y = (x-8, y) if x else (0, y-1)
            m.mouse(4, cx=x, dx=y)
            def bank(n):
                assert m.call(0x10, 0x4f05, dx=n)[0] == 0x4f
            bank(2)
            m.mouse(1)
            assert m.call(0x10, 0x4f05, bx=0x100)[3] == 2
            offset = (y+2)*width + x+1
            bank(offset >> 16)
            assert m.memory(0xa000, offset & 65535, 1) == b'\xff', mode
            m.mouse(2)
            assert m.memory(0xa000, offset & 65535, 1) == b'\0'
            m.mouse(4, cx=width-2, dx=height-3)
            m.mouse(1)
            bank((width*height-1) >> 16)
            assert m.memory(0xa000, (width*height-1) & 65535, 1) == b'\xff'
            m.mouse(2)
        m.call(0x10, 3)
        m.mouse(0)
        assert m.mouse(0x26)[2:4] == (639, 199)
        m.quit()
        assert 'removed' in m.until(b'THE-END')
    return 'banked VBE 101h/103h/105h and extended footprint (%d bytes)' % size


def systems_mouse(work):
    with tempfile.TemporaryDirectory(dir='/tmp') as tmp, socket.socket(socket.AF_UNIX) as listener:
        path = tmp + '/com3'
        listener.bind(path)
        listener.listen(1)
        listener.settimeout(10)
        args = ('-serial', 'null', '-chardev', 'socket,id=ms,path=' + path,
                '-device', 'isa-serial,index=2,irq=5,chardev=ms')
        lines = ['PROBE', 'MOUSE /C3 /IRQ5 /MSC', 'PROBE', 'MOUSE OFF', 'PROBE']
        with Machine(work / 'systems', lines, args) as m, listener.accept()[0] as port:
            m.probe()
            old = vectors(m, 13)
            m.quit()
            text = m.probe()
            assert 'installed for a serial mouse' in text, text
            assert m.mouse(0x24)[2] == 0x0205
            port.sendall(bytes([0x12, 0x83, 4]))
            time.sleep(.2)
            port.sendall(bytes([0x83, 4, 250, 12, 246]))
            m.wait(m.status, (LEFT, 336, 104))
            port.sendall(bytes([0x84, 0, 0, 0, 0]))
            m.wait(m.status, (RIGHT | MIDDLE, 336, 104))
            m.quit()
            assert 'removed' in m.probe()
            assert vectors(m, 13) == old
            m.quit()
            m.until(b'THE-END')
    return 'Mouse Systems packets and resynchronization on COM3 IRQ5'


def noisy_mouse(work):
    """A mouse that sends other bytes before its M."""
    path = tempfile.mkdtemp(prefix='mouse', dir='/tmp')
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(path + '/com2')
    listener.listen(1)
    listener.settimeout(20)
    done = threading.Event()

    def talk():
        line = listener.accept()[0]
        while not done.wait(.05):
            try:
                line.sendall(b'\0\0\0\0\0M3')
            except OSError:
                break
        line.close()

    thread = threading.Thread(target=talk)
    thread.start()
    try:
        with Machine(work / 'noisy', ['MOUSE /C2'], ('-chardev', 'socket,id=com2,path=%s/com2' % path, '-serial', 'chardev:com2')) as machine:
            text = machine.until(b'THE-END')
    finally:
        done.set()
        thread.join()
        listener.close()
        shutil.rmtree(path)
    assert 'installed for a serial mouse' in text, text
    return 'noisy serial mouse'


def no_mouse(work):
    """Without a mouse nothing stays resident, and COM1 works as before."""
    bad = ['MOUSE /X', 'MOUSE /C5', 'MOUSE /IRQ2', 'MOUSE /Z /MSC', 'MOUSE /C1X', 'MOUSE ON', 'MOUSE OFFX', 'MOUSE /C', 'MOUSE OF']
    lines = ['MODE COM1:9600,N,8,1 > NUL', 'PROBE', 'MOUSE /Z', 'IF ERRORLEVEL 1 ECHO REFUSED', 'MOUSE /c1/z ', 'IF ERRORLEVEL 1 ECHO REFUSED', 'MOUSE', 'IF ERRORLEVEL 1 ECHO REFUSED', 'PROBE', 'ECHO BAD']
    for command in bad:
        lines += [command, 'IF ERRORLEVEL 1 ECHO REFUSED']
    lines += ['PROBE', 'MOUSE /?', 'IF ERRORLEVEL 1 ECHO FAILED']
    with Machine(work / 'none', lines, ('-machine', 'pc,i8042=off')) as machine:
        machine.probe()
        before = vectors(machine, 0x10, 0x33, 0x0B, 0x0C)
        machine.quit()
        text = machine.probe()
        assert text.count('No mouse found') == text.count('REFUSED') == 3, text
        assert vectors(machine, 0x10, 0x33, 0x0B, 0x0C) == before
        machine.quit()
        text = machine.probe()
        assert text.count('Invalid parameter') == text.count('REFUSED') == len(bad), text
        machine.quit()
        text = machine.until(b'THE-END')
        assert 'MOUSE [/Z' in text and 'FAILED' not in text, text
    return 'no mouse, wrong parameters and help'


def main():
    if not FLOPPY.exists():
        raise SystemExit('ERROR: %s not found; run make deploy first' % FLOPPY)
    com2 = '-chardev', 'msmouse,id=com2', '-serial', 'chardev:com2'
    with tempfile.TemporaryDirectory(prefix='mouse.', dir=ROOT / 'out') as work, ThreadPoolExecutor() as pool:
        work = Path(work)
        jobs = [pool.submit(session, work, 'PS2', '', (), 'installed for a PS/2 mouse', 4, 0, True),
                pool.submit(session, work, 'COM2', ' /C2', com2, 'installed for a serial mouse', 2, 3, False),
                pool.submit(session, work, 'COM2 found by itself', '', (*com2, '-machine', 'pc,i8042=off'), 'installed for a serial mouse', 2, 3, False),
                pool.submit(reboot, work, 'PS2 reboot', 'LH MOUSE', ()),
                pool.submit(reboot, work, 'COM2 reboot', 'MOUSE /C2', com2),
                pool.submit(extended_video, work),
                pool.submit(diagnostics, work),
                pool.submit(wheel_fallback, work),
                pool.submit(mouseman, work),
                pool.submit(systems_mouse, work),
                pool.submit(noisy_mouse, work),
                pool.submit(other_driver, work),
                pool.submit(wheel, work),
                pool.submit(placement, work),
                pool.submit(settings, work),
                pool.submit(bad_start, work),
                pool.submit(ega_shadow, work),
                pool.submit(no_mouse, work)]
        failures = [job.exception() for job in jobs if job.exception()]
        for job in jobs:
            if not job.exception():
                print('  PASS: ' + job.result())
        for failure in failures:
            print('  FAIL: %s' % failure)
        if failures:
            raise failures[0]


if __name__ == '__main__':
    main()
