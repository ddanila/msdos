# MOUSE.COM

This 8086-compatible driver implements the Microsoft Mouse INT 33h
interface for PS/2 and serial mice. It was written for this project
from public interface descriptions.

    MOUSE [/Z | /C1 | /C2 | /C3 | /C4] [options]
    MOUSE /STATUS
    MOUSE /TEST
    MOUSE /RESET
    MOUSE OFF

By default MOUSE tries PS/2 through BIOS INT 15h/C2h, then Microsoft
serial detection on COM1 and COM2. Motion is linear and wheel negotiation
is off. Use `/Z` to restrict detection to PS/2 or `/C1` through `/C4` to
select one serial port. `MOUSE OFF` removes the driver. The standard
resident block occupies 5,920 bytes including the DOS memory block header.

Looking for a serial mouse sends a reset to COM1 and COM2. If something else
is connected there, name the right mouse with a switch.

## Diagnostics

After installation, run `MOUSE /STATUS` for the interface, button count,
coordinate space, wheel settings, sensitivity, profile, handedness and
resident memory usage. Serial status includes the port, IRQ and protocol.

Run `MOUSE /TEST` in 80-column text mode with 25–50 rows. Move the pointer,
click and scroll to check coordinates, held buttons, press and release
counts, cumulative raw movement and wheel displacement. F1 toggles help.
F2 resets the test and recenters the pointer. Esc restores the text page
and saved INT 33h state. The display and screen backup are transient.
The test uses native wheel reports so scrolling does not type keys.

## Graphics cursor

After a reset the arrow is hidden. Use INT 33h function 01h to show it
and 02h to hide it. Programs drawing their own pointer can leave it hidden.
The driver draws in these standard BIOS modes.

| Adapter | Modes (hex) | Pixels |
| --- | --- | --- |
| CGA | 04, 05, 06 | 320×200 or 640×200 |
| EGA | 0D, 0E, 0F, 10 | 320×200, 640×200 or 640×350 |
| VGA | 11, 12, 13 | 640×480 or 320×200 |

In 320-pixel modes, mouse X positions still run from 0 to 638 in steps
of two. Cursor masks and hotspots always use physical pixels. Function
09h takes a signed hotspot in BX and CX (−16 through 16) and copies
32 words from ES:DX. The first 16 words are screen AND masks, followed
by 16 cursor XOR masks. Bit 15 is the left edge. Each bit applies to
all colour bits of the pixel. Function 15h reports the size to allocate
for 16h and 17h, including the shape and hotspot.

Hide the pointer before repainting underneath it. When erasing, the
driver preserves pixels that differ from the ones it drew. It cannot
tell if a program wrote the same colour. Use function 1Dh to select
a drawing page on adapters with multiple graphics pages.

Use standard BIOS memory layouts. On VGA, the driver saves and restores
the sequencer and graphics controller registers it changes. On EGA, use
EGA.SYS and its register interface for custom register settings. Without
it the driver restores BIOS defaults. Direct writes to write-only EGA
registers cannot be tracked. Hide the pointer during operations that rely
on video latches, and before changing the layout directly (e.g. Mode X).

## What is missing
- Functions 0Dh and 0Eh (light pen) do nothing.
- USB mice need a BIOS that shows them as PS/2 mice.

## Tests

Run `make test-mouse-qemu` for PS/2, serial, graphics, register and
residency checks. The graphics tests compare BIOS pixel reads with
independently computed images. The EGA.SYS test masks VGA detection
on QEMU to exercise the register interface.

For an editor smoke test, build DWED with its test probes, then run

    python3 tests/test_dwed_qemu.py --project-mouse --case mouse-edit-menu-low --case mouse-edit-drag-high --case mouse-edit-dialog-cancel-low

The driver has also passed serial mouse installation and arrow show/hide
checks on an emulated IBM AT in 86Box with CGA and VGA. Physical mice
and original EGA hardware remain untested.

## Motion

The default is linear, with sensitivity 50 on both axes. Function 1Ah
sets independent sensitivities (1 through 100) and the double-speed
threshold. Function 13h sets only the threshold. Both enable acceleration.
A zero threshold selects 64 mickeys per second. The driver estimates speed
from two consecutive BIOS clock buckets. Function 0Bh reports raw movement.

Set both axes with `/S50` or individual axes with `/H75 /V40` (5–100).
`/P0` is linear, `/P1` doubles speed above the threshold, and `/P2` and
`/P3` ramp up to double or triple speed at twice the threshold. `/L` swaps
buttons and `/RIGHT` restores them. These options work at installation or
while resident. `/STATUS` reports current settings. `/RESET` resets the
driver to installation settings. `/Q` suppresses installation and removal
messages. A bare second invocation still refuses to install twice.

## Upper memory

When DOS provides UMBs, the installer tries to run an upper-memory copy
before touching the hardware. This requires enough room for the installer
and its environment. Otherwise it stays low. Use `MOUSE /E` from conventional
memory to suppress this step. Explicit `LH MOUSE` placement takes precedence.

## Wheel

Use `MOUSE /Z /WHEEL` for IntelliMouse negotiation. Standard PS/2 mode
is the fallback. The BIOS handles the commands. If it only accepts
three-byte packets, IRQ12 collects the four bytes directly on AT hardware.
Use `/SCROLL:ARROWS` or `/SCROLL:PAGE` to queue BIOS keys, `/LINES:1`
through `/LINES:9` for the repeat count, and `/SCROLL:OFF` to stop.
For the [CuteMouse wheel API](https://github.com/FDOS/mouse/blob/master/wheelapi.txt),
function 11h selects native reporting until reset, so one notch never
becomes both a keystroke and a wheel event.

Functions 18h and 19h support up to three alternate handlers, with Shift,
Ctrl and Alt in mask bits 5, 6 and 7. A matching modifier combination
takes priority for the requested movement or left/right button events.
Use a null address to remove a mask or a zero mask to remove by address.

## Serial options

Select a BIOS port with `/C1` through `/C4`, optionally adding `/IRQ3`
through `/IRQ7`. Use a dedicated, masked interrupt line. Avoid IRQ6
on systems with a floppy controller. The driver refuses an unmasked IRQ.
`/MS` selects Microsoft serial framing and `/LOGI` forces the MouseMan
three-button extension. `/MSC` selects Mouse Systems or compatible Genius
five-byte data (1200 8N2). This explicit selection assumes a passive mouse
on the selected port and does not require an identification byte.

## Optional video modes

Install with `/HERC` for Hercules 720×348 graphics. Set BIOS data byte
0040:0049 to 6 for page 0 or 5 for page 1, then reset the mouse. These
values overlap CGA modes, so leave this option off on CGA.

Install with `/VESA` before setting banked 8-bit mode 101h, 103h or 105h
through INT 10h/4F02h. The driver requires a Bochs-compatible DISPI
adapter with a readable and writable 64 KiB window at A000 and 64 KiB
granularity. It verifies the pitch and dimensions and restores the bank
after drawing. This avoids BIOS calls in the mouse interrupt. Unsupported
VBE layouts get input only. With wheel and both video options the resident
block measures 6,768 bytes.
