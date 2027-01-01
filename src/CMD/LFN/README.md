# LFN.EXE

This experimental resident extension gives real-mode applications access to
VFAT directory records on local FAT12 and FAT16 media. Boot the image from
`make extras-floppy`, or build with `make lfn` and run `src/CMD/LFN/LFN.EXE`
once inside DOS. Reboot to unload it. Use the matching DOS kernel, which
skips VFAT slots when searching for a volume label.

## Application interface

The supported subset follows the [INT 21h long filename interface](https://fd.lod.bz/rbil/interrup/dos_kernel/21714e.html).
Set carry before calling. Unsupported operations return carry set and
AX=7100h. Conventional DOS calls still use short names.

| AX | Operation |
| --- | --- |
| 7139h, 713Ah, 713Bh, 7147h | Create, remove, change and query directories |
| 7141h, 7156h | Delete one file, rename |
| 7143h, BL=0, 1 and 3 to 8 | Get/set attributes, and the dates of the last write, last access and creation |
| 714Eh, 714Fh, 71A1h | Find first, find next, close a search |
| 7160h | Translate paths between short and long forms |
| 716Ch | Extended open, create and replace using DOS handles |
| 71A0h | Query volume support and name limits |

Paths use the active OEM code page. The conversion tables cover 437, 850,
866 and 775. Other pages use ASCII. Names that cannot be represented are
shown by alias. Searches match both forms with `*` and `?`, following the
DOS rules for `*.` and surplus question marks. They never report volume
labels, and a search for labels alone is unsupported. Trailing dots and
spaces in a name are ignored. 716Ch passes the names of character devices to
DOS. Paths through a JOIN return AX=7100h, so that applications fall back to
conventional calls. The packed
date format uses FAT timestamps. FILETIME conversion treats the DOS clock
as wall time without a time-zone correction.

## Storage and limits

Use backed-up, single-user test images. The extension requires 512-byte
sectors and matching on-disk and kernel drive layouts. Do not combine it
with redirected drives, write-behind disk caches other than SMARTDRV, concurrent writers, other LFN
providers or live media changes. The extension does not implement FAT32,
Windows sharing semantics, arbitrary Unicode, or a long-name command
interpreter. The translated short path still has to fit DOS path limits.

DOS owns cluster allocation, open handles and sharing checks. The extension
flushes DOS buffers before reading directory sectors, validates VFAT
sequence numbers and checksums, and stages directory changes with a
readback check before writing. Growing a directory can require temporary
empty files. Highly fragmented directories can run out of usable slots.
During a call critical errors fail without a prompt and Ctrl-C is ignored.
Data that an application wrote earlier is flushed first, with the usual prompt.
Eight searches can be open at once. They are released when their program
ends. Sector rollback on an I/O failure is best effort. A power loss or media
error during a write can leave unused name slots, or two entries for one file
that was being renamed. Remove one with care: both refer to the same data.

A new read-only file gets its attribute when the application closes it.

Use LFN-aware applications for renames and deletions. Legacy software
changing only the short entry can leave orphaned name slots. Renaming an open
file, or setting its dates by name, is refused with a sharing violation. Avoid moving open files with
function 56h and using disk repair tools that discard VFAT entries.

## Verification

Run `make deploy` and then `make test-lfn-qemu`. The test uses disposable
FAT12 and FAT16 media, a DOS probe, and independent mtools checks. Set
`FLOPPY_IMAGE` to replace the boot fixture. If installed, fsck.fat also
checks the FAT12 result. The FAT16 fixture contains an intentionally broken
name checksum. A second script covers edge cases such as devices, wildcards,
JOIN, critical errors, a full root directory, other code pages and the logical
B: drive of a single-floppy machine.

`make test-lfn-stress-qemu` runs random operations, also with SHARE and with
SMARTDRV. The raw disk is compared with the expected tree after every operation,
and every single write is treated as a possible power failure that must not lose
a file. Some runs inject write errors. With SMARTDRV, also with delayed writes
(`SMARTDRV C+`), only the final disk is compared. Delayed writes that have not
reached the disk are lost in a power failure, with or without this extension.

For the optional application test, provide a locally built release package.

```sh
make test-lfn-vc-qemu VC_ZIP=/path/to/vc49910.zip
```

The test boots the packaged file manager on a copy of the DOS floppy.
It checks a host-created long name on screen, creates a file with spaces
using Shift-F4, searches with Alt-F7, and compares the saved bytes.
