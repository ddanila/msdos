# MS-DOS development plan

## Independent XMS support for 8086-class machines

Investigate an optional extension for real-mode DOS programs that use XMS
on machines without AT-style extended memory. Start with an 8088 or 8086
and an EMS board. The ES-1842 (EC-1842) offers a second, distinct case:
its memory controller can reach physical RAM above 1 MB.

Develop our own implementation from the specifications, hardware documentation
and observable behavior. Use the projects below as references for capabilities,
failure cases and comparisons. Do not import their code or require their drivers
as part of the solution.

### Findings

The [XMS 2.0 specification](https://github.com/neozeed/himem.sys-2.06/blob/main/spec/xms.txt)
lets a client allocate a block by handle and move data by offset. A driver
can implement those operations over banked memory. Locking a block requires
a stable linear address. A temporary EMS window cannot provide that guarantee.
HMA availability, A20 control and UMB allocation also need separate checks.
An XMS version alone establishes none of these capabilities.

| Reference | What matters for our design |
| --- | --- |
| [EXMS86](https://mateusz.fr/exms86/) and [field reports](https://www.vogons.org/viewtopic.php?t=107428&start=160) | XMS 2.0 over EMS 3.2 works on XT-class systems. Mixed EMS/XMS use deserves explicit testing. Reusing the page frame for UMBs changes what other clients can safely do. |
| [XMSSC](https://github.com/jdredd87/DOSBridge/tree/main/server/extras/xmssc) | Maps XMS blocks to EMS handles, saves and restores mappings, and handles buffers inside the page frame. It supports generic EMS and direct PicoMEM access, forwards UMB calls and refuses unsupported locks. Its PKZIP test disables native EMS to force the XMS path. |
| [AST REX.SYS, appendix E.3](https://minuszerodegrees.net/manuals/AST/Cards/AST%20Rampage%20-%20User%27s%20Manual%20-%20Fourth%20Edition%20%28January%201987%29.pdf#page=96) | Historical precedent for serving BIOS extended-memory calls from expanded memory. This predates the XMS interface. |
| [ECXMS](https://github.com/EC1842/ECXMS) and [ES-1842 technical reference, section 18.4](https://github.com/EC1842/Tech_ref/blob/main/EC1842_reference.md) | The BIOS reports capacity through INT 15h/AH=88h and moves blocks through AH=87h. ECXMS normally uses the KA1843VG1 controller directly and uses BIOS moves under M286. It supports linear locks without offering DOS a usable HMA. |
| [XMMx86](https://github.com/jfabienke/xmmx86) | A hybrid manager can migrate a banked block to linear RAM on lock if sufficient RAM exists. Its 8086 tier excludes extended-memory blocks. |
| [PCE](https://github.com/retrohun/pce/blob/master/src/arch/ibmpc/xms.c) | An emulator can supply XMS from host memory. Disable such services when testing whether our own driver handles the guest hardware. |

[Early HIMEM versions](https://www.os2museum.com/wp/himem-sys-unreal-mode-and-loadall/)
used BIOS block moves before adding CPU-specific paths for 386 big real mode
and 286 LOADALL. Our [HIMEM BIOS move tests](tests/HIMEM-A20-MOVE.md)
already cover A20 preservation on the AT. The ES-1842 needs its own checks
for address translation, reserved memory and BIOS error reporting.

### Proposed investigation

1. **Define the minimum interface.** Specify XMS discovery, free-space queries,
   allocation, resize, release, handle information and moves. Document failure
   results for unavailable services. Compare a separate driver with extending
   HIMEM before choosing packaging. Preserve the [production memory profile](MEMORY.md).
2. **Prove the generic EMS path.** Start with LIM EMS 3.2 calls. Test moves in
   both directions and between handles, odd offsets, 16 KB page crossings,
   overlap and buffers inside the frame. Verify existing EMS mappings and
   data after success and injected failures. Check exhaustion, failed resize
   and cleanup. Count shared EMS and XMS capacity only once.
3. **Verify real clients.** On an emulated XT with an EMS board, compare
   an XMS-only workload with a mixed EMS/XMS workload. Candidates include
   RAMDRIVE /E, SMARTDRV and PKZIP with its own EMS path disabled. Confirm
   actual XMS calls and exact output bytes. Check coexistence with a UMB-only
   provider and safe refusal when another XMS allocator owns the memory.
4. **Evaluate other hardware separately.** Validate ES-1842 BIOS transfers
   against documented hardware before considering direct controller access.
   Measure generic EMS performance before adding board-specific optimizations.
   Leave hybrid allocation, page-frame UMB reuse and XMS 3.0 extensions open
   until the basic path is qualified.

This is a research proposal. It does not change the
[DOS 6.22 baseline](DOS622_GAPS.md) or imply support for DOS=HIGH, EMM386
or protected-mode software on an ordinary XT.
