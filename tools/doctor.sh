#!/bin/bash
# Check prerequisites for the standard build, deployment and QEMU tests.
set -eu
cd "$(dirname "$0")/.."
failed=0
problem() {
    echo "FAIL  $*" >&2
    failed=1
}

host="$(uname -s)-$(uname -m)"
echo "Host: $host"
case "$host" in
    Darwin-arm64) platform=macos-arm64 ;;
    Linux-x86_64) platform=linux-x64 ;;
    *) problem "Unsupported host. Use Linux x86-64 or macOS arm64." ;;
esac

for tool in gcc git nasm python3 mformat mcopy mattrib qemu-system-i386; do
    command -v "$tool" >/dev/null || problem "$tool missing from PATH (see README.md requirements)"
done

for tool in dd timeout; do
    if ! "$tool" --version 2>/dev/null | grep -q 'coreutils'; then
        problem "GNU $tool required. Install coreutils and put its tools first on PATH (see README.md)."
    fi
done

if [[ -n ${platform:-} ]]; then
    if [[ ! -x jwasm/$platform/jwasm ]]; then
        problem "Missing JWasm. Run ./jwasm/build.sh"
    fi
    for tool in wcc wlink wlib; do
        if [[ ! -x watcom/bin/$platform/$tool ]]; then
            problem "Missing or non-executable watcom/bin/$platform/$tool. Check the vendored tools."
        fi
    done
fi

if command -v git >/dev/null; then
    if ! modules=$(git submodule status --recursive); then
        problem "Could not read submodule status."
    elif mismatches=$(printf '%s\n' "$modules" | grep '^[-+U]'); then
        printf '%s\n' "$mismatches" >&2
        problem "Check local changes, then run git submodule update --init --recursive"
    fi
fi

if [[ $failed -ne 0 ]]; then exit 1; fi
echo "Build and test prerequisites found."
