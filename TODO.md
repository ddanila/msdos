# Open work

1. Implement retail-compatible DriveSpace, including compressed-volume support
   throughout the system. An explicit extended format may follow.
2. Complete the DWED-based EDIT replacement following
   [its implementation gates](dwed/docs/EDIT-PLAN.md). The source-build
   instructions are in [BUILD.md](dwed/docs/BUILD.md). Remaining work includes
   [alternative-store qualification](dwed/docs/ALTERNATIVE-STORES.md), full-command memory
   limits, remaining runtime qualification, and distribution promotion as EDIT.
3. Treat QBASIC, AccessDOS, the Microsoft Network Client, and remaining
   DOS 6 locale packs as independent epics.
4. Fix the write-behind mode of SMARTDRV (`SMARTDRV C+`). It returns wrong
   sectors and corrupts FAT12 and FAT16 hard disks under ordinary file
   creation and deletion in QEMU. The default and write-through modes pass the
   same test.

[DOS622_GAPS.md](DOS622_GAPS.md) defines product scope and non-goals;
[DOS5_GAPS.md](DOS5_GAPS.md) records inherited compatibility limits.
[Windows 95 acceptance](tests/WINDOWS95-SETUP.md) describes the external-media
checks and their remaining validation scope.

Use the local release gates in [ARCHITECTURE.md](ARCHITECTURE.md).
