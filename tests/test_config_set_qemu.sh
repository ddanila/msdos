#!/bin/bash
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT="$ROOT/out"
BASE="${FLOPPY_IMAGE:-$OUT/floppy.img}"
IMAGE="$OUT/config-set.img"
SERIAL="$OUT/config-set.log"
EXIT_COM="$OUT/config-set-qexit.com"

for tool in nasm mcopy qemu-system-i386 timeout; do
    command -v "$tool" >/dev/null 2>&1 || {
        echo "ERROR: required tool not found: $tool"
        exit 1
    }
done

nasm -f bin "$ROOT/tests/qemu_exit.asm" -o "$EXIT_COM"
cp "$BASE" "$IMAGE"
{
    printf 'SET FOO=FIRST\r\n'
    printf 'SET FOO=SECOND\r\n'
    printf 'rem SET foo=Comment\r\n'
    printf 'SET SPACE=Hello World\r\n'
    printf '  set\tpath2=c:\\dos;"a b",a=b\r\n'
    printf 'files=20\r\n'
    printf 'set,comma=Mixed\r\n'
    printf 'set=equals=Mixed\r\n'      # 6.22 leaves this name as it is
    printf 'set = spaces=Mixed\r\n'
    printf 'SET bar=LOW\r\n'
    printf 'SET DROP=\r\n'
    printf 'SET GONE=X\r\n'
    printf 'SET FOO=THIRD\r\n'
    printf 'SET GONE=\r\n'
    printf 'SET BAR=UP\r\n'
    printf 'SET FOOD=LONGER\r\n'
} | mcopy -o -i "$IMAGE" - ::CONFIG.SYS
{
    printf '@ECHO OFF\r\n'
    printf 'CTTY AUX\r\n'
    printf 'ECHO FOO=[%%FOO%%]\r\n'
    printf 'ECHO SPACE=[%%SPACE%%]\r\n'
    printf 'ECHO DROP=[%%DROP%%]\r\n'
    printf 'SET\r\n'
    printf 'QEXIT.COM\r\n'
} | mcopy -o -i "$IMAGE" - ::AUTOEXEC.BAT
mcopy -o -i "$IMAGE" "$EXIT_COM" ::QEXIT.COM

set +e
timeout 30 qemu-system-i386 -display none \
    -drive if=floppy,index=0,format=raw,file="$IMAGE",cache=writethrough \
    -boot a -m 4 -serial stdio \
    -device isa-debug-exit,iobase=0xf4,iosize=0x04 \
    2>/dev/null | tee "$SERIAL" >/dev/null
set -e

grep -Fq 'FOO=[THIRD]' "$SERIAL"
grep -Fq 'SPACE=[Hello World]' "$SERIAL"
grep -Fq 'DROP=[]' "$SERIAL"
# 6.22 keeps one value for each name, in the order of the last assignments.
# It also adds PATH, COMSPEC and PROMPT.
environment=$(tr -d '\r' < "$SERIAL" | grep -vE '\]$|^$|^PATH=|^COMSPEC=|^PROMPT=')
expected=$'SPACE=Hello World\nPATH2=c:\\dos;"a b",a=b\nCOMMA=Mixed\nequals=Mixed\nspaces=Mixed\nFOO=THIRD\nBAR=UP\nFOOD=LONGER'
[[ "$environment" == "$expected" ]] || {
    printf 'wrong environment:\n%s\n' "$environment" >&2
    exit 1
}
echo '  PASS: CONFIG.SYS SET values reach AUTOEXEC and later assignments win'
