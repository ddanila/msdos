#!/bin/bash
# Cross-check the DOS INT 21h view against independent mtools reads.
set -euo pipefail
export LC_ALL=C TZ=UTC
unset MTOOLS_NO_VFAT
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
img=$work/boot.img
disk=$work/fat16.img
nasm -f bin tests/lfn_probe.asm -o "$work/PROBE.COM"
for drive in A C; do
    cp "${FLOPPY_IMAGE:-out/floppy.img}" "$img"
    mcopy -o -i "$img" src/CMD/LFN/LFN.EXE "$work/PROBE.COM" ::
    data=$img
    extra=()
    if [[ $drive == C ]]; then
        # One FAT16 primary partition, starting after the MBR track.
        python3 - "$disk" <<'PY'
import struct, sys
mbr = bytearray(512)
mbr[446:462] = bytes((0x80, 1, 1, 0, 6, 0, 63, 31)) + struct.pack('<II', 63, 31248)
mbr[510:] = b'\x55\xaa'
with open(sys.argv[1], 'wb') as f:
    f.write(mbr)
    f.truncate((63 + 31248) * 512)
PY
        data=$disk@@32256
        mformat -i "$data" -t 31 -h 16 -n 63 -H 63 -c 4 ::
        printf MSDOS4.0 | dd of="$disk" bs=1 seek=32259 conv=notrunc status=none
        extra=(-drive "if=ide,format=raw,file=$disk,cache=writethrough")
    fi
    printf fixture > "$work/host.txt"
    touch -t 200001010000 "$work/host.txt"
    mcopy -m -i "$data" "$work/host.txt" '::Host generated long name.txt'
    if [[ $drive == C ]]; then
        printf 'alias' | mcopy -i "$data" - '::Damaged chain.txt'
        python3 - "$disk" <<'PY'
# Break the checksum. Leave only four free slots in the fixed-size root,
# enough for the new directory and one short entry but no second chain.
import struct, sys
from pathlib import Path
path = Path(sys.argv[1])
disk = bytearray(path.read_bytes())
boot = 63 * 512
word = lambda off: struct.unpack_from('<H', disk, boot + off)[0]
root = boot + 512 * (word(14) + disk[boot + 16] * word(22))
end = root + 32 * word(17)
alias = disk.index(b'DAMAGE~1TXT', root, end)
disk[alias - 32 + 13] ^= 1
for off in range(alias + 32, end - 4 * 32, 32):
    assert disk[off] == 0
    disk[off:off+12] = ('F%07dTMP ' % ((off - root) // 32)).encode()
path.write_bytes(disk)
PY
    fi
    printf '@ECHO OFF\r\nCTTY AUX\r\nLFN.EXE\r\n%s:\r\nA:\\PROBE.COM\r\n' "$drive" |
        mcopy -o -i "$img" - ::AUTOEXEC.BAT
    echo "Testing drive $drive"
    status=0
    timeout 30 qemu-system-i386 -display none -monitor none -m 4 -boot a \
        -drive if=floppy,format=raw,file="$img",cache=writethrough ${extra[@]+"${extra[@]}"} \
        -serial stdio -no-reboot -device isa-debug-exit,iobase=0xf4,iosize=0x04 \
        >"$work/log" 2>&1 || status=$?
    cat "$work/log"
    grep -q LFN_PASS "$work/log"
    [[ $status == 3 ]] || exit 1
    mtype -i "$data" '::Long directory name/Renamed file on disk.txt' | cmp - <(printf hello)
    [[ $(mdir -b -i "$data" '::Long directory name/' | grep -c .) == 2 ]] || exit 1
    python3 - "$data" <<'PY'
# Check UTF-16 bytes independently of the host locale or mtools code page.
import sys
from pathlib import Path
disk = Path(sys.argv[1].split('@@')[0]).read_bytes()
assert "Caf\u00e9 ".encode("utf-16le") in disk
PY
    if [[ $drive == A ]] && command -v fsck.fat >/dev/null; then
        fsck.fat -n "$img"
    fi
    if [[ $drive == C ]]; then
        mtype -i "$data" ::DAMAGE~1.TXT | cmp - <(printf alias)
        if mdir -i "$data" ::NOSPAC~1.TXT >/dev/null 2>&1; then
            echo "Failed creation leaked a short entry" >&2
            exit 1
        fi
    fi
done
