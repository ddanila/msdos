; Run the binary script OPS.BIN written by test_lfn_stress_qemu.py. Before
; every step its number goes to sector 1 of the hard disk, which belongs to no
; partition and marks the step in the write log. Two result words per step go
; to the debug console.
bits 16
org 100h
    mov sp,stack_top
    mov dx,script
    mov ax,3d00h
    int 21h
    jc quit
    mov bx,ax
    mov dx,ops
    mov cx,0e000h
    mov ah,3fh
    int 21h
    mov ah,3eh
    int 21h
    mov ax,3526h
    int 21h
    mov [old26],bx
    mov [old26+2],es
    mov dx,write_hook
    mov ax,2526h
    int 21h
    push ds
    pop es
    mov si,ops
next:
    push ds
    pop es
    call mark
    inc word [marker]
    lodsb
    mov [armed],byte 0
    cmp al,'F'
    jne .op
    lodsw                       ; which write fails, and whether all after it
    mov [countdown],al
    mov [persistent],ah
    mov [armed],byte 1
    lodsb
.op:
    mov word [result2],0
    cmp al,'Z'
    je done
    mov [op],al
    mov [first],si
    call skip
    mov al,[op]
    cmp al,'C'
    je create
    cmp al,'c'
    je create
    cmp al,'R'
    je rename
    cmp al,'L'
    je list
    mov dx,[first]
    push si
    xor si,si
    xor cx,cx
    mov ax,7141h
    cmp byte [op],'D'
    je .call
    mov ax,7139h
    cmp byte [op],'M'
    je .call
    mov ax,713ah
    cmp byte [op],'X'
    je .call
    cmp byte [op],'T'
    jne .short_delete
    mov ax,7143h
    mov bx,3
    mov cx,6543h
    mov di,2c21h
    jmp short .call
.short_delete:
    mov ax,4100h                ; 'd'
.call:
    stc
    int 21h
    pop si
    jmp report
report:                         ; carry and AX
    jc .error
    xor ax,ax
.error:
    mov [armed],byte 0
    mov dx,0e9h
    out dx,al
    mov al,ah
    out dx,al
    mov ax,[result2]
    out dx,al
    mov al,ah
    out dx,al
    jmp next

create:
    lodsb
    xor ah,ah
    mov [attr],ax
    lodsw
    mov [id],ax
    lodsw
    mov [size],ax
    push si
    mov cx,[attr]
    cmp byte [op],'c'
    je .short
    mov si,[first]
    mov bx,2
    mov dx,10h
    mov ax,716ch
    stc
    int 21h
    jmp short .opened
.short:
    mov dx,[first]
    mov ax,5b00h
    int 21h
.opened:
    jc .out
    mov bx,ax
    mov ax,[id]
    mov di,data
    mov cx,3000
    rep stosw
    mov cx,[size]
    jcxz .close
    mov dx,data
    mov ah,40h
    int 21h
    jc .out
.close:
    mov ah,3eh
    int 21h
.out:
    pop si
    jmp report

rename:
    mov dx,[first]
    mov di,si
    call skip
    push si
    mov ax,7156h
    stc
    int 21h
    pop si
    jmp report

; Count the entries and add up the bytes of their long names.
list:
    push si
    mov word [count],0
    mov dx,[first]
    mov si,1
    mov cx,16h
    mov di,find
    mov ax,714eh
    stc
    int 21h
    jc .end
    mov bx,ax
.entry:
    mov si,find+44
    cmp byte [si],'.'
    jne .add
    cmp word [si+1],'.'
    je .step
    cmp byte [si+1],0
    je .step
.add:
    inc word [count]
    xor ax,ax
.sum:
    lodsb
    add [result2],ax
    or al,al
    jnz .sum
.step:
    mov si,1
    mov di,find
    mov ax,714fh
    stc
    int 21h
    jnc .entry
    push ax
    mov ax,71a1h
    int 21h
    pop ax
    cmp ax,18
    jne .bad
.end:
    mov ax,[count]              ; no error is reported as a count
    pop si
    stc
    jmp report
.bad:
    or ax,8000h
    pop si
    stc
    jmp report

skip:                           ; SI behind the string at SI
    lodsb
    or al,al
    jnz skip
    ret

mark:
    push si
    mov bx,marker
    mov ax,0301h
    mov cx,2
    mov dx,80h
    int 13h
    pop si
    ret

; INT 26h leaves the flags of the caller on the stack.
write_hook:
    cmp byte [cs:armed],0
    je .pass
    cmp byte [cs:countdown],0
    je .fail
    dec byte [cs:countdown]
    jnz .pass
    cmp byte [cs:persistent],0
    je .fail_once
.fail:
    mov ax,0a0ah
    stc
    retf
.fail_once:
    mov byte [cs:armed],0
    jmp short .fail
.pass:
    jmp far [cs:old26]

done:
    push ds
    lds dx,[old26]
    mov ax,2526h
    int 21h
    pop ds
    mov ah,0dh
    int 21h
quit:
    int 20h

script db 'A:\OPS.BIN',0
align 2
old26 dd 0
first dw 0
attr dw 0
id dw 0
size dw 0
count dw 0
result2 dw 0
op db 0
armed db 0
countdown db 0
persistent db 0
marker dw 0
    db 'LFN stress marker'
    times 512-($-marker) db 0
section .bss
data resb 6000
find resb 320
    resb 512
stack_top:
ops:
