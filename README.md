# MS-DOS 6.22-compatible system

This repository builds a DOS 6.22-compatible system from maintained sources in
`src/`. It uses custom JWasm and Open Watcom on Linux and macOS. The production
build is native and open source; runtime tests use emulators.

The default build selects the composed memory profile. Its qualification and
ownership constraints are recorded in [MEMORY.md](MEMORY.md).
See [TODO.md](TODO.md) for priorities and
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
or start the workflow manually for the full suite.

See [tests/COVERAGE.md](tests/COVERAGE.md) for test scope and
[EMULATION.md](EMULATION.md) for additional emulator gates. Known blockers are
listed in [TODO.md](TODO.md). `make distribution` builds the installation disk
set under `out/distribution/`.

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

## Optional long filenames

Build a separate floppy that loads the resident FAT12/16 extension at boot.

```sh
make lfn-floppy
./run-qemu.sh out/floppy-lfn.img
```

Applications using INT 21h/71h, including Volkov Commander 4.99.10, can
read and write VFAT names. COMMAND.COM and other conventional DOS programs
use their 8.3 aliases. The normal floppy leaves the extension unloaded.
Use disposable images while evaluating writes. See the
[LFN guide](src/CMD/LFN/README.md) for limitations and tests.

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) - system and toolchain design.
- [TODO.md](TODO.md) - open work.
- [MAINTAINING.md](MAINTAINING.md) - maintainer constraints and diagnostics.
- [MEMORY.md](MEMORY.md) - memory constraints and stabilization scope.
- [EMULATION.md](EMULATION.md) - emulator roles and 286 prerequisites.
- [DOS5_GAPS.md](DOS5_GAPS.md) - inherited DOS 5 compatibility limits.
- [DOS622_GAPS.md](DOS622_GAPS.md) - 6.22 scope and separate epics.
- [REFERENCE.md](REFERENCE.md) - external compatibility references.
- [tests/WINDOWS95-SETUP.md](tests/WINDOWS95-SETUP.md) - external-media acceptance.
- [tests/COVERAGE.md](tests/COVERAGE.md) - behavioral coverage and traceability.
- [jwasm/README.md](jwasm/README.md) and [watcom/README.md](watcom/README.md) -
  exact tool provenance.
