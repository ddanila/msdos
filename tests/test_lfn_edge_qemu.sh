#!/bin/bash
# Edge cases of LFN.EXE on a FAT16 disk: attributes, devices, wildcards, full
# directories, JOIN, code pages, critical errors and leaked find handles.
set -euo pipefail
export LC_ALL=C TZ=UTC
unset MTOOLS_NO_VFAT
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
nasm -f bin tests/lfn_edge_probe.asm -o "$work/EDGE.COM"

make_disk() {
    python3 - "$1" <<'PY'
import struct, sys
mbr = bytearray(512)
mbr[446:462] = bytes((0x80, 1, 1, 0, 6, 0, 63, 31)) + struct.pack('<II', 63, 31248)
mbr[510:] = b'\x55\xaa'
with open(sys.argv[1], 'wb') as f:
    f.write(mbr)
    f.truncate((63 + 31248) * 512)
PY
    local data=$1@@32256
    mformat -i "$data" -t 31 -h 16 -n 63 -H 63 -c 4 ::
    printf MSDOS4.0 | dd of="$1" bs=1 seek=32259 conv=notrunc status=none
    mmd -i "$data" ::WORK ::WORK/WILD ::SUB ::DATA
    printf x > "$work/x"
    mcopy -i "$data" "$work/x" '::WORK/Foreign @ name.txt'
    mcopy -i "$data" "$work/x" ::SUB/GONE.TXT
    mcopy -i "$data" "$work/x" '::SUB/Long report name.txt'
    mdel -i "$data" ::SUB/GONE.TXT
    python3 - "$1" <<'PY'
# Put a Hiragana letter in one name, and leave one free slot in the root.
import struct, sys
from pathlib import Path
path = Path(sys.argv[1])
disk = bytearray(path.read_bytes())
at = disk.index('Forei'.encode('utf-16le'))
index = disk.index('@'.encode('utf-16le'), at, at + 32)
disk[index:index + 2] = '\u3042'.encode('utf-16le')
boot = 63 * 512
word = lambda off: struct.unpack_from('<H', disk, boot + off)[0]
root = boot + 512 * (word(14) + disk[boot + 16] * word(22))
free = [off for off in range(root, root + 32 * word(17), 32) if disk[off] in (0, 0xe5)]
for off in free[:-1]:
    disk[off:off + 32] = ('F%07dTMP ' % ((off - root) // 32)).encode() + bytes(20)
path.write_bytes(disk)
PY
}

# boot NAME DRIVES... with the lines of AUTOEXEC.BAT on standard input
boot() {
    local name=$1 img=$work/$1.img status=0
    shift
    cp "${FLOPPY_IMAGE:-out/floppy.img}" "$img"
    mcopy -o -i "$img" "${LFN_EXE:-src/CMD/LFN/LFN.EXE}" "$work/EDGE.COM" ::
    if [[ $name == second ]]; then
        printf 'COUNTRY=047,865,A:\\COUNTRY.SYS\r\nLASTDRIVE=E\r\n' |
            mcopy -o -i "$img" - ::CONFIG.SYS
    elif [[ $name == single ]]; then
        printf 'COUNTRY=001,850,A:\\COUNTRY.SYS\r\n' | mcopy -o -i "$img" - ::CONFIG.SYS
    fi
    sed 's/$/\r/' | mcopy -o -i "$img" - ::AUTOEXEC.BAT
    timeout 60 qemu-system-i386 -display none -m 4 -boot a \
        -drive if=floppy,index=0,format=raw,file="$img",cache=writethrough "$@" \
        -drive "if=ide,format=raw,file=$work/$name.disk,cache=writethrough" \
        -serial stdio -no-reboot -device isa-debug-exit,iobase=0xf4,iosize=0x04 \
        </dev/null >"$work/$name.log" 2>&1 || status=$?
    [[ $status == 3 ]] || echo "boot $name: QEMU ended with status $status"
}

make_disk "$work/first.disk"
cp "$work/first.disk" "$work/second.disk"
cp "$work/first.disk" "$work/single.disk"
mformat -C -i "$work/b.img" -f 1440 ::
printf x | mcopy -i "$work/b.img" - ::FILE.TXT

# B: has no disk here. The larger environment moves the PSP of the program
# after a leak that only the check for dead owners can find.
boot first -monitor none -drive if=floppy,index=1 <<'BAT' &
@ECHO OFF
CTTY AUX
LFN.EXE
EDGE main
EDGE leak
EDGE handles
EDGE not_ready
EDGE abort
SET PAD=0123456789012345678901234567890123456789012345678901234567890123456789
EDGE handles
EDGE xit
BAT
boot second -monitor none -drive "if=floppy,index=1,format=raw,file=$work/b.img" <<'BAT' &
@ECHO OFF
CTTY AUX
LFN.EXE
EDGE codepage
EDGE unflushed
JOIN B: C:\DATA
EDGE join
EDGE xit
BAT
# With one floppy drive DOS asks for the disk of B:, which is the same here.
boot single -monitor "unix:$work/keys,server,nowait" <<'BAT' &
@ECHO OFF
CTTY AUX
LFN.EXE
EDGE dotless
EDGE b
EDGE xit
BAT
python3 - "$work/keys" <<'PY' &
import socket, sys, time
for _ in range(100):
    try:
        monitor = socket.socket(socket.AF_UNIX)
        monitor.connect(sys.argv[1])
        break
    except OSError:
        time.sleep(.1)
try:
    for _ in range(150):
        monitor.sendall(b'sendkey ret\n')
        time.sleep(.3)
except OSError:
    pass                            # QEMU has finished
PY
wait
tr -d '\r' < "$work/first.log"
tr -d '\r' < "$work/second.log"
tr -d '\r' < "$work/single.log"

result=0
expect() {
    local count
    count=$(cat "$work"/*.log | tr -d '\r' | grep -cx "$1 OK" || true)
    if [[ $count != "$2" ]]; then
        echo "FAIL: $1 passed $count of $2 times" >&2
        result=1
    fi
}
for name in readonly readonly_empty foreign letter_case own_alias devices \
    not_a_device wildcards trailing_dot all_attributes delete_while_listing \
    failed_move open_file dates stale_handle device_path dotless unflushed unflushed_search not_ready page join_find join_open phantom; do
    expect "$name" 1
done
expect handles 2
python3 - "$work/first.disk" <<'PY' || result=1
# No live name slot may be left without the short entry it belongs to.
import struct, sys
from pathlib import Path
disk = Path(sys.argv[1]).read_bytes()[63 * 512:]
word = lambda off: struct.unpack_from('<H', disk, off)[0]
fat = 512 * word(14)
root = fat + 512 * disk[16] * word(22)
data = root + 32 * word(17)
size = 512 * disk[13]
bad = 0


def check(where, blob):
    global bad
    chain, folders = [], []
    for off in range(0, len(blob), 32):
        entry = blob[off:off + 32]
        if not entry[0]:
            break
        if entry[0] == 0xe5:
            if chain:
                bad += 1
                print('orphaned name slots in', where)
            chain = []
        elif entry[11] == 15:
            chain.append(entry)
        else:
            total = 0
            for byte in entry[:11]:
                total = ((total >> 1 | total << 7) + byte) & 255
            if any(slot[13] != total for slot in chain) or \
                    [slot[0] & 63 for slot in chain] != list(range(len(chain), 0, -1)):
                bad += 1
                print('broken name in', where, 'before', entry[:11])
            chain = []
            if entry[11] & 16 and entry[0] != ord('.'):
                folders.append((entry[:11], struct.unpack_from('<H', entry, 26)[0]))
    for name, cluster in folders:
        blob = b''
        while 2 <= cluster < 0xfff8:
            start = data + (cluster - 2) * size
            blob += disk[start:start + size]
            cluster = word(fat + 2 * cluster)
        check(where + name.decode('ascii').strip() + '\\', blob)


check('\\', disk[root:data])
sys.exit(bool(bad))
PY
[[ $result == 0 ]] && echo "PASS: LFN edge cases"
exit $result
