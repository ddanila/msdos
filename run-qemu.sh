#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
FLOPPY="${1:-$SCRIPT_DIR/out/floppy.img}"

if [[ ! -f "$FLOPPY" ]]; then
    echo "ERROR: floppy image not found: $FLOPPY"
    if [[ $# -eq 0 ]]; then
        make_cmd=make
        if [[ $(uname -s) == Darwin ]]; then make_cmd=gmake; fi
        echo "Run '$make_cmd deploy' first to build it."
    fi
    exit 1
fi

if ! command -v qemu-system-i386 >/dev/null; then
    echo "ERROR: qemu-system-i386 not found. See README.md for installation." >&2
    exit 1
fi

echo "Booting: $FLOPPY"
exec qemu-system-i386 \
    -drive if=floppy,format=raw,file="${FLOPPY//,/,,}" \
    -boot a \
    -m 4 \
    -name "MS-DOS 6.22-compatible"
