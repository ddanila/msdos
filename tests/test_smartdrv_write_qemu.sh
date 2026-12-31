#!/bin/bash
# Files and neighbouring sectors must survive writes through SMARTDRV, with
# delayed writes (C+), without them (C), and in the default mode.
set -euo pipefail
export LC_ALL=C MTOOLS_NO_VFAT=1 MTOOLS_SKIP_CHECK=1
root=$(cd "$(dirname "$0")/.." && pwd)
floppy=${FLOPPY_IMAGE:-$root/out/floppy.img}
for tool in nasm mcopy mformat python3 qemu-system-i386 timeout; do
    command -v "$tool" >/dev/null || { echo "ERROR: missing $tool"; exit 1; }
done
[[ -f "$floppy" ]] || { echo "ERROR: run make deploy first"; exit 1; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
nasm -f bin "$root/tests/qemu_exit.asm" -o "$work/QEXIT.COM"
nasm -f bin "$root/tests/smartdrv_neighbour_probe.asm" -o "$work/NEIGH.COM"
python3 - "$work" <<'PY'
import struct, sys
work = sys.argv[1]
mbr = bytearray(512)
mbr[446:462] = bytes((0x80, 1, 1, 0, 6, 0, 63, 31)) + struct.pack('<II', 63, 31248)
mbr[510:] = b'\x55\xaa'
with open(work + '/disk', 'wb') as disk:
    disk.write(mbr)
    disk.truncate(32256 * 512)
for name, size in ('S', 100), ('M', 2049), ('L', 5999):
    with open(work + '/%s.TXT' % name, 'wb') as f:
        f.write(((name.encode() * 15 + b'\n') * 400)[:size])
PY
mformat -i "$work/disk@@32256" -t 31 -h 16 -n 63 -H 63 -c 4 ::
printf 'MSDOS5.0' | dd of="$work/disk" bs=1 seek=32259 conv=notrunc status=none
python3 - "$work" <<'PY'
import sys
with open(sys.argv[1] + '/disk', 'rb') as disk, open(sys.argv[1] + '/probe', 'wb') as probe:
    probe.write(disk.read())
    probe.seek((5 * 16 + 1) * 63 * 512)
    probe.write(b'\x5a' * 63 * 512)
PY

boot() {                        # name, disk, SMARTDRV command; the batch file is on stdin
    cp "$floppy" "$work/$1.boot"
    cp "$work/$2" "$work/$1.disk"
    { printf '@ECHO OFF\nCTTY AUX\n%s\n' "$3"; cat; printf 'SMARTDRV /C\nQEXIT.COM\n'; } | sed 's/$/\r/' > "$work/$1.bat"
    mcopy -o -i "$work/$1.boot" "$work/$1.bat" ::AUTOEXEC.BAT
    mcopy -o -i "$work/$1.boot" "$work"/*.COM "$work"/*.TXT ::
    timeout 90 qemu-system-i386 -display none -monitor none -m 4 -boot a -no-reboot \
        -drive "if=floppy,format=raw,file=$work/$1.boot" -drive "if=ide,format=raw,file=$work/$1.disk" \
        -serial "file:$work/$1.log" -device isa-debug-exit,iobase=0xf4,iosize=0x04 </dev/null >/dev/null 2>&1 || true
}
churn() {
    for round in 1 2 3 4 5 6 7 8; do
        for n in A B C D E F G H; do for t in S M L; do echo "COPY A:\\$t.TXT C:\\$t$n$round.TXT"; done; done
        for n in B D F H; do for t in S M L; do echo "DEL C:\\$t$n$round.TXT"; done; done
    done
}
modes=('SMARTDRV C+ /Q' 'SMARTDRV C /Q' 'SMARTDRV /Q')
for i in 0 1 2; do
    churn | boot "churn$i" disk "${modes[$i]}" &
    echo NEIGH.COM | boot "probe$i" probe "${modes[$i]}" &
done
wait
failed=0
for i in 0 1 2; do
    good=0
    for round in 1 2 3 4 5 6 7 8; do for n in A C E G; do for t in S M L; do
        if mcopy -n -i "$work/churn$i.disk@@32256" "::$t$n$round.TXT" - 2>/dev/null | cmp -s - "$work/$t.TXT"; then
            good=$((good+1))
        fi
    done; done; done
    near=FAIL
    if grep -q NEIGHBOUR_PASS "$work/probe$i.log"; then near=PASS; fi
    result=PASS
    if [[ $good != 96 || $near != PASS ]]; then result=FAIL; failed=1; fi
    echo "  $result: ${modes[$i]}: $good of 96 files intact, neighbouring sectors $near"
done
exit $failed
