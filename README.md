# MS-DOS 6.22-compatible system

This repository builds a DOS 6.22-compatible system from maintained sources in
`src/`. It uses custom JWasm and Open Watcom on Linux and macOS. The production
build is native and open source; runtime tests use emulators.

The default build selects the composed memory profile. Its qualification and
ownership constraints are recorded in [MEMORY.md](MEMORY.md).
See [PLAN.md](PLAN.md) for priorities and
[DOS622_GAPS.md](DOS622_GAPS.md) for compatibility scope and limitations.

## Requirements

Supported hosts are Linux x86-64 and macOS arm64.

Debian/Ubuntu:

```sh
sudo apt install build-essential git nasm python3 qemu-system-x86 mtools
```

macOS requires Xcode Command Line Tools and Homebrew:

```sh
brew install coreutils git make mtools nasm python qemu
export PATH="$(brew --prefix coreutils)/libexec/gnubin:$PATH"
```

The optional real-BIOS 286 acceptance suite also needs the 86Box cask and its
separately installed ROM set; see [EMULATION.md](EMULATION.md).

The tests require GNU utilities such as `timeout` and `dd`; keep the coreutils
path above in your test shell. Use `gmake` instead of `make` on macOS.

## Local commands

Run `make help` for common tasks or `make help-tests | grep memmaker` to find
individual tests by name. Use `make doctor` to check the host, required tools,
pinned submodules and local JWasm installation without starting a build.
It reports missing prerequisites together and exits nonzero on failure.
On macOS use `gmake` for these commands too.

## Build and test

```sh
git clone --recurse-submodules https://github.com/ddanila/msdos.git
cd msdos
./jwasm/build.sh
make doctor
make
make test-fast
make deploy
```

[CI](.github/workflows/ci.yml) runs `make test-fast` for pushes to `master`
and pull requests, excluding Markdown-only changes. Run `make test` locally
or start the workflow manually for the full suite, which CI splits into the
groups of tests in the Makefile.

See [tests/COVERAGE.md](tests/COVERAGE.md) for test scope and
[EMULATION.md](EMULATION.md) for additional emulator gates.
`make distribution` builds the installation disk set under `out/distribution/`.

The selected memory core is built under `out/memory-production/files/` and used
consistently by deployment and installation media. Use
`make MEMORY_PROFILE=baseline all deploy distribution` for the baseline layout.

The deployed floppy is written to `out/floppy.img`. Boot it interactively with:

```sh
./run-qemu.sh
```

Pass a raw floppy image path to `./run-qemu.sh` to boot a different image.
QEMU selects the display backend. To rebuild and boot in one step, use
`make run-boot`.

## Floppy with extras

A separate 1.44 MB floppy has the minimal system plus `HIMEM.SYS`,
`EMM386.EXE`, `MEM.EXE`, `MOUSE.COM` and `LFN.EXE`. It loads `LFN.EXE`, the
long filename extension for FAT12/16, at boot. Run `MOUSE` to use a mouse.

```sh
make extras-floppy
./run-qemu.sh out/floppy-extras.img
```

Applications using INT 21h/71h, including Volkov Commander 4.99.10, can
read and write VFAT names. COMMAND.COM and other conventional DOS programs
use their 8.3 aliases. The normal floppy leaves the extension unloaded.
Use disposable images while evaluating writes. See the
[LFN guide](src/CMD/LFN/README.md) for limitations and tests.

## Documentation

### Scope and planning

- [Open work](PLAN.md) covers DriveSpace, EDIT and the other product priorities.
- [DOS 6.22 scope](DOS622_GAPS.md) defines the compatibility target and exclusions.
  [DOS 5 limits](DOS5_GAPS.md) records inherited differences.
- [8086 XMS proposal](docs/proposals/8086-XMS.md) explores an optional extension.
- [RAVI host control proposal](docs/proposals/RAVI.md) covers remote testing and console access.
- [Reference library](REFERENCE.md) lists manuals and external test inputs.

### Building and maintaining the system

- [Architecture and release checks](ARCHITECTURE.md) and
  [maintenance guide](MAINTAINING.md)
- [Memory ownership and stabilization](MEMORY.md)
- [Tool provenance for JWasm](jwasm/README.md) and [Open Watcom](watcom/README.md)

### Features and optional components

- [Russian CP866](RUSSIAN.md) and [Baltic CP775](BALTIC.md) installation and qualification
- A [mouse driver](src/CMD/MOUSE/README.md), `MOUSE.COM`, for PS/2 and serial mice
  with optional wheel support, graphics cursors and live diagnostics (`MOUSE /TEST`)
- [VFAT long filenames](src/CMD/LFN/README.md) on local FAT12 and FAT16 volumes
- [DWED adoption criteria](dwed/docs/EDIT-PLAN.md) and [editor build](dwed/docs/BUILD.md)
  for the staged EDIT replacement

### Testing

- [Coverage guide](tests/COVERAGE.md) and [emulator setup](EMULATION.md)
- [Application comparisons](tests/DOS-APP-SMOKE.md), [DOSEMU2 API tests](tests/DOSEMU2.md)
  and [Windows 95 setup](tests/WINDOWS95-SETUP.md)
- [HIMEM A20 regression](tests/HIMEM-A20-MOVE.md) and
  [startup benchmark](tests/HIMEM-BOOT-BENCHMARK.md)
