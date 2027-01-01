# Roadmap

## Open work

1. Implement retail-compatible DriveSpace, including compressed-volume support
   throughout the system. An explicit extended format may follow.
2. Complete the DWED-based EDIT replacement following
   [its implementation gates](dwed/docs/EDIT-PLAN.md). The source-build
   instructions are in [BUILD.md](dwed/docs/BUILD.md). Complete
   [alternative-store qualification](dwed/docs/ALTERNATIVE-STORES.md),
   including failed edits and undo/redo, and test full commands under memory
   pressure. Run the [overlay checks](tests/DWED.md) and
   `make test-dwed-package` before promoting the staged package to EDIT
   in the distribution.
3. Treat QBASIC, AccessDOS, the Microsoft Network Client, and remaining
   DOS 6 locale packs as independent epics.

## Scope and release criteria

[DOS622_GAPS.md](DOS622_GAPS.md) defines product scope and non-goals;
[DOS5_GAPS.md](DOS5_GAPS.md) records inherited compatibility limits.
[Windows 95 acceptance](tests/WINDOWS95-SETUP.md) describes the external-media
checks and their remaining validation scope.

Use the local release gates in [ARCHITECTURE.md](ARCHITECTURE.md).

## Proposals under discussion

- [Independent XMS support for 8086-class machines](docs/proposals/8086-XMS.md)
  explores EMS boards and the ES-1842 memory controller. Implementation is
  unscheduled.
- [Host control over RAVI](docs/proposals/RAVI.md) starts with a separate
  DOSRAVI boot profile for file transfer and execution. Explore interactive
  text consoles and independent reset as follow-up work.
