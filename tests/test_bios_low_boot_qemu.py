#!/usr/bin/env python3
"""Boot the combined inactive BIOS in low/high and standalone/EMM configurations."""
import os
import argparse
import shutil
import subprocess
import sys
import struct
import socket
import json
import re
import time
import tempfile
from pathlib import Path

from build_bios_low_image import ROOT, build, run
from build_bios_high_payload import build as build_high
from build_bios_activation_fixture import write_fixture, CHARACTER_TARGETS
from report_bios_rebase_scan import EMM386_REPORT


def run_warm_reset(command, log, stream, qmp_path):
    """Reset only a verified live guest stopped after its first successful pass."""
    process = subprocess.Popen(command + ["-qmp", f"unix:{qmp_path},server=on,wait=off"],
                               stdout=stream, stderr=subprocess.STDOUT)
    try:
        deadline = time.monotonic() + 35
        while b"BIOS_WARM_RESET_READY" not in log.read_bytes():
            if process.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError(f"guest did not reach reset boundary: {log}")
            time.sleep(0.05)
        if process.poll() is not None:
            raise RuntimeError("guest exited before reset")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(5)
            connection.connect(str(qmp_path))
            with connection.makefile("rwb") as protocol:
                if "QMP" not in json.loads(protocol.readline()):
                    raise RuntimeError("missing QMP greeting")
                for operation in ("qmp_capabilities", "system_reset"):
                    protocol.write(json.dumps({"execute": operation, "id": operation}).encode() + b"\n")
                    protocol.flush()
                    while True:
                        reply = json.loads(protocol.readline())
                        if reply.get("id") == operation:
                            if "return" not in reply:
                                raise RuntimeError(f"QMP rejected {operation}: {reply}")
                            break
        process.wait(timeout=35)
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--early", action="store_true", help="activate during SYSINIT, before buffers and COMMAND")
    parser.add_argument("--dispatch", action="store_true", help="install high decoder/tables and poison low originals")
    parser.add_argument("--characters", action="store_true", help="bind complete high console/serial/printer/clock bodies")
    parser.add_argument("--retire-characters", action="store_true", help="release and poison the old character bodies after high activation")
    parser.add_argument("--pack-headers", action="store_true", help="pack low headers into retired device-table space")
    parser.add_argument("--retire-media", action="store_true", help="retire the complete media/BPB service group")
    parser.add_argument("--pack-drive-graph", action="store_true", help="qualify packed descriptors and the selected-size overflow pool")
    parser.add_argument("--stale-bds-control", action="store_true", help="require rejection of a BPB pointer to a retired template")
    parser.add_argument("--tail-body", action="store_true", help="test last-linked fallback service layout")
    parser.add_argument("--scan", action="store_true", help="record activation-time pointer candidates on debug port")
    parser.add_argument("--rebase", action="store_true", help="move and poison the old low DOS prefix")
    parser.add_argument("--compact", action="store_true", help="move the HIMEM boot allocation after rebasing")
    parser.add_argument("--warm-reset", action="store_true", help="repeat the full probe across a QMP hardware reset")
    parser.add_argument("--stale-cds-control", action="store_true", help="require rejection of a deliberately stale external CDS pointer")
    parser.add_argument("--fail-reservation", action="store_true", help="force the early capacity check to reject")
    parser.add_argument("--mode", action="append", help="run only this mode; repeat as needed")
    parser.add_argument("--buffers", type=int, default=15, help="verify actual configured buffer count (requires --rebase)")
    parser.add_argument("--buffers-before-himem", type=int,
                        help="prepend an overridden BUFFERS line and verify frozen prescan state")
    parser.add_argument("--invalid-buffer-plan", action="store_true",
                        help="prepend an invalid BUFFERS line; require ineligible frozen plan")
    parser.add_argument("--files", type=int, default=20, help="FILES count for table-placement tests (8..255)")
    parser.add_argument("--fail-table-allocation", action="store_true", help="force the development UMB allocation to fail")
    parser.add_argument("--high-cds", action="store_true", help="relocate the complete final CDS allocation to UMB")
    parser.add_argument("--fail-cds-allocation", action="store_true")
    parser.add_argument("--cds-cache-case", choices=("first", "last", "past-end", "foreign"))
    parser.add_argument("--cds-cache-negative", action="store_true")
    parser.add_argument("--lastdrive", default="Z", choices=list("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
    parser.add_argument("--upper-access-control", action="store_true", help="require rejection of a corrupted table snapshot after EMS cleanup")
    parser.add_argument("--share", action="store_true", help="run SHARE/NLSFUNC compatibility contracts before the table probes")
    parser.add_argument("--ansi-high", action="store_true", help="exercise real DEVICEHIGH ANSI residency and low fallback")
    parser.add_argument("--ansi-low", action="store_true", help="control: load the same ANSI driver with DEVICE")
    parser.add_argument("--umb-read", action="store_true", help="compare file reads/writes through low/upper allocations")
    parser.add_argument("--umb-last", action="store_true", help="use upper last-fit for the direct I/O probe")
    parser.add_argument("--umb-ems", action="store_true",
                        help="rotate and verify live EMS mappings between UMB reads/writes")
    parser.add_argument("--umb-span", type=int, choices=(12, 32), default=12,
                        help="I/O allocation size in KiB; 32 exercises multiple backing pages")
    parser.add_argument("--emm386-image", type=Path,
                        help="override EMM386 with a locally built diagnostic image")
    parser.add_argument("--reverse-umb-backing", action="store_true",
                        help="build a diagnostic EMM386 with reversed free backing-page order")
    parser.add_argument("--fcb-keep", type=int, choices=(0, 1), default=0,
                        help="FCBS=4 keep count; 1 prevents SHARE replacing the boot cache")
    args = parser.parse_args()
    if args.invalid_buffer_plan and args.buffers_before_himem is None:
        parser.error("--invalid-buffer-plan requires --buffers-before-himem")
    if args.buffers_before_himem is not None and (
            not args.scan or not args.rebase or args.fail_reservation
            or not 1 <= args.buffers_before_himem <= 99):
        parser.error("--buffers-before-himem requires successful --scan --rebase and count 1..99")
    if args.high_cds and not args.rebase:
        parser.error("--high-cds requires --rebase")
    if args.fail_cds_allocation and not args.high_cds:
        parser.error("--fail-cds-allocation requires --high-cds")
    if args.cds_cache_case and (not args.high_cds or args.mode != ["emm-high"] or args.scan):
        parser.error("--cds-cache-case requires --high-cds --mode emm-high without --scan")
    if args.cds_cache_negative and (args.cds_cache_case not in ("first", "last") or args.fail_cds_allocation):
        parser.error("--cds-cache-negative requires a relocating first/last cache case")
    if args.lastdrive != "Z" and not args.rebase:
        parser.error("--lastdrive requires --rebase")
    if args.emm386_image and not args.emm386_image.is_file():
        parser.error("--emm386-image must name an existing file")
    if args.reverse_umb_backing and (not args.umb_read or args.emm386_image):
        parser.error("--reverse-umb-backing requires --umb-read and excludes --emm386-image")
    if args.share and not args.rebase:
        parser.error("--share requires --rebase")
    ansi_enabled = args.ansi_high or args.ansi_low
    if args.umb_read and not args.rebase:
        parser.error("--umb-read requires --rebase")
    if args.umb_last and not args.umb_read:
        parser.error("--umb-last requires --umb-read")
    if args.umb_ems and not args.umb_read:
        parser.error("--umb-ems requires --umb-read")
    if args.umb_span != 12 and not args.umb_read:
        parser.error("--umb-span requires --umb-read")
    if ansi_enabled and (not args.rebase or (args.ansi_high and args.ansi_low)):
        parser.error("choose one ANSI placement and use --rebase")
    if args.fcb_keep and not args.rebase:
        parser.error("--fcb-keep requires --rebase")
    if args.fail_table_allocation and not args.rebase:
        parser.error("--fail-table-allocation requires --rebase")
    if args.upper_access_control and (not args.rebase or args.files > 20 or args.fail_table_allocation
                                      or args.stale_cds_control or args.warm_reset):
        parser.error("--upper-access-control requires eligible upper tables without another control or reset")
    if not 1 <= args.buffers <= 99 or (args.buffers != 15 and not args.rebase):
        parser.error("--buffers must be 1..99 and custom counts require --rebase")
    if not 8 <= args.files <= 255 or (args.files != 20 and not args.rebase):
        parser.error("--files must be 8..255 and custom counts require --rebase")
    if args.fail_reservation and not args.early:
        parser.error("--fail-reservation requires --early")
    if args.dispatch and not args.early:
        parser.error("--dispatch requires --early")
    if args.characters and not args.dispatch:
        parser.error("--characters requires --dispatch")
    if args.retire_characters and not (args.characters and args.tail_body):
        parser.error("--retire-characters requires --characters --tail-body")
    if args.pack_headers and not args.retire_characters:
        parser.error("--pack-headers requires --retire-characters")
    if args.retire_media and not args.pack_headers:
        parser.error("--retire-media requires --pack-headers")
    if args.pack_drive_graph and not args.retire_media:
        parser.error("--pack-drive-graph requires --retire-media")
    if args.stale_bds_control and (not args.pack_drive_graph or args.warm_reset or args.stale_cds_control):
        parser.error("--stale-bds-control requires packing without reset or another stale-pointer control")
    if (args.scan or args.rebase) and not (args.early and args.tail_body):
        parser.error("--scan/--rebase requires --early --tail-body")
    if args.compact and not args.rebase:
        parser.error("--compact requires --rebase")
    if args.warm_reset and (not args.rebase or args.scan):
        parser.error("--warm-reset requires --rebase and excludes --scan")
    if args.stale_cds_control and (not args.rebase or args.fail_reservation or args.warm_reset):
        parser.error("--stale-cds-control requires successful rebasing without reset")
    scratch = Path(tempfile.mkdtemp(prefix="bios-low-boot-", dir=ROOT / "out"))
    if args.reverse_umb_backing:
        fixture = scratch / "memm-fixture"
        for directory in ("MEMM/MEMM", "MEMM/EMM", "INC", "DEV/HIMEM"):
            shutil.copytree(ROOT / "src" / directory, fixture / directory,
                            ignore=shutil.ignore_patterns("*.OBJ", "*.LIB", "EMM386.EXE"))
        run(["make", "-s", f"SRC={fixture}",
             "MEMM_AFLAGS=-Mx -t -DI386 -DNoBugMode -DNOHIMEM -DUMB_TEST_REVERSE_FREE -I. -I..\\EMM",
             "memm"], ROOT)
        args.emm386_image = fixture / "MEMM/MEMM/EMM386.EXE"
        print(f"Diagnostic EMM386 (reversed backing): {args.emm386_image}", flush=True)
    manifest = build(scratch, early=args.early, tail_body=args.tail_body, dispatch=args.dispatch, characters=args.characters, scan=args.scan, rebase=args.rebase, compact=args.compact,
                     reservation_limit=0x10 if args.fail_reservation else 0xfff0, fail_tables=args.fail_table_allocation,
                     high_cds=args.high_cds, fail_cds=args.fail_cds_allocation,
                     cds_cache_case=args.cds_cache_case, cds_cache_negative=args.cds_cache_negative,
                     retire_characters=args.retire_characters, pack_headers=args.pack_headers, retire_media=args.retire_media,
                     pack_drive_graph=args.pack_drive_graph)
    high_manifest = build_high(scratch / "high", scratch, dispatch=args.dispatch, characters=args.characters, media=args.retire_media)
    if args.rebase:
        layout = scratch / "public-layout.bin"
        run([ROOT / "bin/jwasm-bin", f"-I{ROOT / 'src/INC'}", f"-Fo{layout}",
             ROOT / "tests/bios_public_layout_masm.asm"], ROOT)
        names = ("SYSI_DPB", "SYSI_SFT", "SYSI_CDS", "SYSI_NUMIO", "SYSI_NCDS", "SYSI_DEV",
                 "DPB_NEXT_DPB", "DPB_DRIVER_ADDR", "DPB_SECTOR_SIZE", "CURDIR_DEVPTR", "CURDIRLEN",
                 "SFLINK", "SFCOUNT", "SFTABLE", "SF_ENTRY_SIZE", "SF_REF_COUNT", "SF_DEVPTR", "SF_NAME",
                 "SDEVNEXT", "SDEVATT", "SDEVNAME", "SYSI_CON",
                 "SYSI_BUF", "HASH_PTR", "HASH_COUNT", "BUFFER_BUCKET", "HASH_ENTRY_SIZE", "BUF_NEXT", "SYSI_FCB")
        values = struct.unpack(f"<{len(names)}H", layout.read_bytes())
        (scratch / "public-layout.inc").write_text("".join(
            f"PUB_{name} equ {value}\n" for name, value in zip(names, values)))
        run(["nasm", "-f", "bin", "-DNO_DEBUG_EXIT", *(["-DREQUIRE_SHARE"] if args.share else []), ROOT / "tests/int21_fcb_probe.asm",
             "-o", scratch / "I21FCB.COM"], ROOT)
        if args.share:
            run(["nasm", "-f", "bin", "-DNO_DEBUG_EXIT", ROOT / "tests/int21_compat_probe.asm",
                 "-o", scratch / "I21COMP.COM"], ROOT)
    write_fixture(scratch, manifest, high_manifest)
    if args.tail_body:
        # The linked census models the fixed 15-buffer budget, not mixed-cache
        # fallback in the separate capacity matrix.
        composition = (["--command-map", ROOT / "src/CMD/COMMAND/COMMAND.MAP"]
                       if args.buffers == 15 else [])
        if composition and args.early and not args.fail_reservation:
            composition += ["--boot-manifest", scratch / "low.json"]
        with (scratch / "residency.md").open("w") as census:
            subprocess.run([sys.executable, ROOT / "tests/report_dos_bios_residency.py",
                            "--check", "--tail-body", *composition, ROOT / "src/DOS/MSDOS.MAP",
                            scratch / "msBIO.map"], stdout=census, check=True)
    if high_manifest["low_image_sha256"] != manifest["sha256"]:
        raise RuntimeError("high payload was bound against a different low BIOS")
    # Every named low gate/helper imported by the high payload now exists in
    # this combined image. The owner segment is supplied by the future loader.
    for slot in high_manifest["runtime_slots"].values():
        if slot["target"] not in ("resident low BIOS segment", "HMA segment", "high table delta"):
            if slot["target"].upper() not in manifest["symbols"]:
                raise RuntimeError(f"missing production low binding: {slot['target']}")
    (scratch / "low-defs.inc").write_text(
        f"ACTIVE_OFFSET equ {manifest['symbols']['BIOS_SERVICE_ACTIVE']}\n"
        f"SERVICE_START equ {manifest['symbols']['BIOS_SERVICE_START']}\n"
        f"SERVICE_SIZE equ {manifest['symbols']['BIOS_SERVICE_END'] - manifest['symbols']['BIOS_SERVICE_START']}\n"
        f"SLOT_WORD_COUNT equ {len(manifest['high_slot_words'])}\n")
    if args.tail_body:
        with (scratch / "low-defs.inc").open("a") as stream:
            stream.write(f"%define PERMANENT_END_OFFSET {manifest['symbols']['BIOS_PERMANENT_END']}\n")
    if args.pack_drive_graph:
        with (scratch / "low-defs.inc").open("a") as stream:
            for target, source in (("ROOT", "START_BDS"), ("COUNT", "DRVMAX"),
                                   ("BPBS", "DSKDRVS"), ("POOL", "COMPACTDPBSTORAGE"),
                                   ("TEMPLATES", "BIOS_BDS_TEMPLATES_START")):
                stream.write(f"%define PACKED_GRAPH_{target} {manifest['symbols'][source]}\n")
    if args.dispatch:
        with (scratch / "low-defs.inc").open("a") as stream:
            for name in ("DSKTBL", "BIOS_DEVICE_TABLES_END", "BIOS_COLD_DISPATCH_START", "BIOS_COLD_DISPATCH_END"):
                stream.write(f"%define {name} {manifest['symbols'][name]}\n")
    if args.characters:
        symbols, exports = manifest["symbols"], high_manifest["exports"]
        with (scratch / "low-defs.inc").open("a") as stream:
            stream.write(f"%define CHAR_DISPATCH_SLOT {symbols['BIOS_HIGH_DISPATCH_ENTRY']}\n")
            stream.write(f"%define CHAR_DISPATCH_OFFSET {exports['BIOS_DISPATCH_START']}\n")
        binary = (scratch / "MSBIO.BIN").read_bytes()
        targets = {symbols[name]: exports[name] for name in CHARACTER_TARGETS}
        if manifest.get("direct_disk_tables"):
            targets.update({symbols[name]: exports[name] for name in
                            ("DSK$READ", "DSK$WRIT", "DSK$WRITV", "DSK$REM",
                             "GENERIC$IOCTL", "IOCTL$GETOWN", "IOCTL$SETOWN")})
        if args.retire_media:
            targets.update({symbols[name]: exports[name] for name in ("MEDIA$CHK", "GET$BPB")})
        checks = []
        tables = [("CONTBL", 10), ("AUXTBL", 10), ("TIMTBL", 9), ("PRNTBL", 24)]
        if manifest.get("direct_disk_tables"):
            tables.append(("DSKTBL", 24))
        for table, maximum in tables:
            start = symbols[table]
            for index in range(maximum + 1):
                offset = start + 1 + 2 * index
                low_target = int.from_bytes(binary[offset:offset + 2], "little")
                if low_target in targets:
                    high_offset = exports["BIOS_DISPATCH_TABLES"] + 2 * (start - symbols["DSKTBL"]) + 2 + 4 * index
                    checks += ["mov dx,bx", f"add dx,{targets[low_target]}",
                               f"cmp [es:bx+{high_offset}],dx", "jne fail",
                               f"cmp word [es:bx+{high_offset + 2}],0ffffh", "jne fail"]
        if len(checks) != (28 if args.retire_media else 26 if manifest.get("direct_disk_tables") else 19) * 6:
            raise ValueError("complete character command publication changed")
        (scratch / "character-check.inc").write_text("\n".join(checks) + "\n")
    (scratch / "low-slots.inc").write_text(
        "dw " + ",".join(map(str, manifest["high_slot_words"])) + "\n")
    variants = {
        "bare-low": (False, "DOS=LOW\r\n"),
        "himem-low": (False, "DEVICE=HIMEM.SYS /TESTMEM:OFF\r\nDOS=LOW\r\n"),
        "himem-high": (True, "DEVICE=HIMEM.SYS /TESTMEM:OFF\r\nDOS=HIGH\r\n"),
        "emm-high": (True, "DEVICE=HIMEM.SYS /TESTMEM:OFF\r\n"
                     "DEVICE=EMM386.EXE RAM\r\nDOS=HIGH,UMB\r\n"),
    }
    if args.rebase:
        # Exercise CONFIG parsing after the pointer move, including its cached
        # DOS NLS/DBCS table addresses. Default values would hide lost directives.
        variants = {name: (high, config + f"LASTDRIVE={args.lastdrive}\r\nFILES={args.files}\r\nFCBS=4,{args.fcb_keep}\r\nBUFFERS={args.buffers}\r\n")
                    for name, (high, config) in variants.items()}
    if ansi_enabled:
        directive = "DEVICEHIGH" if args.ansi_high else "DEVICE"
        variants = {name: (high, config + f"{directive}=ANSI.SYS\r\n")
                    for name, (high, config) in variants.items()}
    if args.buffers_before_himem is not None:
        prefix = ("BUFFERS=invalid\r\n" if args.invalid_buffer_plan else "")
        variants = {name: (high, prefix + f"BUFFERS={args.buffers_before_himem}\r\n" + config)
                    for name, (high, config) in variants.items()}
    if not args.early:
        variants["live-himem"] = variants["himem-high"]
        variants["live-emm"] = variants["emm-high"]
        variants["live-stale-entry"] = variants["himem-high"]
    if args.mode:
        unknown = set(args.mode) - variants.keys()
        if unknown:
            parser.error("unknown mode(s): " + ", ".join(sorted(unknown)))
        variants = {name: config for name, config in variants.items() if name in args.mode}
    env = {**os.environ, "MTOOLS_SKIP_CHECK": "1"}
    for name, (high, config) in variants.items():
        probe = scratch / f"{name}.com"
        options = ["-DACTIVATE_HIGH"] if name.startswith("live-") else []
        if args.rebase:
            options.append(f"-DEXPECT_REBASE={int(high and not args.fail_reservation)}")
            options.append(f"-DEXPECT_CDS={max(2, ord(args.lastdrive) - ord('A') + 1)}")
            if args.high_cds:
                options.append(f"-DEXPECT_CDS_UPPER={int(name == 'emm-high' and not args.fail_cds_allocation)}")
            options.append(f"-DEXPECT_BUFFERS={args.buffers}")
            fields = dict(zip(names, values))
            sft_paras = ((args.files - 5) * fields['SF_ENTRY_SIZE'] + fields['SFTABLE'] + 15) // 16 + 1
            fcb_paras = (4 * fields['SF_ENTRY_SIZE'] + fields['SFTABLE'] + 15) // 16 + 1
            options.append(f"-DEXPECT_TABLES_UPPER={int(name == 'emm-high' and sft_paras + fcb_paras <= 74 and not args.fail_table_allocation)}")
            options.append(f"-DEXPECT_TABLE_PARAS={sft_paras + fcb_paras}")
            options.append(f"-DEXPECT_FCB_DELTA={sft_paras + 1}")
            options.append(f"-DEXPECT_EXTRA_SFT={args.files - 5}")
            if args.share and args.fcb_keep == 0:
                options.append("-DEXPECT_FCB_REPLACED")
        if args.compact:
            options.append("-DEXPECT_COMPACT")
        if args.warm_reset:
            options.append("-DWARM_RESET")
        upper_control = args.upper_access_control and name == "emm-high"
        negative = name == "live-stale-entry" or (args.stale_cds_control and high) or upper_control or args.stale_bds_control
        if args.stale_bds_control:
            options.append("-DSTALE_BDS_CONTROL")
        if upper_control:
            options.append("-DUPPER_ACCESS_CONTROL")
        if name == "live-stale-entry":
            options.append("-DOMIT_LIVE_PUBLICATION")
        if args.stale_cds_control and high:
            options.append("-DSTALE_CDS_CONTROL")
        run(["nasm", "-f", "bin", f"-I{scratch}/", f"-I{ROOT / 'tests'}/",
             f"-DEXPECT_HIGH={int(high)}",
             f"-DEXPECT_ACTIVE={int(args.early and high and not args.fail_reservation)}", *options,
             ROOT / "tests/bios_low_boot_probe.asm", "-o", probe], ROOT)
        image = scratch / f"{name}.img"
        shutil.copyfile(ROOT / "out/floppy.img", image)
        if args.emm386_image:
            subprocess.run(["mcopy", "-o", "-i", str(image), str(args.emm386_image), "::EMM386.EXE"],
                           env=env, check=True)
        # Generated offsets/residency use these current maps, not the possibly
        # older kernel/shell on the reusable deployment image.
        for source, destination in ((scratch / "IO.SYS", "IO.SYS"),
                                    (ROOT / "src/DOS/MSDOS.SYS", "MSDOS.SYS"),
                                    (ROOT / "src/CMD/COMMAND/COMMAND.COM", "COMMAND.COM"),
                                    (probe, "LOWBOOT.COM")):
            subprocess.run(["mcopy", "-o", "-i", str(image), str(source), f"::{destination}"],
                           env=env, check=True)
        if args.rebase:
            if args.umb_read:
                run(["nasm", "-f", "bin", f"-I{ROOT / 'tests'}/", f"-DEXPECT_HIGH={int(name == 'emm-high')}",
                     f"-DTARGET_KIB={args.umb_span}", *(["-DUMB_LAST"] if args.umb_last else []),
                     *(["-DEMS_IO"] if args.umb_ems and name == "emm-high" else []),
                     ROOT / "tests/umb_file_read_probe.asm", "-o", scratch / "UMBREAD.COM"], ROOT)
                subprocess.run(["mcopy", "-o", "-i", str(image), str(scratch / "UMBREAD.COM"), "::UMBREAD.COM"], env=env, check=True)
            if ansi_enabled:
                run(["nasm", "-f", "bin", f"-I{scratch}/", f"-DEXPECT_HIGH={int(args.ansi_high and name == 'emm-high')}",
                     ROOT / "tests/bios_ansi_resident_probe.asm", "-o", scratch / "ANSICHK.COM"], ROOT)
                subprocess.run(["mcopy", "-o", "-i", str(image), str(scratch / "ANSICHK.COM"), "::ANSICHK.COM"], env=env, check=True)
            run(["nasm", "-f", "bin", "-DNO_DEBUG_EXIT", *(["-DEXPECT_UMB"] if name == "emm-high" else []),
                 ROOT / "tests/int21_system_probe.asm", "-o", scratch / "I21SYS.COM"], ROOT)
            run(["nasm", "-f", "bin", "-DLOCAL_SDA_LIVE",
                 ROOT / "tests/dos_sda_address_probe.asm", "-o", scratch / "SDA.COM"], ROOT)
            for test_name in ("I21FCB.COM", "I21SYS.COM", "SDA.COM") + (("I21COMP.COM",) if args.share else ()):
                subprocess.run(["mcopy", "-o", "-i", str(image), str(scratch / test_name), f"::{test_name}"],
                               env=env, check=True)
        for destination, text in (("CONFIG.SYS", config), ("AUTOEXEC.BAT",
                                  "@ECHO OFF\r\nCTTY AUX\r\n"
                                  + ("ANSICHK.COM\r\n" if ansi_enabled else "")
                                  + ("UMBREAD.COM\r\n" if args.umb_read else "")
                                  + ("SHARE.EXE /F:4096 /L:40\r\nI21FCB.COM\r\nNLSFUNC.EXE\r\nI21COMP.COM\r\n" if args.share else "")
                                  + ("I21SYS.COM\r\nI21FCB.COM\r\nSDA.COM\r\n" if args.rebase else "") + "LOWBOOT.COM\r\n")):
            subprocess.run(["mcopy", "-o", "-i", str(image), "-", f"::{destination}"],
                           input=text.encode(), env=env, check=True)
        log = scratch / f"{name}.log"
        with log.open("wb") as stream:
            debug_options = (["-debugcon", f"file:{scratch / (name + '.scan')}",
                              "-global", "isa-debugcon.iobase=0xe9"] if args.scan or args.cds_cache_case else [])
            try:
                command = ["qemu-system-i386", "-machine", "pc", "-cpu", "486", "-m", "8",
                                "-display", "none", "-monitor", "none", "-serial", "stdio",
                                "-boot", "a", "-no-reboot", *debug_options, "-device",
                                "isa-debug-exit,iobase=0xf4,iosize=0x04", "-drive",
                                f"if=floppy,index=0,format=raw,file={image},cache=writethrough"]
                if args.umb_span > 12:
                    # The default firmware of QEMU 8.2 leaves no 32 KB of upper memory in one piece.
                    command += ["-bios", "bios.bin"]
                if args.warm_reset:
                    command.remove("-no-reboot")
                    run_warm_reset(command, log, stream, scratch / f"{name}.qmp")
                else:
                    subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, timeout=35)
            except subprocess.TimeoutExpired:
                pass
        result = log.read_bytes()
        passed = b"BIOS_LOW_BOOT_PASS" in result
        io_passes = 2 if args.warm_reset else 1
        if args.rebase and (result.count(b"SDA_LIVE_PASS") != io_passes
                            or result.count(b"SDA_TABLE_PASS") != io_passes
                            or b"SDA_LIVE_FAIL" in result or b"SDA_TABLE_FAIL" in result):
            raise RuntimeError(f"live SDA/descriptor ownership failed: {log}")
        if args.cds_cache_case:
            trace = (scratch / (name + ".scan")).read_bytes()
            expected = b"CDS_CACHE_FAIL" if args.cds_cache_negative else b"CDS_CACHE_PASS"
            rejected = b"CDS_CACHE_PASS" if args.cds_cache_negative else b"CDS_CACHE_FAIL"
            if trace.count(expected) != io_passes or rejected in trace:
                raise RuntimeError(f"CDS cache publication check failed: {trace!r}")
        if args.umb_ems and name == "emm-high" and result.count(b"UMB_EMS_IO_PASS") != io_passes:
            raise RuntimeError(f"EMS/UMB I/O isolation failed: {log}\n{result.decode(errors='replace')}")
        if args.umb_ems and name == "emm-high" and result.count(b"DMA_PROGRAM_PHASE_PASS") != io_passes:
            raise RuntimeError(f"DMA mask/register sequence failed: {log}\n{result.decode(errors='replace')}")
        if args.umb_read and (result.count(b"UMB_FILE_READ_PASS") != io_passes
                              or re.search(rb"UMB_FILE_READ_[^\r\n]*FAIL", result)):
            raise RuntimeError(f"direct memory I/O failed: {log}\n{result.decode(errors='replace')}")
        if ansi_enabled and (b"BIOS_ANSI_RESIDENT_PASS" not in result or b"BIOS_ANSI_RESIDENT_FAIL" in result):
            raise RuntimeError(f"ANSI resident placement/behavior failed: {log}\n{result.decode(errors='replace')}")
        if args.warm_reset and result.count(b"BIOS_WARM_RESET_READY") != 1:
            raise RuntimeError(f"reset marker count was not exactly one: {log}")
        if args.stale_cds_control and high:
            if b"BIOS_PUBLIC_CONTROL_READY" not in result or b"BIOS_LOW_BOOT_FAIL" not in result:
                raise RuntimeError(f"stale CDS control did not reach explicit rejection: {log}")
        if args.stale_bds_control:
            if b"BIOS_PACKED_GRAPH_CONTROL_READY" not in result or b"BIOS_LOW_BOOT_FAIL" not in result:
                raise RuntimeError(f"stale BPB control did not reach explicit rejection: {log}")
        if upper_control:
            for marker in (b"BIOS_UPPER_CONTROL_READY", b"BIOS_UPPER_CONTROL_CLEAN", b"BIOS_LOW_BOOT_FAIL"):
                if marker not in result:
                    raise RuntimeError(f"upper-table control missed {marker!r}: {log}")
        if (passed == negative or (passed and b"BIOS_LOW_BOOT_FAIL" in result)
                or (name.startswith("live-") and b"BIOS_LIVE_READY" not in result)):
            raise RuntimeError(f"FAIL {name}: {log}\n{result.decode(errors='replace')}")
        if args.rebase and (b"INT21_FCB_PASS" not in result or b"INT21_SYSTEM_PASS" not in result
                            or re.search(rb"INT21_[^\r\n]*FAIL", result)):
            raise RuntimeError(f"FCB/system regression with relocated tables: {log}")
        if args.share and b"INT21_COMPAT_PASS" not in result:
            raise RuntimeError(f"SHARE/NLSFUNC compatibility did not pass: {log}")
        if args.share and result.count(b"INT21_FCB_PASS") != 2:
            raise RuntimeError(f"FCB contracts must pass both before and after compatibility probes: {log}")
        if args.rebase and not negative:
            if name == "emm-high" and sft_paras + fcb_paras <= 74 and not args.fail_table_allocation:
                if b"BIOS_UPPER_ACCESS_PASS" not in result:
                    raise RuntimeError(f"upper-table accessibility was not checked: {log}")
            placement = None
            if not high:
                placement = "LOW"
            elif args.buffers in (1, 15, 36):  # 36 fill the HMA
                placement = "HIGH"
            elif args.buffers == 37:
                placement = "HIGH" if args.fail_reservation else "MIXED"
            elif args.buffers == 99 or (args.buffers == 40 and not args.fail_reservation):
                placement = "MIXED"
            if placement and f"BIOS_BUFFERS_COUNT_OK {placement}".encode() not in result:
                raise RuntimeError(f"wrong buffer placement, expected {placement}: {log}")
        print(f"PASS {name}: {log}", flush=True)
        if args.scan:
            scan_path = scratch / (name + ".scan")
            if high and not args.fail_reservation:
                from report_bios_rebase_scan import report
                report(scan_path, ROOT / "src/DOS/MSDOS.MAP", scratch / "msBIO.map",
                       scratch / (name + "-scan.md"))
                if args.buffers_before_himem is not None:
                    from report_bios_rebase_scan import records
                    from report_dos_bios_residency import parse_map
                    segments, _ = parse_map(scratch / "msBIO.map")
                    init = segments["SYSINITSEG"]
                    init_base = init.paragraph * 16 + init.offset
                    _, offset, data = records(scan_path.read_bytes())["I"]
                    def value(symbol, width=2):
                        start = manifest["symbols"][symbol] - init_base - offset
                        if not 0 <= start <= len(data) - width:
                            raise ValueError("boot-plan field outside captured SYSINIT")
                        return int.from_bytes(data[start:start + width], "little")
                    plan = {symbol: value(symbol, width) for symbol, width in (
                        ("HMAPLANBUFFERS", 2), ("HMAPLANSLOTSIZE", 2),
                        ("HMAPLANCACHEBYTES", 2), ("HMAPLANVALID", 1), ("BUFFERS", 2))}
                    buckets = 1 if args.buffers < 30 else args.buffers // 15
                    expected = dict(HMAPLANBUFFERS=args.buffers, HMAPLANSLOTSIZE=532,
                                    HMAPLANCACHEBYTES=args.buffers * 532 + buckets * 8,
                                    HMAPLANVALID=1, BUFFERS=args.buffers_before_himem)
                    if args.invalid_buffer_plan:
                        expected.update(HMAPLANCACHEBYTES=0, HMAPLANVALID=0)
                    if plan != expected:
                        raise RuntimeError(f"frozen boot cache plan mismatch: {plan} != {expected}")
                    cursor = value("HMABIOSEND")
                    probe_offset = manifest["symbols"]["HMASERVICEPROBERESULTS"] - init_base - offset
                    if not 0 <= probe_offset <= len(data) - 15:
                        raise ValueError("HMA service results outside SYSINIT snapshot")
                    probes = [struct.unpack_from("<BH", data, probe_offset + index * 3)
                              for index in range(5)]
                    valid = bool(plan["HMAPLANVALID"])
                    candidate_fits = valid and cursor + 1672 + plan["HMAPLANCACHEBYTES"] + 4898 <= 0xfff0
                    wanted = [(0, cursor + 1672) if candidate_fits else (1, 0xdead),
                              (1, 0xdead), (1, 0xdead),
                              (0, 0x11) if valid else (1, 0xdead), (1, 0xdead)]
                    if probes != wanted:
                        raise RuntimeError(f"HMA service preflight mismatch: {probes} != {wanted}")
                    _, dos_symbols = parse_map(ROOT / "src/DOS/MSDOS.MAP")
                    if cursor != dos_symbols["SYSBUF"] + manifest["embedded_payload_bytes"]:
                        raise RuntimeError("preflight changed the committed BIOS cursor")
                    (scratch / (name + "-hma-plan.json")).write_text(json.dumps(plan, indent=2) + "\n")
                    print(f"PASS immutable HMA cache plan: {plan}", flush=True)
                    (scratch / (name + "-hma-preflight.json")).write_text(json.dumps(probes) + "\n")
                    print(f"PASS HMA service preflight: {probes}", flush=True)
            elif EMM386_REPORT.sub(b"", scan_path.read_bytes()):
                raise RuntimeError("inactive boot unexpectedly recorded an activation census")


if __name__ == "__main__":
    main()
