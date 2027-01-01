#!/usr/bin/env python3
"""Random operations on long names, checked on the raw disk.

The host makes a script of operations, a DOS program runs it, and QEMU logs
every write to the disk (blklogwrites). The log is then replayed:

- after each operation the disk must hold exactly the expected tree, with
  consistent FATs, no lost clusters and no orphaned name slots;
- after each single write, as if the power failed there, every file which the
  operation does not remove must still be there with its contents.

With --faults some absolute disk writes of LFN.EXE fail. The operation must
then report an error and leave the tree as it was, or succeed; only orphaned
name slots may remain. With SMARTDRV, with and without delayed writes (C+),
only the final disk and the results seen by the application are checked.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FLOPPY = Path(os.environ.get('FLOPPY_IMAGE', ROOT / 'out/floppy.img'))
LFN = Path(os.environ.get('LFN_EXE', ROOT / 'src/CMD/LFN/LFN.EXE'))
START, SECTORS = 63, 31248
MISSING = {2, 3}
DENIED, EXISTS, WRITE_ERROR = 5, 80, 29


class Volume:
    """The tree on a FAT12 or FAT16 volume, and everything wrong with it."""

    def __init__(self, disk):
        self.disk = disk
        self.base = START * 512
        word = lambda off: struct.unpack_from('<H', disk, self.base + off)[0]
        self.cluster_size = 512 * disk[self.base + 13]
        fat = self.base + 512 * word(14)
        self.fat_size = 512 * word(22)
        self.fats = [disk[fat + i * self.fat_size:fat + (i + 1) * self.fat_size] for i in range(disk[self.base + 16])]
        self.root = fat + len(self.fats) * self.fat_size
        self.root_size = 32 * word(17)
        self.data = self.root + self.root_size
        self.clusters = (SECTORS * 512 - (self.data - self.base)) // self.cluster_size
        self.wide = self.clusters >= 4085
        self.used, self.orphans, self.problems, self.tree = {}, 0, [], {}
        self.doubles = []                # problem and paths: one file with two entries
        if self.fats[0] != self.fats[1]:
            self.problems.append('the copies of the FAT differ')
        self.folder((), bytes(disk[self.root:self.data]))
        lost = [c for c in range(2, self.clusters + 2) if self.next(c) and c not in self.used]
        if lost:
            self.problems.append('%d lost clusters' % len(lost))

    def next(self, cluster):
        fat = self.fats[0]
        if self.wide:
            return fat[2 * cluster] | fat[2 * cluster + 1] << 8
        value = fat[cluster * 3 // 2] | fat[cluster * 3 // 2 + 1] << 8
        return value >> 4 if cluster & 1 else value & 0xfff

    def chain(self, cluster, owner):
        parts, seen = [], set()
        end = 0xfff8 if self.wide else 0xff8
        while cluster < end:
            if not 2 <= cluster < self.clusters + 2 or cluster in seen:
                self.problems.append('bad chain of %s' % (owner,))
                break
            seen.add(cluster)
            if self.used.setdefault(cluster, owner) != owner:
                self.doubles.append(('%s and %s share clusters' % (owner, self.used[cluster]), owner, self.used[cluster]))
            at = self.data + (cluster - 2) * self.cluster_size
            parts.append(self.disk[at:at + self.cluster_size])
            cluster = self.next(cluster)
        return b''.join(parts)

    def folder(self, where, blob):
        slots, aliases = [], set()
        for off in range(0, len(blob), 32):
            entry = blob[off:off + 32]
            if not entry[0]:
                if any(blob[off::32]):
                    self.problems.append('entries behind the end of %s' % (where,))
                break
            if entry[0] == 0xe5 or entry[11] == 15 and entry[0] & 0x40:
                self.orphans += len(slots)
                slots = []
            if entry[0] == 0xe5:
                continue
            if entry[11] == 15:
                slots.append(entry)
                continue
            raw, total = entry[:11], 0
            for byte in raw:
                total = ((total >> 1 | total << 7) + byte) & 255
            alias = raw[:8].decode('cp437').rstrip()
            if raw[8:] != b'   ':
                alias += '.' + raw[8:].decode('cp437').rstrip()
            name = alias
            if slots:
                numbers = [slot[0] & 63 for slot in slots]
                if numbers != list(range(len(slots), 0, -1)) or any(slot[13] != total for slot in slots):
                    self.orphans += len(slots)
                else:
                    text = b''.join(slot[1:11] + slot[14:26] + slot[28:32] for slot in reversed(slots))
                    name = text.decode('utf-16le', 'replace').split('\0')[0]
            slots = []
            if raw in (b'.          ', b'..         '):
                continue
            path = where + (name,)
            if raw in aliases:
                self.doubles.append(('%s twice in %s' % (alias, where), path))
            aliases.add(raw)
            first, size = struct.unpack_from('<HI', entry, 26)
            if entry[11] & 16:
                if len(where) < 8 and path not in self.tree:
                    self.tree[path] = None
                    self.folder(path, self.chain(first, path))
                continue
            contents = self.chain(first, path) if first else b''
            if bool(first) != bool(size) or first and not size <= len(contents) < size + self.cluster_size:
                self.problems.append('size of %s' % (path,))
            self.tree.setdefault(path, (bytes(contents[:size]), entry[11] & 7))
        self.orphans += len(slots)


def text(number, size):
    return (struct.pack('<H', number) * (size // 2 + 1))[:size]


def key(path):
    return tuple(part.upper() for part in path)


class Script:
    """Random operations with the tree expected after each of them."""

    def __init__(self, seed, count, faults):
        self.random = random.Random(seed)
        self.tree = {}                   # path as a tuple of names -> None or (contents, attributes)
        self.code, self.steps, self.number = b'', [], 0
        self.add('M', ('Top folder',), None)
        if faults:
            # The slots of a deleted name stay, and fit the file that DOS puts behind them.
            self.add('C', ('x long File',), None)
            self.add('D', ('x long File',), None, (1, 0))
            self.add('C', ('BD.C',), None)
            # The old long name cannot be erased, and it fits the new short name:
            # that has the same checksum as LONG(2~1.C, or it is LONG(2~1.C.
            self.add('C', ('long (2).c',), None)
            self.add('R', ('long (2).c',), ('CEEECCF.C',), (1, 0))
            self.add('R', ('long (2).c',), ('LONG(2~1.C',), (1, 0))
        for number in range(count):
            fault = None
            if faults and number % 4 == 3:
                fault = (self.random.randint(1, 4), 0)
            self.step(fault)
        if faults:                       # a disk that stays broken ends the script
            self.step((self.random.randint(1, 3), 1), 'R')
        self.code += b'Z'

    def name(self):
        r = self.random
        words = ['long', 'File', 'name', 'x', 'Report', 'caf\u00e9', 'a.b', 'data 1', 'READ', 'zz', '+', '(2)']
        kind = r.random()
        if kind < .15:
            return ''.join(r.choice('ABCDEF') for _ in range(r.randint(1, 8))) + r.choice(['', '.TXT', '.C'])
        if kind < .2:
            return ''.join(r.choice('abc de') for _ in range(r.randint(90, 180))).strip() + '.end'
        return ' '.join(r.choice(words) for _ in range(r.randint(1, 5))) + r.choice(['', '.txt', '.Html', '.c'])

    def folders(self):
        return [()] + [path for path, value in self.tree.items() if value is None]

    def place(self):
        folders = [path for path in self.folders() if len(path) < 4]
        # Most work happens in subdirectories, which can grow.
        return self.random.choice(folders + folders[1:] * 3 if len(folders) > 1 else folders)

    def step(self, fault, kind=None):
        r = self.random
        files = [path for path, value in self.tree.items() if value is not None]
        if not kind:
            grow = 6 if len(files) < 45 else 1
            kind = r.choices('CcDdRMXLT', (grow, grow / 3, 3, 1, 4, 1.2, .6, 1.5, 1))[0]
        if kind == 'R' and files:
            old = r.choice(list(self.tree))
            choice = r.random()
            if choice < .15:
                new = old[:-1] + (old[-1].swapcase().replace('\u00c9', '\u00e9'),)
            elif choice < .5 or self.tree[old] is None:
                new = old[:-1] + (self.name(),)
            else:
                new = self.place() + (self.name(),)
            if len(new) < 6:
                return self.add('R', old, new, fault)
        elif kind == 'D' and files:
            return self.add('D', r.choice(files), None, fault)
        elif kind == 'd':
            plain = [path for path in files if path[-1] == path[-1].upper() and ' ' not in path[-1] and len(path[-1]) < 9
                     and '+' not in path[-1] and path[-1].count('.') < 2]
            plain = [path for path in plain if len(path) == 1 and path[-1].isalpha()]
            if plain:
                return self.add('d', r.choice(plain), None, fault)
        elif kind == 'X' and len(self.folders()) > 2:
            return self.add('X', r.choice(self.folders()[2:]), None, fault)
        elif kind == 'M' and len(self.folders()) < 9:
            return self.add('M', self.place() + (self.name(),), None, fault)
        elif kind == 'T' and self.tree:
            return self.add('T', r.choice(list(self.tree)), None, fault)
        elif kind == 'L':
            return self.add('L', r.choice(self.folders()), None)
        elif kind == 'c':
            return self.add('c', (''.join(r.choice('GHIJ') for _ in range(5)),), None, fault)
        self.add('C', self.place() + (self.name(),), None, fault)

    def add(self, kind, path, new, fault=None):
        dos = lambda p: b'C:\\' + '\\'.join(p).encode('cp437') + b'\0'
        step = dict(kind=kind, path=path, new=new, fault=fault, value=None)
        code = (b'F' + bytes(fault) if fault else b'') + kind.encode()
        code += dos(path + ('*.*',) if kind == 'L' else path)
        if kind in 'Cc':
            self.number += 1
            size = self.random.choice([0, 1, 100, 511, 2048, 2049, 5999])
            attr = self.random.choice([0, 0, 0, 1, 2]) if kind == 'C' else 0
            code += struct.pack('<BHH', attr, self.number, size)
            step['value'] = text(self.number, size), attr
        elif kind == 'R':
            code += dos(new)
        self.code += code
        self.steps.append(step)
        self.tree = perform(self.tree, step)[1]


def perform(tree, step):
    """The results which the step may return, and the tree after success."""
    kind, after = step['kind'], dict(tree)
    present = {key(p): p for p in tree}

    def place(path):
        """Path with the parent spelled as in the tree, or None without a parent."""
        parent = present.get(key(path[:-1])) if len(path) > 1 else ()
        return None if parent is None or parent and tree[parent] is not None else parent + path[-1:]

    def too_long(path):
        return len('C:\\' + '\\'.join(path)) >= 260

    if kind == 'L':
        if too_long(step['path'] + ('*.*',)):
            return {(0, 0)}, tree
        where = present.get(key(step['path'])) if step['path'] else ()
        names = [p[-1].encode('cp437') for p in tree if where is not None and p[:-1] == where]
        return {(len(names), sum(map(sum, names)) & 0xffff)}, tree
    path = place(step['path'])
    if path is None or too_long(path) or step['new'] and too_long(step['new']):
        return MISSING, tree
    old = present.get(key(path))
    if kind in 'CcM':
        if old:
            return {DENIED if kind == 'M' else EXISTS}, tree
        after[path] = step['value']
        return {0}, after
    if old is None:
        return MISSING, tree
    if kind in 'DdX' and (tree[old] is None) != (kind == 'X'):
        return MISSING | {DENIED}, tree
    if kind in 'Dd':
        if tree[old][1] & 1:
            return {DENIED}, tree
        del after[old]
    elif kind == 'X':
        if any(len(p) > len(old) and p[:len(old)] == old for p in tree):
            return {DENIED}, tree
        del after[old]
    elif kind == 'T':
        pass                             # the date is not part of the tree
    elif kind == 'R':
        new = place(step['new'])
        if new is None:
            return MISSING, tree
        other = present.get(key(new))
        if other and other != old:
            return {DENIED}, tree
        after = {new + p[len(old):] if p[:len(old)] == old else p: value for p, value in tree.items()}
    return {0}, after


def log_entries(path):
    """The entries of a dm-log-writes log with 512-byte sectors.

    QEMU 8 fills in the header, with their number, only when the guest flushes
    the disk. So read up to the end of the file.
    """
    end = path.stat().st_size
    with open(path, 'rb') as log:
        at = 512
        while at + 32 <= end:
            log.seek(at)
            sector, length, flags, _ = struct.unpack('<QQQQ', log.read(32))
            at += 512
            data = b''
            if not flags & 4:
                log.seek(at)
                data = log.read(length * 512)
                at += length * 512
            if data:
                yield sector * 512, data


def make_disk(path, fat12):
    mbr = bytearray(512)
    mbr[446:462] = bytes((0x80, 1, 1, 0, 1 if fat12 else 6, 0, 63, 31)) + struct.pack('<II', START, SECTORS)
    mbr[510:] = b'\x55\xaa'
    with open(path, 'wb') as disk:
        disk.write(mbr)
        disk.truncate((START + SECTORS) * 512)
    subprocess.run(['mformat', '-i', '%s@@%d' % (path, START * 512), '-t', '31', '-h', '16', '-n', '63', '-H', '63',
                    '-c', '8' if fat12 else '4', '::'], check=True)
    with open(path, 'r+b') as disk:
        disk.seek(START * 512 + 3)
        disk.write(b'MSDOS4.0')


def describe(step):
    return '%s %s%s%s' % (step['kind'], '\\'.join(step['path']), ' -> ' + '\\'.join(step['new']) if step['new'] else '',
                          ' with fault %s' % (step['fault'],) if step['fault'] else '')


def differences(tree, wanted):
    lines = ['missing %s' % (p,) for p in wanted if p not in tree] + ['unexpected %s' % (p,) for p in tree if p not in wanted]
    return lines + ['changed %s' % (p,) for p in wanted if p in tree and tree[p] != wanted[p]]


def survivors(tree, step, wanted):
    """What a power failure during this step must not have destroyed."""
    contents = {value[0] for value in tree.values() if value}
    lost = []
    for path, value in step['before'].items():
        if value is None or not value[0]:
            continue
        # On the way to its new name, or back after an error, a file can be under another one.
        moving = step['kind'] == 'R' and key(path)[:len(step['path'])] == key(step['path'])
        if path in wanted and not moving:
            if tree.get(path, (None,))[0] != value[0]:
                lost.append('%s is damaged' % (path,))
        elif any(other and other[0] == value[0] for other in wanted.values()) and value[0] not in contents:
            lost.append('contents of %s are gone' % (path,))
    return lost


def run(work, seed, count, fat12, driver, faults):
    name = '%s-%s%s-%d' % ('fat12' if fat12 else 'fat16', driver or 'plain', '-faults' if faults else '', seed)
    folder = work / name
    folder.mkdir()
    disk, boot, log, console = (folder / part for part in ('disk.img', 'boot.img', 'writes.log', 'console'))
    make_disk(disk, fat12)
    state = bytearray(disk.read_bytes())
    script = Script(seed, count, faults)
    (folder / 'OPS.BIN').write_bytes(script.code)
    assert len(script.code) < 0xc000, 'the script does not fit the DOS program'
    shutil.copy(FLOPPY, boot)
    cached = driver in ('smartdrv', 'smartdrv-c+')
    before = {'share': 'SHARE', 'smartdrv': 'SMARTDRV C /Q', 'smartdrv-c+': 'SMARTDRV C+ /Q'}.get(driver, 'REM')
    lines = ['@ECHO OFF', 'CTTY AUX', before, 'LFN.EXE', 'STRESS.COM', 'SMARTDRV /C' if cached else 'REM', 'QEXIT.COM']
    (folder / 'AUTOEXEC.BAT').write_bytes('\r\n'.join(lines + ['']).encode())
    subprocess.run(['mcopy', '-o', '-i', boot, LFN, work / 'STRESS.COM', work / 'QEXIT.COM', folder / 'OPS.BIN',
                    folder / 'AUTOEXEC.BAT', '::'], check=True)
    log.touch()
    command = ['qemu-system-i386', '-display', 'none', '-monitor', 'none', '-m', '4', '-boot', 'a', '-no-reboot',
               '-drive', 'if=floppy,format=raw,file=%s' % boot,
               '-blockdev', 'driver=file,filename=%s,node-name=disk' % disk,
               '-blockdev', 'driver=file,filename=%s,node-name=log' % log,
               '-blockdev', 'driver=blklogwrites,node-name=logged,file=disk,log=log,log-sector-size=512',
               '-device', 'ide-hd,drive=logged',
               '-debugcon', 'file:%s' % console, '-serial', 'file:%s' % (folder / 'serial'),
               '-device', 'isa-debug-exit,iobase=0xf4,iosize=0x04']
    try:
        subprocess.run(command, timeout=300, stdin=subprocess.DEVNULL, capture_output=True)
    except subprocess.TimeoutExpired:
        return name, ['QEMU timed out'], 0, 0
    words = console.read_bytes()
    words = [struct.unpack_from('<HH', words, at) for at in range(0, len(words) - 3, 4)]
    errors, tree = [], {}
    if len(words) != len(script.steps):
        errors.append('%d of %d steps finished: %s' % (len(words), len(script.steps),
                                                       (folder / 'serial').read_text('cp437')[-300:]))
    wanted = []                      # the steps, with the tree before and after the result that DOS returned
    for number, (step, result) in enumerate(zip(script.steps, words)):
        allowed, after = perform(tree, step)
        step['before'], step['after'] = tree, after
        if step['kind'] != 'L':
            result = result[0]
            if step['fault'] and result == WRITE_ERROR and 0 in allowed:
                step['after'], allowed = tree, {result}
        if result not in allowed:
            errors.append('step %d, %s: result %s, expected %s' % (number, describe(step), result, allowed))
            break
        tree = step['after']
        wanted.append(step)
    if cached:
        volume = Volume(bytearray(disk.read_bytes()))
        if not errors:
            errors += volume.problems + [double[0] for double in volume.doubles] + differences(volume.tree, tree)
            errors += ['%d orphaned slots' % volume.orphans] if volume.orphans else []
        return name, errors, len(words), 0
    current, states, orphans = -1, 0, 0
    for at, data in log_entries(log):
        if at == 512:
            current = struct.unpack_from('<H', data)[0]
            state[at:at + len(data)] = data
            if 0 < current <= len(wanted):
                step = wanted[current - 1]
                volume = Volume(state)
                broken = step['fault'] and step['fault'][1]
                found = list(volume.problems)
                # Without a working disk a rename cannot be undone. The file may keep both entries.
                ends = [key(path) for path in (step['path'], step['new']) if path] if broken and step['kind'] == 'R' else []
                found += [problem for problem, *paths in volume.doubles
                          if not any(key(path)[:len(end) - 1] == end[:-1] for path in paths for end in ends)]
                if not broken:
                    found += differences(volume.tree, step['after'])
                else:
                    found += survivors(volume.tree, step, step['after'])
                # DOS itself deletes only the short entry, if a failed rename has left a long name.
                plain = step['kind'] == 'd' and step['path'] not in step['before']
                if volume.orphans > orphans and not step['fault'] and not plain:
                    found.append('%d orphaned slots' % volume.orphans)
                orphans = volume.orphans
                if found:
                    errors.append('after step %d, %s: %s' % (current - 1, describe(step), '; '.join(found[:4])))
                    break
            continue
        state[at:at + len(data)] = data
        if 0 <= current < len(wanted) and at >= START * 512:
            states += 1
            step = wanted[current]
            lost = survivors(Volume(state).tree, step, step['after'])
            if lost:
                errors.append('power failure in step %d, %s: %s' % (current, describe(step), '; '.join(lost[:3])))
                if len(errors) > 5:
                    break
    if not errors and state != disk.read_bytes():
        errors.append('the write log does not lead to the final disk')
    return name, errors, len(words), states


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--seeds', type=int, default=2, help='scripts for each configuration')
    parser.add_argument('--first', type=int, default=1, help='the first seed')
    parser.add_argument('--steps', type=int, default=250)
    parser.add_argument('-j', type=int, default=min(6, os.cpu_count() or 2))
    parser.add_argument('--only', default='', help='part of the name of a configuration')
    parser.add_argument('--keep', action='store_true')
    options = parser.parse_args()
    work = Path(tempfile.mkdtemp(prefix='lfn-stress-'))
    subprocess.run(['nasm', '-f', 'bin', ROOT / 'tests/lfn_stress.asm', '-o', work / 'STRESS.COM'], check=True)
    subprocess.run(['nasm', '-f', 'bin', ROOT / 'tests/qemu_exit.asm', '-o', work / 'QEXIT.COM'], check=True)
    jobs = [(work, seed, options.steps, fat12, driver, faults)
            for seed in range(options.first, options.first + options.seeds)
            for fat12 in (True, False)
            for driver, faults in ((None, False), (None, True), ('share', False), ('smartdrv', False),
                                   ('smartdrv-c+', False))]
    jobs = [job for job in jobs if options.only in '%s-%s%s' % ('fat12' if job[3] else 'fat16', job[4] or 'plain',
                                                                '-faults' if job[5] else '')]
    failed = 0
    with ProcessPoolExecutor(options.j) as pool:
        for name, errors, steps, states in pool.map(run, *zip(*jobs)):
            print('%s %-24s %4d steps, %5d power failures' % ('FAIL' if errors else 'PASS', name, steps, states), flush=True)
            for error in errors[:6]:
                print('    ' + error)
            failed += bool(errors)
    if options.keep or failed:
        print('files kept in', work)
    else:
        shutil.rmtree(work)
    sys.exit(bool(failed))


if __name__ == '__main__':
    main()
