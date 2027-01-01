# Russian CP866 qualification history

[Coverage guide](COVERAGE.md)

The [acceptance audit](../locales/ru/acceptance-audit.json) records the
completed CP866 qualification. Each milestone below describes the checks
and outstanding work at the time of that run.

## Font and country services

The optional Russian increment has source, reference and CPI gates:
`make test-ru-font-sources test-ru-contract test-ru-cpi`. The
[locale manifest and font audits](../locales/ru/README.md) pin inputs and
independent glyph/box-edge expectations. `make test-ru-display-qemu` verifies
DISPLAY/MODE selection, every loaded VGA glyph, guest completion and emulator
exit, including a wrong-slot control and existing EGA-page regressions.
[Display qualification](../locales/ru/display-qualification.json) retains
the focused results and screenshots. `make test-ru-country-records test-ru-country-qemu`
checks all prior country payloads, the new Russian records, DOS country/case
APIs, external table queries, CHCP/DISPLAY agreement and rejected selections.
[Country qualification](../locales/ru/country-qualification.json) records the
guest results, including detection of a corrupted case entry and the NLSFUNC
fixes established by the new tests. Older keyboard variants, installation,
HIGH/UMB/LOW/286 and end-to-end qualification remain in [the plan](../RUSSIAN.md).

## Keyboard and installation

The Russian keyboard table gate, `make test-ru-keyboard-records`, checks the
RU layout in KEYBRD2.SYS against the independently captured DOS reference and
rejects wrong translations and malformed records.
[Keyboard qualification](../locales/ru/keyboard-qualification.json) records its
results and before/after physical-input evidence. `make test-ru-keyboard-qemu`
checks enhanced-keyboard BIOS/DOS bytes, mode selections, case, punctuation,
third shift, controls, navigation, keypad and released modifiers. It detects
a wrong Yo byte and verifies typed RU/GR/RU reloads. Older keyboard variants
have separate records below; [RUSSIAN.md](../RUSSIAN.md) links the completed
locale qualification.

[Modifier qualification](../locales/ru/modifier-qualification.json) extends the
physical keyboard gate with BIOS/DOS checks of Caps punctuation, both Shifts,
right Ctrl, Alt-letter passthrough, third-shift priority and overlapping
language selections. These cases verify released flags and empty input queues.

The RU keyboard guest gate also rejects missing/invalid libraries and
unsupported page, identifier and layout selections, then verifies typed input
in the prior Russian mode. It executes the startup sections from the shipped
[RUSSIAN.TXT](../locales/ru/RUSSIAN.TXT) with paths adapted to its private
floppy and checks DOS/DISPLAY code-page agreement. The distribution gate
compares decompressed locale resources and font licenses with their sources.
`make test-ru-install-qemu` checks fresh/upgrade payload hashes and startup
preservation, then boots the installed recipe in HIGH/UMB and LOW profiles.
It requires emulator exit plus country, code-page and physical-key completion;
the HIGH case proves HMA residency and a usable UMB allocation. See
[installation qualification](../locales/ru/installation-qualification.json).
The profile gate below covers display planes; real-BIOS and end-to-end
evidence is linked below.

[RU packaging qualification](../locales/ru/packaging-qualification.json) records
disk hashes, available capacity and deployed optional-file hashes.

[RU profile qualification](../locales/ru/profile-qualification.json) covers
actual VGA font bytes and the NLS transition/rejection matrix on production
HIGH/UMB and LOW. `make test-ru-profiles-qemu`, included in `make test`, detects
the former generic-IOCTL segment error when preparing three DISPLAY pages.
The report retains its instruction trace and successful corrected-core runs.
The changed kernel has passed the [full release suite](../locales/ru/release-qualification.json).

## Legacy hardware

The [legacy backend bootstrap](../locales/ru/legacy-backend-qualification.json)
records `tests/test_86box_guest_exit.py` with a selected production core. It
requires DOS completion and guest-requested success/failure process statuses
on the real-BIOS IBM AT. This establishes the exit mechanism for forthcoming
Russian 286 gates; it does not qualify their country, keyboard or display
behavior. The record pins the emulator build, BIOS ROMs and retained logs.

[Probe ISA qualification](../locales/ru/legacy-probe-qualification.json) records
why locale probes explicitly target 8086: NASM's default 386-only conditional
near jumps prevented the country probe from running on a 286. The corrected
probes pass the initial real-BIOS AT-84 country/input check and the selected
HIGH/LOW QEMU regressions. The expanded AT-84 input gate below adds coverage;
286 font-plane/transition matrices remain required by the Russian plan.

The [AT-84 input qualification](../locales/ru/at84-qualification.json) runs
`tests/test_ru_legacy_keyboard_86box.py` against a VNC-enabled, loopback-only
86Box backend. It verifies the resident AT keyboard type and reuses the
independent Russian byte oracle through BIOS and DOS input. Separate enhanced
navigation keys become physical keypad events; unavailable right Alt/Ctrl
cases are excluded. Guest completion, exact process status, released modifier
bits and an empty input queue are required. The retained record includes the
actual event matrix and backend/core hashes. Separate records below cover XT-83 input, legacy reload/rejection and the
286 display/NLS matrix.

The [XT-83 input qualification](../locales/ru/xt83-qualification.json) selects
`--machine xt83` in the same runner. A private 360 KiB image boots the selected
core on the IBM XT BIOS and an 8088 with the PC/XT keyboard controller. The
guest asserts KEYB's XT type before running the same independent input oracle.
This adds BIOS and DOS input coverage; it does not establish XT font rendering
or replace the separate 286 display/NLS and end-to-end release gates.

The [legacy load-state qualification](../locales/ru/legacy-load-qualification.json)
selects `--suite lifecycle` with either legacy machine. Each BIOS/DOS run
requires errors for missing, bad-signature and truncated files, unsupported
page, ID and layout; verifies preserved Russian input and both language
shortcuts after every rejection; and checks German and reloaded Russian
physical input. Resident keyboard type, released modifiers, empty queues,
all phase markers and a guest-requested successful exit are required.

The [286 country qualification](../locales/ru/country-286-qualification.json)
runs `tests/test_ru_country_86box.py` on the IBM AT BIOS with the selected
production core and DOS=LOW. It covers explicit and default CONFIG country
pages, CHCP transitions, external-page queries, rejected selections and a
corrupted case-table control. Positive cases require every expected probe
marker and guest-requested status zero; corruption must fail at the expected
case-table stage with guest-requested status one. This does not qualify the
286 font plane or replace the separate end-to-end and release gates.

The [backend exit record](../locales/ru/backend-exit-qualification.json)
retains the Qt crash stack and private Unit Tester exit patch used by the
286 country run. It separately verifies guest-requested statuses zero and
one; a DOS completion marker alone never makes a host crash pass.

The [286 display qualification](../locales/ru/display-286-qualification.json)
runs `tests/test_ru_display_86box.py` against real IBM AT BIOS. The BOX86
probe option exports the loaded VGA plane and a Unit Tester screen snapshot
before guest completion; it does not synthesize a screen from font data.
The host compares all glyph slots to the font oracle and every grid pixel
to the loaded bitmap, including VGA ninth-column line-graphics replication. CP866 height variants, preserved old pages
and the wrong-yo-slot control require exact completion and status zero.
The default QEMU probe remains byte-identical with BOX86 undefined.

## Text and filesystem workflows

The [Russian text workflow](../locales/ru/text-qualification.json) runs
`tests/test_ru_text_qemu.py` on the selected HIGH/UMB and LOW core. It types
physical JCUKEN/Latin keys, corrects a shell line with Backspace, creates and
edits text in EDLIN, saves and reopens it, and exercises TYPE redirection and
a FIND pipe. Exact CP866 files, fresh-screen text, screenshots, runtime
profile evidence and guest completion/status are required.

The [Russian filesystem qualification](../locales/ru/filesystem-qualification.json)
runs `tests/test_ru_files_qemu.py` on HIGH/UMB and LOW. CP866 batch commands
exercise alternate-case paths, copy/rename/delete, Cyrillic 8.3 extensions,
nested directories, padded-field wildcards, collation ordering and reverse
ordering. A guest marker selects verification on a fresh boot of the same
image, with no host edits between boots. The host parses FAT directory bytes,
checks file contents and verifies final removal. The test exposed raw-byte
DIR sorting; COMMAND now caches active DOS weights for name/extension keys.
The record includes existing command regressions, a kvikdos NLS/BDA isolation
fix and matched text-workflow evidence. Full release qualification of the
changed COMMAND core is recorded in the [release report](../locales/ru/release-qualification.json).

The [286 filesystem qualification](../locales/ru/filesystem-286-qualification.json)
uses the same runner with `--emulator` and `--roms` on IBM AT BIOS and DOS LOW.
It creates a private boot image from the selected core and requires guest
completion, exact backend exit status, raw FAT names and file bytes on both
boots. Commands arrive from a CP866 batch file; this gate does not exercise
physical keyboard input or rendered Cyrillic text.

The [286 text qualification](../locales/ru/text-286-qualification.json) runs
the same physical shell/editor workflow through VNC on IBM AT BIOS and an
AT-84 keyboard. Captures compare actual rendered glyph masks with CP866 font
rows; saved files require exact bytes. The runner waits for editor prompts and
for an empty shell prompt on the last occupied row around checkpoints, so
floppy I/O cannot overflow the BIOS key buffer. The record includes the VNC
resize correction, retained timing diagnostics and QEMU profile regressions.

The [Russian directory qualification](../locales/ru/directory-qualification.json)
extends the filesystem gate with MOVE directory rename and recursive XCOPY,
including an empty directory. It checks exact short names, nested content and
FAT parent links before fresh-boot reads and cleanup on QEMU HIGH/UMB, LOW and
IBM AT BIOS. `make test` includes both `test-ru-files-qemu` and
`test-ru-text-qemu`; their media remain private to each run.

## Release and acceptance

The [Russian pristine build qualification](../locales/ru/reproducibility-qualification.json)
compares every declared Makefile artifact and the composed production memory
core from independent detached worktrees at serial and parallel job counts.
The tool binaries, commands and complete logs are retained. Both the ordinary
and composed outputs also match the active release artifacts. This evidence
does not replace the full runtime release suite.

[Russian memory requalification](../locales/ru/memory-requalification.json)
uses a frozen candidate containing the current production kernel and COMMAND.
It repeats the composed failure matrix and reboot/application/cancellation/A20
campaign, including COMMAND fallback and startup profiles. Ordinary baseline
map-sensitive gates are separate from this composed-core evidence.

The [Russian acceptance audit](../locales/ru/acceptance-audit.json) maps every
implementation-plan bullet to its retained evidence. It distinguishes focused
component results from current-core and full-release claims. The
[release record](../locales/ru/release-qualification.json) retains the successful
full suite and selected artifact hashes; the audit closes the Russian scope.
