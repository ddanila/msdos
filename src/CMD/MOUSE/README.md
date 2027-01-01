# MOUSE.COM

A mouse driver with the INT 33h interface of the Microsoft Mouse driver, for a
PS/2 mouse or a serial Microsoft mouse, also with a third button. It was
written for this project, from public descriptions of the interface, because
the DOS mouse drivers with open source that we found are all under the GPL.

    MOUSE [/Z | /C1 | /C2]
    MOUSE OFF

Without a switch it looks for a PS/2 mouse (through the BIOS, INT 15h/C2h),
then for a serial mouse on COM1 and COM2. `/Z` uses only PS/2, `/C1` and `/C2`
only that port. `OFF` removes the driver. It keeps about 2.4 KB; `LH MOUSE`
puts that into upper memory.

Looking for a serial mouse sends a reset to COM1 and COM2. If something else
is connected there, name the right mouse with a switch.

## What is missing

- In graphics modes the position, the buttons and the events work, but no
  cursor is drawn. Programs that draw their own cursor are fine.
- The mouse does not get faster with speed: functions 13h and 1Ah only store
  their values. Function 0Fh does set the ratio.
- Functions 0Dh and 0Eh (light pen), 18h and 19h (alternate event handlers)
  do nothing.
- USB mice need a BIOS that shows them as PS/2 mice.

It has been tested in QEMU only, not yet with a real mouse:
`make test-mouse-qemu`.
