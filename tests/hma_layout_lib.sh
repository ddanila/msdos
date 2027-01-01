#!/usr/bin/env bash
# Where DOS and COMMAND put their data in the HMA, taken from the linker maps.

# map_symbol MAP NAME: print the decimal offset of NAME, or fail.
map_symbol() {
    local hex
    hex=$(awk -v name="$2" 'toupper($2) == name {
        split($1, address, ":"); sub(/\*$/, "", address[2]); print address[2]; exit }' "$1")
    [[ $hex =~ ^[0-9A-Fa-f]{4}$ ]] || return 1
    echo $((16#$hex))
}

# set_hma_layout ROOT COMMAND.COM: set hma_layout to the nasm definitions for
# command_critical_hma_probe.asm and hma_tail_probe.asm.
set_hma_layout() {
    local root=$1 command=$2 dir map= dos="$1/src/DOS/MSDOS.MAP"
    local core=${MEMORY_CORE_DIR:-$root/out/memory-production/files}
    # The baseline and the production COMMAND have different layouts.
    for dir in "$root/src/CMD/COMMAND" "$core/../command"; do
        if cmp -s "$dir/COMMAND.COM" "$command"; then
            map="$dir/COMMAND.MAP"
            break
        fi
    done
    [[ -n $map ]] || {
        echo "ERROR: no COMMAND.MAP belongs to $command" >&2
        return 1
    }

    local sysbuf floor next catalog catalog_end code code_end classes critical
    if ! { sysbuf=$(map_symbol "$dos" SYSBUF) \
        && floor=$(map_symbol "$dos" HMA_TAIL_FLOOR) \
        && next=$(map_symbol "$dos" HMA_TAIL_NEXT) \
        && catalog=$(map_symbol "$map" RESIDENT_CATALOG_START) \
        && catalog_end=$(map_symbol "$map" DATARESEND) \
        && code=$(map_symbol "$map" HMA_CODE_START) \
        && code_end=$(map_symbol "$map" HMA_CODE_END) \
        && classes=$(map_symbol "$map" RESIDENT_CLASS_PTRS) \
        && critical=$(map_symbol "$map" RESIDENT_CRITICAL_PTR); }; then
        echo 'ERROR: could not read the HMA layout from the linker maps' >&2
        return 1
    fi

    local bytes=$((catalog_end - catalog + code_end - code)) service service_end
    # The production COMMAND also moves its service code.
    if service=$(map_symbol "$map" SHELL_SERVICE_START); then
        service_end=$(map_symbol "$map" RES_CODE_END) || return 1
        bytes=$((bytes + service_end - service))
    fi
    # It copies the pointer tables together with the catalogs.
    local tables=
    if (( classes >= catalog )); then
        tables=-DTABLES_IN_HMA
        classes=$((classes - catalog))
        critical=$((critical - catalog))
    fi

    # The tail starts after the buffers: 15 of 512 bytes with 20-byte headers
    # and an 8-byte hash entry. The production BIOS adds its own code before it.
    hma_layout=(-DTAIL_FLOOR="$floor" -DTAIL_NEXT="$next"
        -DMINIMUM_FLOOR=$((sysbuf + 15 * (512 + 20) + 8))
        -DCOMMAND_BYTES="$bytes" -DCATALOG_BYTES=$((catalog_end - catalog))
        -DCLASS_PTRS="$classes" -DCRITICAL_PTR="$critical" ${tables:+"$tables"})
}
