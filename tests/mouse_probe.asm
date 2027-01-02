; Calls interrupts and reads memory for tests/test_mouse_qemu.py, on COM1:
;   I number AX BX CX DX SI DI ES   answers with the same registers
;   P segment offset length         answers with the memory
;   W segment offset word           writes the word
;   Q                               ends the program
; The answer to the start is "PROBE!" and the address of the record: CS and the
; offset of handler, then of the record, which handler fills with a count and
; AX BX CX DX SI DI, and of escape, a handler that never returns.
org 100h
        cld
        mov si, hello
        mov cx, hello_end - hello
        mov [hello_cs], cs
        mov [stack], sp
        call send
next:   call get
        cmp al, 'I'
        je interrupt
        cmp al, 'P'
        je peek
        cmp al, 'W'
        je poke_word
        cmp al, 'V'
        je video_register
        cmp al, 'G'
        je graphics
        cmp al, 'Q'
        jne next
        mov ax, 4C00h
        int 21h

interrupt:
        call get
        mov [number + 1], al
        mov di, registers
        mov cx, 14
        call receive
        mov ax, [registers]
        mov bx, [registers + 2]
        mov cx, [registers + 4]
        mov dx, [registers + 6]
        mov si, [registers + 8]
        mov di, [registers + 10]
        mov es, [registers + 12]
number: int 0
        mov [registers], ax
        mov [registers + 2], bx
        mov [registers + 4], cx
        mov [registers + 6], dx
        mov [registers + 8], si
        mov [registers + 10], di
        mov [registers + 12], es
        push cs
        pop es
        mov si, registers
        mov cx, 14
        call send
        jmp next

; V port value: read a VGA port if value is FFFFh, otherwise write it.
video_register:
        mov di, registers
        mov cx, 4
        call receive
        mov dx, [registers]
        mov ax, [registers+2]
        cmp ax, -1
        je .read
        out dx, al
.read:  in al, dx
        call put
        jmp next

; G function page x y colour-mask: read or fill a 20x20 BIOS pixel
; rectangle. This deliberately does not know the driver's memory layouts.
graphics:
        mov di, registers
        mov cx, 7
        call receive
        mov dx, [registers+4]
        mov si, 20
.row:   mov cx, [registers+2]
        mov di, 20
.pixel: mov ax, cx
        xor ax, dx
        and al, [registers+6]
        mov ah, [registers]
        mov bh, [registers+1]
        int 10h
        cmp byte [registers], 0Dh
        jne .next
        push dx
        call put
        pop dx
.next:  inc cx
        dec di
        jnz .pixel
        inc dx
        dec si
        jnz .row
        mov al, 'G'
        call put
        jmp next

peek:   mov di, registers
        mov cx, 6
        call receive
        mov cx, [registers + 4]
        mov si, [registers + 2]
        push ds
        mov ds, [registers]
        call send
        pop ds
        jmp next

poke_word:
        mov di, registers
        mov cx, 6
        call receive
        mov ax, [registers + 4]
        mov bx, [registers + 2]
        push ds
        mov ds, [registers]
        mov [bx], ax
        pop ds
        mov al, 'W'
        call put
        jmp next

handler:
        inc word [cs:record]
        mov [cs:record + 2], ax
        mov [cs:record + 4], bx
        mov [cs:record + 6], cx
        mov [cs:record + 8], dx
        mov [cs:record + 10], si
        mov [cs:record + 12], di
        retf

escape: mov ss, [cs:hello_cs]
        mov sp, [cs:stack]
        push cs
        pop ds
        push cs
        pop es
        cld
        inc word [record]
        sti
        jmp next

receive:
        call get
        mov [di], al
        inc di
        loop receive
        ret
send:   lodsb
        call put
        loop send
        ret
get:    mov dx, 3FDh
.wait:  in al, dx
        test al, 1
        jz .wait
        mov dx, 3F8h
        in al, dx
        ret
put:    push ax
        mov dx, 3FDh
.wait:  in al, dx
        test al, 20h
        jz .wait
        pop ax
        mov dx, 3F8h
        out dx, al
        ret

hello   db 'PROBE!'
hello_cs dw 0, handler, record, escape
hello_end:
stack   dw 0
registers times 7 dw 0
record  times 7 dw 0
