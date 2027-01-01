# Baltic CP775 qualification history

[Coverage guide](COVERAGE.md)

The [final acceptance audit](../locales/baltic/acceptance-audit.json)
records completion of the optional CP775 pack for all three languages.
The milestones below describe what each test covered and which checks
were still open at that stage.

## Font, country and keyboard contracts

The [Baltic foundation qualification](../locales/baltic/foundation-qualification.json)
records `make test-baltic-font-sources`, included in `make test`. It checks the
pinned CP775 mapping against an independent codec, required national letters,
candidate glyph coverage, reproducible review artifacts and corrupted source/
mapping rejection. Shared-auditor changes also pass the existing Russian source
and CPI gates. This does not qualify Baltic keyboard, country or runtime support.

The [Baltic country contract qualification](../locales/baltic/country-contract-qualification.json)
records the selected per-country formatting, uppercase and collation expectations
for native and legacy code pages. `make test-baltic-country-contract`, included
in `make test`, checks DOS field encoding, independent national ordering examples,
case behavior and rejection of incomplete/ambiguous letter groups. This is a
reference-data gate; installed COUNTRY.SYS and guest API evidence is linked below.

The [Baltic keyboard contract qualification](../locales/baltic/keyboard-contract-qualification.json)
records `make test-baltic-keyboard-contract`, including pinned reference parsing,
fixed national scan/byte facts, composition pairs and byte-preserving handling
of CP775 values that Unicode treats as whitespace. The reference parser does
not emit keyboard driver data; physical BIOS/DOS qualification remains separate.

The [Baltic country record qualification](../locales/baltic/country-record-qualification.json)
records `make test-baltic-country-records`. It rebuilds COUNTRY.SYS, checks every
Baltic object against retained expectations, verifies all prior object contents
and detects incorrect case/collation bytes. Both targets are included in
`make test`. Country guest API and transition/rejection coverage is recorded below.

The [Baltic display qualification](../locales/baltic/display-qualification.json)
records `make test-baltic-cpi` and the shared QEMU display runner on HIGH/LOW.
Static checks cover the CPI structure, selected national glyph rows and supported
border edges. The guest prepares/selects CP775, captures actual VGA font bytes
and renders samples; completion, profile markers and process exit are required.
A wrong o-with-tilde slot is isolated through the same oracle. Existing Russian
and EGA-page display regressions pass. Real-BIOS, keyboard, country API and
installed-workflow qualification remain separate requirements.

The [Baltic country API qualification](../locales/baltic/country-qualification.json)
records `test-baltic-country-qemu`, included in `make test`. It requires matching
production-core hashes, HIGH/LOW profile markers, exact guest completion and
emulator exit. The matrix covers explicit/default CONFIG pages, DOS country,
external tables and uppercase APIs, NLSFUNC/CHCP transitions, unchanged-page
country switches, foreign-country queries and rejected page/country selections.
Private wrong-case and wrong-collation controls fail at expected stages. Existing
Russian country regressions pass; real-BIOS, resource and installation gates
remain separate requirements.

## Input and real BIOS checks

The [Baltic keyboard implementation qualification](../locales/baltic/keyboard-qualification.json)
records `test-baltic-keyboard-records` and `test-baltic-keyboard-qemu`, included
in `make test`. Static checks cover the expanded library and preservation of
the original Russian body. Physical QMP events exercise direct reference planes,
Caps, reachable dead-key pairs and control/navigation input through enhanced
BIOS and DOS CON reads. Corruption controls detect a wrong national letter,
suppressed FF and a scan-bearing E0 character. Russian physical/modifier/
resource regressions and expanded-library RU/GR reloads are retained separately.
The focused Baltic boots do not establish composed HIGH/LOW, legacy BIOS,
installed profiles or full pending-composition lifecycle behavior.

The [Baltic keyboard profile qualification](../locales/baltic/keyboard-profile-qualification.json)
records HIGH/LOW physical input and corruption gates, grouped composition
lifecycle checks, and layout/ID selection and rejection. Runtime memory probes
must pass before and after successful input. Selection phases check status,
physical bytes and guest completion; failed selections preserve the active
layout. The EE explicit-ID case guards the shared ET/EE directory group.
`test-baltic-keyboard-lifecycle-qemu` and `test-baltic-keyboard-selection-qemu`
are included in `make test`. Pending composition across mode/reload boundaries,
additional modifier/fallback edges, deep library validation and legacy BIOS
remain open; these gates do not establish installed or complete text workflows.

The [Baltic pending-state qualification](../locales/baltic/keyboard-pending-qualification.json)
records `test-baltic-keyboard-pending-qemu` and the extended mode lifecycle
matrix. Physical acknowledged Caps transitions arm accents without consuming
them. HIGH/LOW BIOS and DOS reads prove fresh state after Baltic mode/reload
selection and preserved state after missing-file/invalid-ID or insufficient-
capacity rejection. German
self-reload preserves its legacy pending state. Each selection probe also checks
that the resident limit is valid within its MCB and constant across reloads.
Private controls disable the reset feature or omit the capacity-preservation
store; both must fail. Further failure/page-transition cases and the remaining
real-BIOS, installation and release gates are separate requirements.

The [Baltic legacy keyboard qualification](../locales/baltic/keyboard-legacy-qualification.json)
records `tests/test_baltic_legacy_keyboard_86box.py` on real IBM AT and XT BIOS
with AT-84 and XT-83 keyboards and DOS LOW. Both BIOS and DOS reads cover each
language's reachable physical planes and every reference dead-key pair. The adapter
rejects loss of required national letters when filtering unavailable hardware
keys. It uses Ctrl+Alt for third level and keypad navigation with legacy scan
words. Guest probes check country tables before and after CP775 activation,
resident keyboard type, output bytes, empty input queue and modifier release.
Runs retain physical event oracles, expected bytes, logs, configurations and
core/resource/backend/ROM hashes, and require successful guest-controlled exit.
Legacy load failures, installed language profiles and complete workflows remain
open. The VNC backend requires sequential
runs and is invoked explicitly with `--emulator` and `--roms`.

The [Baltic real-BIOS display qualification](../locales/baltic/display-286-qualification.json)
records `tests/test_baltic_display_86box.py` on IBM AT BIOS with DOS LOW.
The guest selects CP775 at every supported height and exports the actual VGA
font plane and Unit Tester screen capture. The host compares all glyph rows
and rendered grid pixels, including VGA ninth-column replication. A damaged
o-with-tilde slot must be the only glyph mismatch in the negative control.
All three language samples appear in the retained, visually reviewed captures.
The gate requires guest completion and successful exit; Estonian COUNTRY setup
does not qualify national country transitions or installed workflows.
The record includes the shared runner's CP866 height matrix, preserved EGA
pages and Russian corruption-control regression.

The [Baltic real-BIOS country qualification](../locales/baltic/country-286-qualification.json)
records `tests/test_baltic_country_86box.py` on IBM AT BIOS with DOS LOW.
Every language passes explicit CP775/437/850 and default CONFIG selection.
The shared transition plan changes national records on CP775, cycles supported
pages, performs foreign queries and rejects absent country/page selections;
full probes verify the active state afterward. Case and collation corruption
must fail at the expected probe stages with guest-controlled failure exit.
The record retains the complete QEMU HIGH/LOW rerun, identical guest probes,
plan parity and Russian real-BIOS regressions. Missing or structurally malformed
resources and installed/complete language workflows remain separate open gates.

## Installation and resource failures

The [Baltic installation qualification](../locales/baltic/installation-qualification.json)
records `test-baltic-install-qemu`, included in `make test`. Fresh installation
and upgrade verify all payload bytes, English defaults, preserved startup and
an unrelated file. Each installed language recipe boots in HIGH/UMB and LOW;
physical BIOS input, resident language/page/ID, country APIs, active code page,
font-plane bytes and rendered pixels must pass with guest-controlled exit.
The record retains deterministic distribution and developer-media checks,
Russian installation regression and unchanged default probe/grid behavior.
These selected-core results cover normal installed paths. Resource failures,
complete application/file workflows and the final source-matched release remain
open acceptance requirements.

The [Baltic keyboard resource qualification](../locales/baltic/keyboard-resource-qualification.json)
records `test-baltic-keyboard-resources-qemu`, included in `make test` for BIOS
and DOS input. Malformed outer records must be rejected without losing the
resident language, physical input, pending composition or allocation bound;
a valid reload follows each rejection. The inventory distinguishes pointer,
short-read and length-boundary cases. Deeper inner-table validation, other
directory/ID forms and installed/legacy failure workflows remain separate
acceptance work.

The [Baltic font resource qualification](../locales/baltic/font-resource-qualification.json)
records `test-baltic-font-resources-qemu`, included in `make test`. Each language,
HIGH/LOW profile and font height rejects missing/malformed CP775 resources.
The gate distinguishes unchanged selection after open failure from DISPLAY's
inactive prepared slot after bad data, then requires recovery through valid
PREPARE/SELECT. Actual VGA glyph rows, full plane identity and country services
are checked before/after errors and recovery. This qualifies QEMU resource
handling; installed paths, real-BIOS failure cases and application workflows
have separate qualification below.

The [Baltic text qualification](../locales/baltic/text-qualification.json)
records `test-baltic-text-qemu` and `test-find-sbcs-qemu`, included in `make test`.
Physical shell/editor input creates, edits, saves and reopens CP775 text, then
checks redirection, FIND filtering, exact file bytes and rendered glyph pixels.
The FIND regression covers high-byte line endings and detects the previous
cross-line match with the old executable. Backend and memory-profile scope,
Russian regressions and native command results are recorded explicitly.
Filename/directory and fresh-boot checks have separate qualification below;
installed workflows have separate qualification below.

The [Baltic filesystem qualification](../locales/baltic/filesystem-qualification.json)
records `test-baltic-files-qemu`, included in `make test`, and the real-BIOS
286 LOW matrix. It checks national short names, alternate case, wildcard and
country-specific DIR ordering, MOVE/XCOPY trees, raw FAT names and parent links,
then fresh-boot reads and deletion. Estonian names beginning with CP775 E5
exercise FAT's 05 escape. Russian filesystem regressions cover shared runner
changes; installed paths and source-matched release remain separate gates.

The [Baltic country resource qualification](../locales/baltic/country-resource-qualification.json)
records `test-baltic-country-resources-qemu`, included in `make test`. NLSFUNC
must reject missing files and invalid headers after a previous valid read,
preserve the active country state and recover when the valid file is restored.
The old executable demonstrates that the signature-corruption oracle detects
acceptance. Deeper directory/object validation, boot fallback, installed paths
and real-BIOS failure cases remain separate requirements.

The [country directory qualification](../locales/baltic/country-directory-qualification.json)
extends the same resource gate to missing count bytes and malformed object
lists. Actual read bounds, complete record extents and length overflow are
checked before any DOS table write. Old-executable controls detect an accepted
query and an accepted country switch. The scan qualification below covers
country-directory records; the data qualification below covers object data,
while later media read transactions remain open.

The [country scan qualification](../locales/baltic/country-scan-qualification.json)
adds complete directory-count/record validation to the resource gate. It
checks malformed records after a candidate match, valid padded records across
buffer/offset boundaries, rejection with prior-state preservation and recovery.
Old executables provide accepted-query controls. Backend/profile scope and
country, resource and legacy regressions are recorded explicitly.

The [country data qualification](../locales/baltic/country-data-qualification.json)
adds complete object reads, signatures, resident payload capacities, filename
counts and DBCS termination to the resource gate. It retains the old executable's
accepted EOF-data query and per-language HIGH/LOW rejection/state/recovery logs.
`test-nlsfunc-dbcs-query-qemu`, included in `make test`, checks the existing
nonempty DBCS query records and unchanged Baltic state in HIGH/LOW. This does
not qualify DBCS installations or rollback after later media errors.

The [installed resource qualification](../locales/baltic/installed-resource-qualification.json)
records `test-baltic-installed-resources-qemu`, included in `make test`. It
exercises country/font rejection and recovery through installed paths in each
Baltic HIGH/LOW profile, checks actual VGA font bytes and active country state,
and finishes with physical national input and restored payload hashes. It
covers runtime failures at the shipped font height; boot fallback, real-BIOS
installed failures remain a separate gate; installed text/file workflows have
qualification below.

The [country boot qualification](../locales/baltic/country-boot-qualification.json)
records `test-baltic-country-boot-qemu` and `test-nlsfunc-filecase-qemu`, both
included in `make test`. Malformed-country boots must preserve the default
country/API table snapshot and recover to each Baltic profile. Legacy
filename-uppercase queries must accept both shipped signatures. Retained
controls expose partial boot initialization, rejection of valid legacy data,
and a deliberately non-default snapshot. The rebuilt private core has matched
memory, installation and country regressions with explicit backend scopes;
full workflow and release qualification remain separate gates.

## Workflow and build comparisons

The [current-core workflow qualification](../locales/baltic/current-workflows-qualification.json)
repeats the existing Baltic text and filesystem gates in QEMU HIGH/LOW with
the rebuilt country-boot core. It checks the actual core and utility hashes
in every image, physical text input, saved/reopened CP775 bytes, rendered
glyphs, national short-name operations and fresh-boot reads/cleanup. Retained
events, screenshots, raw directory captures and guest logs establish this
backend scope. Installed and real-BIOS workflows have matching-core
qualification below; final release gates remain open.

The [installed workflow qualification](../locales/baltic/installed-workflows-qualification.json)
records `test-baltic-installed-workflows-qemu`, included in `make test`. Its
default run creates fresh/upgraded installations and then exercises physical
text editing and national filename workflows through installed paths in each
language's HIGH/LOW profile. It checks all installed payloads, the root shell,
startup recipes, rendered text, saved bytes and FAT16 directory data, including
a fresh boot for filename reads and cleanup. Root utilities that could hide
the installed EDLIN or FIND are rejected before boot. `--installed-run` can
reuse a completed installation only when its payload hashes match current
inputs. Real-BIOS workflow and release scopes remain separate requirements.

The [real-BIOS resource qualification](../locales/baltic/resources-286-qualification.json)
records the manual `tests/test_baltic_resources_86box.py` gate. On the IBM AT
286 VGA LOW profile, failed country boots must match the clean default table
snapshot before recovery. Runtime country failures must preserve the active
national tables and recover after restoring the resource. Each supported font
height must reject malformed CPI data, preserve actual VGA glyph bytes and
recover through valid preparation/selection. Every case requires guest-requested
emulator exit zero. The record includes exact mutations, startup files, logs,
font and country captures, selected core/resource hashes and backend identities.
Physical input, rendered application text and installed paths have separate
workflow gates; this suite does not replace the full release requirements.

The [current-core 286 workflow qualification](../locales/baltic/current-286-workflows-qualification.json)
repeats the Baltic text and filename workflows on real IBM AT BIOS with the
rebuilt core. Physical input, saved/reopened CP775 bytes and actual rendered
text are checked for every language. Filename operations include raw FAT12
entries and reads/cleanup after a fresh boot. All guests must request emulator
exit zero. The record preserves the exact input sources used by this run,
backend/core/resource identities, keyboard events, screenshots and directory
captures. Legacy keyboard lifecycle and final release gates remain separate.

The [Baltic pristine build qualification](../locales/baltic/pristine-qualification.json)
records independent `make -j1`, `-j4` and `-j8` builds of the declared artifacts
and composed production core with identical pinned host tools. Core hashes
match the Baltic runtime-qualified candidate; build logs, source identities
and linker maps are retained. Full `FAIL_ON_SKIP=1 make test`, deployment and
distribution checks remain separate release gates. The pristine checkout is
used for those checks because the primary checkout's ordinary HIMEM artifact
differs from the pristine output; the selected composed HIMEM matches.

## Legacy systems and release evidence

The [focused Baltic legacy lifecycle qualification](../locales/baltic/legacy-lifecycle-focused-qualification.json)
records `tests/test_baltic_legacy_lifecycle_86box.py` for the Estonian XT BIOS
malformed-library family. The manual gate reuses independent mode, selection,
resource and pending-accent oracles with physical legacy-key adaptations.
It checks per-phase status, resident keyboard type, exact BIOS/DOS bytes,
command rejection, pending-accent preservation and valid reload recovery.
Cached guest probes retain per-phase indices and fit the full malformed-library
set on XT media. The default gate covers both input interfaces and every family;
AT and XT runs must be sequential because they use the VNC keyboard port.
Full lifecycle qualification remains pending; the linked record claims only
the completed focused case and verifies its probes against the retained image.


The [Baltic release residency audit](../locales/baltic/residency-qualification.json)
retains the stale dispatcher-size failure from the pristine full suite, the
linked instruction audit and the passing `test-dos-bios-residency` rerun.
The assertion includes the existing true-version HMA flag instructions and
continues to require the exact audited size and valid relocation boundaries.
This focused repair does not qualify the full release suite.


The [legacy cross-page selection qualification](../locales/baltic/legacy-selection-qualification.json)
records the corrected AT BIOS selection run. Successful CP866 reloads require
a second prepared DISPLAY slot; the gate derives additional font pages from
its phase plan and records the prepared pages. It retains the original
unprepared-page failure, passing physical selection/rejection/reload results,
XT media-capacity check and byte-identical ordinary guest payload regressions.
Full AT/XT BIOS/DOS lifecycle completion remains a separate requirement.


The [additional Baltic release qualification](../locales/baltic/extra-release-qualification.json)
records pristine ordinary-baseline `test-286-acceptance`, the historical baseline
memory/kernel matrix and Baltic/CP866 static contracts. The runtime commands
use `MEMORY_PROFILE=baseline` and `FAIL_ON_SKIP=1`. All declared ordinary
artifacts still match the pristine build record. Logs, linker maps and backend
identities are retained; historical 286 marker/persisted-result checks are
scoped separately from composed-core guest-exit workflows. Full default release
and final deployment/distribution remain independent gates.

The [Baltic default release qualification](../locales/baltic/release-qualification.json)
retains the complete pristine `FAIL_ON_SKIP=1 make -k -j1 test` log and the
subsequent `make -j1 deploy distribution` log, with matching composed-core,
deployed-resource and installation-disk hashes. Its source revision and later
manual legacy-helper changes are recorded separately; this run does not replace
the dedicated AT/XT lifecycle matrices or final acceptance audit.

The [current-core Baltic display comparison](../locales/baltic/current-display-qualification.json)
retains the full release suite display results and records exact font-plane and
screen-hash agreement with the previously reviewed HIGH/LOW captures at every
height, including the wrong-glyph controls.

The [complete Baltic AT lifecycle qualification](../locales/baltic/legacy-lifecycle-at84-qualification.json)
checks BIOS/DOS mode switching, aliases/IDs, reloads, malformed-library
preservation and pending accents. German pending tests use physical Caps Lock
to clear the legacy BIOS flag; Shift clears it only on enhanced keyboards.
Retained component runs distinguish the initial barrier failure from corrected
German runs and unchanged successful cases. Every completed probe, phase action
and resource is checked against its actual guest image.

The [XT test-media capacity record](../locales/baltic/legacy-media-qualification.json)
checks complete Latvian/Lithuanian mutation payloads and batch files on 360 KiB
images, with unchanged guest files across the checked FAT cluster layouts.
The host capacity checks intentionally stop before emulator launch. The same
record separately retains passing Lithuanian BIOS/DOS resource-recovery runs
on the corrected images, with every mutant and compiled probe checked against
the actual media.

The [complete Baltic AT/XT lifecycle qualification](../locales/baltic/legacy-lifecycle-qualification.json)
retains the full mode, selection, resource and pending-accent matrix per machine,
covering both BIOS and DOS input with successful emulator exits. Retention
rebuilds probes and checks phase actions and resource bytes against each actual
guest image. Composite results retain the earlier media-creation failures and
the successful component runs; they do not claim a single uninterrupted run.

The [Baltic metadata qualification](../locales/baltic/metadata-qualification.json)
checks that reconciled status descriptions leave country tables, keyboard
expectations and every font bitmap unchanged. Static contract, resource and
CP866 checks pass; rebuilt Baltic resources match the runtime-qualified bytes.
Historical qualification inputs are preserved in explicit snapshots.

The [final Baltic acceptance audit](../locales/baltic/acceptance-audit.json)
maps every BALTIC.md requirement to retained evidence, checks each language
under the required memory and installed profiles, and verifies shared release
and legacy BIOS gates. Historical source controls and metadata-only changes
are explicitly scoped; unrelated locale and product epics remain open.
