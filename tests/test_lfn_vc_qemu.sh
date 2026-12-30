#!/bin/bash
# Optional application-level test using the VC 4.99.10 release ZIP.
set -euo pipefail
cd "$(dirname "$0")/.."
zip=${VC_ZIP:-../vc/build/vc49910.zip}
[[ -f "$zip" ]] || { echo "Set VC_ZIP to the VC 4.99.10 package" >&2; exit 1; }
work=$(mktemp -d)
pid=
cleanup() {
    if [[ -n $pid ]]; then
        kill "$pid" 2>/dev/null || true
        wait "$pid" 2>/dev/null || true
    fi
    rm -rf "$work"
}
trap cleanup EXIT
unset MTOOLS_NO_VFAT
img=$work/test.img
cp "${FLOPPY_IMAGE:-out/floppy.img}" "$img"
python3 -m zipfile -e "$zip" "$work/vc"
mmd -i "$img" ::VC
mcopy -i "$img" "$work/vc"/* ::VC/
mcopy -o -i "$img" src/CMD/LFN/LFN.EXE ::LFN.EXE
printf 'sample' | mcopy -i "$img" - '::VC/Host file.txt'
printf '@ECHO OFF\r\nLFN.EXE\r\nCD VC\r\nVC.COM\r\n' |
    mcopy -o -i "$img" - ::AUTOEXEC.BAT
timeout 90 qemu-system-i386 -display none -monitor none -serial none -m 4 -boot a \
    -drive if=floppy,format=raw,file="$img",cache=writethrough \
    -qmp "unix:$work/qmp,server,nowait" &
pid=$!
for _ in {1..50}; do [[ -S $work/qmp ]] && break; sleep 0.1; done
name='v+c+spc+t+e+s+t+dot+t+x+t+ret'
SCREEN_EXPECT_TIMEOUT=60 python3 tests/screen_expect.py "$work/qmp" "$work/screen" \
    'Host file' 'hmp:sendkey shift-f4' 'Edit the file' "$name" 'New-file' 'ret' \
    'Free' 'o+n+e+ret+t+w+o+f2' 'two' 'esc' '10Quit' 'hmp:sendkey alt-f7' \
    'Containing' "$name" '1 file and 0 directories' 'f10' 'vc test.txt' '' ||
    { tail -30 "$work/screen"; exit 1; }
kill "$pid"
wait "$pid" || true
pid=
mtype -i "$img" '::VC/vc test.txt' | cmp - <(printf 'one\r\ntwo')
echo "PASS: VC displayed, created and found long names on the DOS floppy"
