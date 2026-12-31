#!/bin/bash
# Deleting every entry of a root directory must also clear VFAT name slots.
set -euo pipefail
export LC_ALL=C MTOOLS_SKIP_CHECK=1
unset MTOOLS_NO_VFAT
root=$(cd "$(dirname "$0")/.." && pwd)
floppy=${FLOPPY_IMAGE:-$root/out/floppy.img}
for tool in nasm mcopy mformat python3 qemu-system-i386 timeout; do
    command -v "$tool" >/dev/null || { echo "ERROR: missing $tool"; exit 1; }
done
[[ -f "$floppy" ]] || { echo "ERROR: run make deploy first"; exit 1; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
nasm -f bin "$root/tests/delete_all_probe.asm" -o "$work/DELALL.COM"
nasm -f bin "$root/tests/qemu_exit.asm" -o "$work/QEXIT.COM"
cp "$floppy" "$work/boot"
mcopy -o -i "$work/boot" "$work/DELALL.COM" "$work/QEXIT.COM" ::
printf '@ECHO OFF\r\nCTTY AUX\r\nDELALL.COM\r\nQEXIT.COM\r\n' | mcopy -o -i "$work/boot" - ::AUTOEXEC.BAT
mformat -C -f 1440 -v LABEL -i "$work/disk" ::
for name in 'First long file name.txt' 'Second long file name.txt' SHORT.TXT; do
    echo data | mcopy -i "$work/disk" - "::$name"
done

check() {       # Count the used entries, and those that are name slots.
    python3 - "$work/disk" <<'PY'
import sys
with open(sys.argv[1], 'rb') as disk:
    disk.seek(19 * 512)
    data = disk.read(224 * 32)
used = [data[i:i + 32] for i in range(0, len(data), 32) if data[i]]
print(len(used), sum(entry[11] == 15 for entry in used))
PY
}
read -r used slots < <(check)
[[ $slots -ge 4 ]] || { echo "ERROR: the test disk has $slots name slots"; exit 1; }
timeout 40 qemu-system-i386 -display none -monitor none -m 4 -boot a -no-reboot \
    -drive "if=floppy,index=0,format=raw,file=$work/boot" \
    -drive "if=floppy,index=1,format=raw,file=$work/disk,cache=writethrough" \
    -serial "file:$work/log" -device isa-debug-exit,iobase=0xf4,iosize=0x04 </dev/null >/dev/null 2>&1 || true
grep -q DELETE_ALL_DONE "$work/log" || { echo "  FAIL: the call did not succeed"; cat "$work/log"; exit 1; }
read -r left slots < <(check)
if [[ $left != 0 ]]; then
    echo "  FAIL: $left of $used root entries remain, $slots of them name slots"
    exit 1
fi
echo "  PASS: all $used root entries cleared, including VFAT name slots"
