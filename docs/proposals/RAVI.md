# Host control over RAVI

**Status: proposal.** See the [roadmap](../../PLAN.md) for active work.

Give a host the same basic workflow on an emulated PC and a physical XT.
Boot an optional DOS image, upload a test, run it, collect results and
interact with a text-mode program without moving media or typing locally.
Keep the standard distribution and boot path unchanged.

## Start with the existing agent

Use [DOSRAVI](https://github.com/ddanila/dosravi) as the first target and
the [RAVI host library](https://github.com/ddanila/ravi) as the client.
Follow the [DOS v1 wire protocol](https://github.com/ddanila/dosravi/blob/main/docs/protocol.md).
The [monitor v2 protocol](https://github.com/ddanila/ravi/blob/main/docs/protocols.md)
is a separate interface.

1. Build a separate boot profile that starts the foreground agent from
   AUTOEXEC.BAT on an explicitly selected COM port. Keep a local way to
   skip it or return to COMMAND.COM. Check for conflicts with serial
   console redirection and test logging.
2. Use the existing host client to identify the machine, upload a DOS
   program and input, run it, check exit status and captured output, then
   retrieve and verify the resulting file. Try the same script over an
   emulator UART and a physical null-modem cable.
3. Measure conventional memory left for the child, transfer speed and
   recovery after a dropped reply on an 8088-class target. Use these
   measurements to decide whether a smaller implementation is worthwhile.

Keep the [agent's workspace and retry rules](https://github.com/ddanila/dosravi/blob/main/docs/safety.md).
A launched DOS program can still access the whole machine. Use a trusted
local link and disposable test media. After an agent restart, check the
outcome of any interrupted execution before repeating it.

## Interactive control and recovery

The foreground agent waits for the child to return. Captured DOS handles
miss direct screen writes, and redirected input cannot drive every program.
Use a full-screen editor as the next acceptance test. Read text cells,
attributes and cursor position, send keys, save a file and verify its bytes.
Compare a small resident helper with host-side keyboard and display control.
If a helper is needed, measure its resident cost, avoid reentrant DOS calls
and negotiate any new capabilities explicitly with the host.

Keep recovery independent of the guest. A program can disable interrupts,
take over the UART or hang before DOS starts. Use emulator reset and screen
capture where available. On hardware, identify which keyboard, video and
reset connections the bench provides. Verify that a forced reset returns
to the agent without automatically repeating the last command.
