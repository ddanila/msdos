# DWED editor qualification

[Coverage guide](COVERAGE.md)

## Build and run the overlay

The DWED overlay and package checks are optional. Run these commands from
the repository root with a fresh editor output directory.

```sh
make deploy
python3 dwed/tools/build.py --tests
make test-dwed-qemu
make test-dwed-package
```

See [the pinned toolchain](../dwed/docs/BUILD.md) for prerequisites.
If building with `--output PATH`, pass `DWED_BUILD=PATH` to both test targets.
The QEMU test copies the deployed DOS floppy privately and checks exact saved/backup bytes
in LOW and HIGH/UMB, including disk-full and read-only-file failures. Failure
checks require an error dialog, retained edits and the dirty-buffer exit prompt.
A backup-document case checks the alternative backup name, and temporary-file
collision checks protect another editor's save. The source-built launcher is
also checked for external-command execution, drive/directory restoration,
session resume, recursive-launch refusal and locating the overlay from another
directory. Shared-writer fault injection and editor error flows are described
below. Read-only media, interrupted recovery, remaining file/menu qualification
and full EDIT distribution remain
[implementation gates](../dwed/docs/EDIT-PLAN.md).

## Text, keyboard and menus

The DWED text cases assert exact bytes for CRLF/LF/CR, final-newline state,
tabs, high-bit characters, empty/new documents and the physical-line boundary.
They also check whitespace-preserving splits and final-newline removal.
Long-line, mixed-newline and control-byte rejection cases verify that editing
and saving afterwards leave the rejected source and its backup unchanged.
These are conventional-memory tests; alternate stores remain
[open](../dwed/docs/TEXT-FORMAT.md). Clipboard and tab-display coverage are
described below.

The keyboard cases additionally run the source-built `KEYTEST` probe in LOW
and HIGH. It checks encoded BIOS modifiers, plain-key controls and an actual
queued Ctrl-End after modifier release. Editor interaction then checks
Ctrl-End navigation, Backspace at EOF and Ctrl-S saving through the normal
event dispatcher.

The menu cases check the top menu bar, Save through F10 navigation and Alt-F,
selection-preserving Copy/Paste and cancellation, and bar restoration after
cancelling Open through both menu and F3. Additional mouse/display combinations,
broader command and undo qualification remain [open](../dwed/docs/MENUS.md).

The [dialog scenarios](dwed_dialog_scenarios.py) run Save/Discard/Cancel through
Close and Exit, cancelled Save As, unnamed-document saving, Save All cancellation,
overwrite acceptance/refusal and disk-full handling. Startup/resume cases also
protect an existing NONAME.TXT. Assertions cover dirty-state retention, actual
destination/backup bytes and completion without a second Exit request. The
full suite uses the same build for these and the earlier editor regressions.

## Undo, clipboard and display

The DWED undo-journal probes replay grouped line deltas against an independent
text model in LOW and HIGH/UMB. They cover branching, eviction, saved-state
checkpoints, independent documents, byte payloads, cursor state, and forced
capacity/heap-reserve failures with rollback and heap accounting. These isolate
the journal contract; the storage and editor layers have separate tests below.

The DWED storage-replay probes apply undo journal groups to the real
conventional-memory backend in LOW and HIGH/UMB and compare every line with a
separate text model. They verify allocation/preimage/ordinal failure rollback
(in both replay directions), node identity, links, numbering, empty chains and
heap recovery. The generated [storage report](../dwed/docs/undo-storage-milestone.json)
includes a negative control with rollback disabled. Swap/XMS replay remains
separate qualification work.

The live DWED undo scenarios exercise keyboard/menu undo and redo, grouped
splits/joins and selection edits, paste, indentation, line movement, branching,
save checkpoints and independent document windows. A large cut that exceeds
the history capacity must leave the file and existing backup unchanged. The
storage probe also aborts a live mutation inside a far callback and checks
allocation-free rollback and redo retention. See the generated
[live undo report](../dwed/docs/undo-live-milestone.json) and
[remaining qualification](../dwed/docs/UNDO.md).

The [clipboard scenarios](dwed_clipboard_scenarios.py) check exact pasted
bytes and undo/redo, rejected imports retaining the previous clipboard,
whole-selection capacity checks, destination line limits, valid newline
replacement between long lines, and disk-full exports retaining both old
files. The source-built CLIPTEST probe adds bounded parser and simulated host
transfer checks, guarded read-only/empty imports, backup bytes and actual
replacement replay in LOW/HIGH. See the [clipboard contract](../dwed/docs/CLIPBOARD.md)
and [generated report](../dwed/docs/clipboard-milestone.json). Host simulation
does not establish interoperability with Windows or DOSBox.

The [tab scenarios](dwed_tab_scenarios.py) inspect VGA bytes, selection
attributes and BIOS cursor positions for configured tab stops, scrolling and
vertical movement across short lines. Editing cases verify saved bytes and
undo/redo for literal Tab insertion, overwrite, mixed-prefix unindent and
rejected full-line insertion or block indentation.
TABTEST compares geometry with an expanded array model and exercises real editor
commands and direct mouse events in LOW/HIGH. See the [text-cell contract](../dwed/docs/TEXT-CELLS.md)
and [generated report](../dwed/docs/text-cells-milestone.json). The real-driver
and monochrome evidence is described below; additional driver/display
combinations remain outside those matrices.

The [monochrome scenarios](dwed_mono_scenarios.py) check BIOS mode 7 through
monochrome VRAM, including readable attributes, disabled-command markers,
selection, menus, About and saved bytes. A missing BIOS row-count case checks
the legacy-height fallback. The [real mouse scenarios](dwed_mouse_scenarios.py)
use the pinned CuteMouse fixture and QEMU PS/2 motion for menu clicks, tab
selection, popup cancellation and transactional Cut/Paste undo/redo. A passive
[INT 33h observer](dwed_mouse_telemetry.asm) records actual driver responses.
Prepare the fixture with `python3 tests/prepare_dwed_mouse.py` and pass
`DWED_MOUSE_DRIVER=out/dwed-mouse-fixtures/ctmouse-extracted/ctmouse.exe` to the
DWED gate to include those cases. The real-driver cases also operate save and
replacement confirmation buttons, verify ignored clicks and cancelled drags,
retain text selection after Cancel, and inspect keyboard-focus attributes in
colour and monochrome modes. See the
[dialog evidence](../dwed/docs/dialog-input-milestone.json) and
[qualification scope](../dwed/docs/DISPLAY-MOUSE.md)
and [generated report](../dwed/docs/display-mouse-milestone.json).

## Save failures and recovery

The DWED SAVETEST probe injects write, commit, close, rename and cleanup
failures into the real DOS save path. It checks both rollback generations,
retained payloads, temporary-handle ownership and collision protection. The
[editor fault scenarios](dwed_save_fault_scenarios.py) use a resident
[DOS injector](dwed_save_fault.asm) to verify dirty-buffer retention and
Cancel/Retry/Discard after actual Save failures. The preceding editor build
loses its previous backup in the rename negative control. See the
[save contract and remaining recovery gates](../dwed/docs/SAVE-TRANSACTION.md)
and [generated evidence](../dwed/docs/save-fault-milestone.json).

The [save lifecycle scenarios](dwed_save_lifecycle_scenarios.py) hold close,
rollback and cleanup faults active across actual editor commands. They check
that new saves cannot discard transaction ownership, other document lifetimes
do not lose it, and Exit/Close/external-command cancellation returns to the
editor. Retrying after fault release and explicitly keeping closed recovery
files verify the resulting destination, temporary and backup bytes. SAVETEST
also checks ownership through both document and clipboard writer returns, path
overflow rejection and completing a save after the current directory changes.
See the [session recovery contract](../dwed/docs/SAVE-RECOVERY.md) and
[generated qualification](../dwed/docs/save-lifecycle-milestone.json).

The [interrupted-save scenarios](dwed_save_cut_scenarios.py) stop QEMU after
selected successful DOS replacement operations, inspect all surviving file
bytes and reboot the same private images. RECVTEST then validates the persistent
record and its payload in a fresh DOS instance. SAVETEST also injects record
creation, short-write, commit, close and cleanup errors; editor scenarios retain
ownership across a persistent record-close failure. See the
[record format and limits](../dwed/docs/SAVE-JOURNAL.md) and
[generated evidence](../dwed/docs/save-journal-milestone.json). A further editor
boot now offers verified contents as an unsaved document and checks edit/undo
and explicit-save behavior.

The [startup recovery scenarios](dwed_recovery_scenarios.py) cover damaged or
mis-sized records, bad paths, normalized directory aliases, corrupt payloads,
read-only file attributes and text-byte preservation. The
[read injector](dwed_read_fault.asm) exercises read errors, a premature EOF after
a partial read, and persistent close failure with guarded exit/save and retry.
The previous editor fails the startup-recovery negative control. See the
[startup recovery contract](../dwed/docs/STARTUP-RECOVERY.md) and
[generated qualification](../dwed/docs/save-discovery-milestone.json). These
startup scenarios do not establish read-only media or torn-sector interruption
behaviour; the following gates cover cleanup and memory refusal.

Recovery cleanup scenarios check installed-payload verification, confirmation,
cancellation, retained-backup refusal, post-confirmation read failure and
retryable journal deletion failure. See the
[cleanup contract](../dwed/docs/RECOVERY-CLEANUP.md) and
[qualification record](../dwed/docs/recovery-cleanup-milestone.json).

New journal records fingerprint the parked previous backup. Save probes inject
backup-verification open/read/seek/close failures, while interruption probes
validate the fingerprint independently after reboot. Cleanup checks matching,
changed and read-only older generations and keeps legacy records conservative.
See the [current-format evidence](../dwed/docs/backup-fingerprint-milestone.json).

Later-save recovery cases edit a recovered document and verify confirmed cleanup,
keep followed by another save, Save As, read-only cleanup targets, failed saves,
legacy backup refusal and errors during post-confirmation verification. A
saved-copy read corruption must prevent deletion even when the original journal
and temporary remain valid. Saving unchanged recovered contents over a cleanup
target through a dot-directory alias must also refuse cleanup. The memory probe
checks allocation refusal and release for the per-document recovery association.
See [later-save evidence](../dwed/docs/saved-recovery-milestone.json).

## Search, addons and tables

The [search/replacement scenarios](dwed_search_scenarios.py) exercise distinct
menu and shortcut actions, found selections, case-sensitive and ASCII-insensitive
matching, literal spaces, deletion, Skip/Stop/All, and Find Next after replacement.
Exact saved bytes and undo/redo checkpoints cover growth, no-ops, line-length
refusal after an accepted match, and undo-capacity rollback. See the
[search contract](../dwed/docs/SEARCH-REPLACE.md) and
[generated evidence](../dwed/docs/search-replace-milestone.json).

The [addon scenarios](dwed_addon_scenarios.py) exercise checked ASCII and calculator
insertion, selection replacement/cancellation, line boundaries, unsupported
control bytes, saved-file reopening and undo/redo. Calculator cases cover radix
editing, zero-divisor retry, signed edge values and bitwise operations. Selected
monochrome cases inspect focus attributes. See the
[addon contract](../dwed/docs/ADDONS.md) and
[generated evidence](../dwed/docs/addon-safety-milestone.json).

The [table scenarios](dwed_table_scenarios.py) check field and row navigation,
adjacent borders, physical-line boundaries, and stopping at the last row.
Typing at each destination verifies the caret through exact saved bytes;
undo/redo and the original backup are also checked. See the
[table contract](../dwed/docs/TABLES.md) and
[generated evidence](../dwed/docs/table-navigation-milestone.json).
The [row scenarios](dwed_table_row_scenarios.py) cover continuation rows,
trailing whitespace, tab alignment, single/double borders, full physical lines,
and selection precedence. The tab probe forces early allocation refusal and
undo-capacity refusal after changing the old row, then checks rollback and retry.
See [row evidence](../dwed/docs/table-row-milestone.json).

## Memory pressure and indentation

The DWED memory probe repeatedly refuses oversized ordinary loads and recovery
while preserving a dirty document and verifying heap reclamation. It also
fills memory with real documents, checks failed New/Open ownership, releases
documents and retries. Startup exhaustion cases check that the error can be
dismissed and editing/saving continues without replacing the rejected source.
See [the memory contract](../dwed/docs/LOAD-MEMORY.md) and
[generated evidence](../dwed/docs/load-memory-milestone.json). This covers
document-induced exhaustion in the DOS store, not every UI allocation or
minimum-memory machine startup.

Screen-memory scenarios fragment the heap and verify nonallocating menu-error
reporting, unchanged dirty text and snapshot ownership, and successful retry.
DOS-screen scenarios repeatedly return from the console to an unsaved document
and verify exact saved bytes. See the [screen memory contract](../dwed/docs/SCREEN-MEMORY.md)
and [qualification record](../dwed/docs/screen-memory-milestone.json).
Runtime list-memory scenarios exhaust temporary menu-data allocations, check
partial source-tree cleanup, and reject an oversized menu before size wrapping.
Normal list UI scenarios navigate to and edit another procedure. See the
[list-memory contract](../dwed/docs/LIST-MEMORY.md) and
[qualification record](../dwed/docs/list-memory-milestone.json).

`test_dwed_startup_memory.py` uses a test-only TSR to constrain contiguous DOS
memory before launching the unmodified build. It verifies controlled startup
refusals and successful edit/save controls while checking source and backup
preservation. The [startup contract](../dwed/docs/STARTUP-MEMORY.md) and
[qualification record](../dwed/docs/startup-memory-milestone.json) delimit the
measured boundary; this does not establish minimum RAM for all commands.

DWED Enter/autoindent cases verify exact saved bytes when mixed tabs/spaces
precede a split whose suffix also begins with whitespace. TABTEST checks every
cursor boundary of representative and full-length lines, with undo/redo byte,
cursor and saved-state assertions. The prior editor fails the saved-byte
negative control. See [the Enter contract](../dwed/docs/AUTOINDENT.md) and
[generated evidence](../dwed/docs/autoindent-milestone.json). Table-row insertion
is outside these checks.

## External media, legacy CPUs and packaging

The DWED harness can run the same editor and probes with an explicit external
boot floppy and matching memory-manager files. It records input hashes and
guest VER output. [Reference-media preparation](prepare_dwed_reference.py)
verifies the core files before making a boot-only private copy. See the
[Microsoft DOS procedure](../dwed/docs/MICROSOFT-DOS.md) and
[qualified case report](../dwed/docs/microsoft-dos-milestone.json). Commercial
binaries remain local; this is functional qualification rather than a timing
or memory-usage comparison.

The [DWED legacy CPU runner](test_dwed_legacy_dosbox.py) boots DOS in explicit
DOSBox-X CPU models. A [guest probe](dwed_cpu_probe.asm) checks CPU semantics;
editor probes exercise text, undo, save failure and memory refusal, followed by
a [BIOS-keyboard sequence](dwed_legacy_keys.asm) through the actual launcher.
Saved bytes, backup and completion markers are checked after the emulator exits.
See the [qualification boundary](../dwed/docs/LEGACY-CPU.md) and
[generated report](../dwed/docs/legacy-cpu-milestone.json). This does not replace
86Box acceptance with real IBM BIOS ROMs.

DWED protected-media cases attach an actual write-protected QEMU floppy with
ordinary file attributes. They verify the editor error, unsaved-buffer retention,
Save As to writable storage, unchanged protected image, and INT 24h vector
restoration after exit. The previous build reaches DOS's Abort/Retry/Fail prompt.
See [critical-error handling](../dwed/docs/CRITICAL-ERRORS.md) and
[generated evidence](../dwed/docs/critical-errors-milestone.json), including the
same protected-media cases on Microsoft DOS. Physical media failures remain
outside this emulated boundary.

[DWED help scenarios](dwed_help_scenarios.py) open current About and Recovery
content, page forward and backward through the embedded license, and return to
a dirty document before saving. They run in LOW, HIGH/UMB and monochrome mode.
See [embedded help behavior](../dwed/docs/HELP.md) and
[generated evidence](../dwed/docs/help-milestone.json). This does not establish
help allocation safety on exhausted or fragmented heaps.

The [EDIT package check](test_dwed_package.py) verifies archive reproducibility,
DOS filenames, preserved license text, input fingerprints and refusal to replace
existing output. `--package` installs the complete staged tree in QEMU and uses
EDIT.COM, including outside-directory startup, external commands and restarted
recovery. See [packaging](../dwed/docs/PACKAGE.md) and
[generated evidence](../dwed/docs/package-milestone.json). The package remains a
development artifact until the release gates are complete.


The [DWED IBM AT runner](test_dwed_286_86box.py) boots a private floppy with IBM
AT BIOS and a verified development EDIT package. It checks CPU and HMA state,
text/indentation assertions and BIOS-keyboard edit/save behavior, requiring exact
saved and backup bytes after a flushed guest completion signal. The generated
[BIOS report](../dwed/docs/ibmat-bios-milestone.json) records the exercised mode
and artifact provenance; unrecorded modes and physical hardware remain open.

The [HIGH-mode investigation](../dwed/docs/ibmat-high-investigation.json)
records the earlier packaged-editor startup failure, traced to HIMEM losing A20
across a BIOS block move. The [A20 regression](HIMEM-A20-MOVE.md) checks both
physical gate states and BIOS carry/interrupt-flag results with a synthetic BIOS
under DOS LOW. The [qualified HIGH run](../dwed/docs/ibmat-high-a20-milestone.json)
uses IBM AT BIOS and the unchanged editor package with the repaired HIMEM.
The runner records the last guest stage and failure status; a partial probe
result does not establish a passing editor run.

## Allocation and memory transfers

The DWED [allocation source review](../dwed/docs/ALLOCATION-REVIEW.md) records
the local unit dependency closure and explicit heap allocation sites, including
vendored dependencies. Its inventory detects stale source snapshots; it is not
a control-flow proof. The [current memory report](../dwed/docs/current-memory-milestone.json)
records startup refusal, safe first-edit refusal, and successful editing/saving
under the contiguous DOS memory cap. The harness observes the edit result before
sending Save, preserving an existing backup when the edit is refused.

The DWED XMS allocation probe installs a test-only driver entry point before
the EXMS unit initializes. It compares requested sizes with page counts under
varied incoming CL values, checks ordinary and SXMS function selection, and
checks failed allocations return no handle. Unrelated multiplex services are
chained and the original vector is restored before the normal editor runs.
See [allocation-size evidence](../dwed/docs/xms-allocation-milestone.json).
This checks the wrapper's request construction, not real SXMS driver behavior.

The DWED transfer probes verify source-preserving EMS copy, ordinary/SXMS move
descriptors and transfer error statuses using isolated driver shims. Real-driver
probes verify patterned round trips and freed-handle refusal with HIMEM and
EMS-enabled EMM386. See [the transfer contract](../dwed/docs/EXTENDED-TRANSFERS.md)
and [generated evidence](../dwed/docs/transfer-status-milestone.json). Cache
consumers still require end-to-end failure qualification.

The DWED cache probe runs with the real XMS driver and injects partial transfers,
short DOS writes, failed seek/close, combined cache/disk failure and scratch
allocation exhaustion. It verifies retained dirty owners and cursor state,
retry, complete saved bytes, and writes beyond cache capacity. The old cache
and buffered-file implementations provide negative controls. See
[cache evidence](../dwed/docs/cache-safety-milestone.json); higher-level callers
remain subject to the [remaining review](../dwed/docs/EXTENDED-TRANSFERS.md).

## Sessions and backing stores

The DWED session probe invokes the external-command handler under checkpoint
write, short-write, commit, close, rename, and recovery-record failures. It
checks retained documents and checkpoint bytes, persistent cleanup ownership,
and independent document-save ownership. The host exercises the cleanup dialog
and successful launcher resume separately. See the [session contract](../dwed/docs/SESSION-SAFETY.md)
and [qualification evidence](../dwed/docs/session-safety-milestone.json).

The DWED metadata probe verifies complete configuration publication and resume
record validation through checked DOS reads. It injects read, seek, open,
close, EOF/size, and deletion failures, checks retained checkpoint bytes and
read ownership, and exercises allocation failure and line boundaries. Later
document failures retain earlier restored documents and the checkpoint. See
[the reader contract](../dwed/docs/METADATA-READERS.md) and
[qualification evidence](../dwed/docs/metadata-reader-milestone.json).

The DWED database probe checks DBB/DBM header and buffered-file ownership after
repeated close-time DOS failures and scratch-memory exhaustion. It verifies
record bytes after continued use, retry, and reopening, plus temporary-file
retention and discard. See [the alternative-store scope](../dwed/docs/ALTERNATIVE-STORES.md)
and [close evidence](../dwed/docs/database-close-milestone.json). These checks
do not establish transactional editing with an alternative store.

The DWED temporary-file probe forces name collisions without modifying the
occupied file, creation and allocation refusal, and repeated deletion errors.
It checks actual handle-number reuse, heap release, database ownership through
cleanup, and correct erase status. See [the temporary-file contract](../dwed/docs/TEMPORARY-FILES.md)
and [qualification evidence](../dwed/docs/temporary-file-milestone.json).

The DWED database-open probe verifies non-destructive DBB/DBM initialization,
header and block bounds, preserved DOS errors, short reads, missing files, and
allocation refusal. Read or validation failures combined with close refusal
retain cleanup ownership without writing an invalid header. See
[the initialization contract](../dwed/docs/DATABASE-INITIALIZATION.md) and
[qualification evidence](../dwed/docs/database-open-milestone.json).

The DWED record-read probe checks atomic destination publication across backing
file read and seek failures, positive short reads, premature EOF, and allocation
refusal. It checks malformed chained records and cycles, including full-chain
validation for prefix reads and size queries. See the [API contract](../dwed/docs/DATABASE-READS.md)
and [qualification evidence](../dwed/docs/record-read-milestone.json).

The DWED store-save probe verifies that backing metadata and payload failures
abort serialization while retaining the destination, backup, and refused
cleanup owner. It covers corrupt lengths and links, cycles, short reads, empty
lines, and exact retry output with the optional cache deliberately unavailable.
See [checked string-store saves](../dwed/docs/STORE-SAVES.md) and the
[qualification evidence](../dwed/docs/store-save-milestone.json).

The DWED record-append probe verifies that new backing records remain
unpublished after write, seek, read, and allocation failures. It checks old
payloads, root and free-list metadata, repeated failures, retry, reopening, and
the maximum WORD-sized chained input. See the [append API contract](../dwed/docs/DATABASE-APPENDS.md)
and [qualification evidence](../dwed/docs/record-append-milestone.json).

The DWED record-update probe verifies the old-record view after partial writes,
retained rollback ownership, blocked mutations, allocation refusal, and explicit
temporary discard. It checks maximum-size records and index-sized records that
straddle buffered pages, plus a real XMS dirty-cache transfer failure. See the
[update contract](../dwed/docs/DATABASE-UPDATES.md) and
[qualification evidence](../dwed/docs/record-update-milestone.json).

The line-update probes exercise [checked replacement](../dwed/docs/LINE-UPDATES.md)
and failure handling during [vertical](../dwed/docs/VERTICAL-MOVEMENT.md)
and [horizontal](../dwed/docs/HORIZONTAL-MOVEMENT.md) movement. See the
[remaining storage work](../dwed/docs/ALTERNATIVE-STORES.md) for limits on
long editing sessions.
