bits 16
cpu 286
org 100h

start:
    push cs
    pop ds

    ; COMMAND's catalogs start at the first byte of the HMA tail.
    mov ax, 0ffffh
    mov es, ax
    mov ax, [es:TAIL_FLOOR]
    cmp ax, MINIMUM_FLOOR
    jb failure
    mov [catalog], ax
    add ax, CATALOG_BYTES
    mov [catalog_end], ax
%ifdef TABLES_IN_HMA
    mov ax, [catalog]
%else
    mov ax, [16h]               ; parent PSP: the permanent COMMAND shell
    mov es, ax
    xor ax, ax
%endif
    mov [tables], ax
    mov [tables + 2], es

    mov si, ax
    add si, CLASS_PTRS
    mov cx, 5
    xor dx, dx                  ; retained classes copied to HMA
.class_loop:
    cmp word [es:si + 2], 0ffffh
    jne .nonresident_class
    mov bx, [es:si]
    cmp bx, [catalog]
    jb failure
    cmp bx, [catalog_end]
    jae failure
    push es
    mov ax, 0ffffh
    mov es, ax
    cmp byte [es:bx], 0ffh
    pop es
    jne failure
    inc dx
    jmp .next_class
.nonresident_class:
.next_class:
    add si, 4
    loop .class_loop
    cmp dx, 2
    jne failure

    mov ax, 122eh
    mov dl, 4
    int 2fh
    mov ax, es
    cmp ax, 0ffffh
    jne failure
    ; DOS's published pointer and COMMAND's cached lookup must agree. EXEC
    ; may overwrite the old low catalog even when the public pointer is high.
    push es
    les bx, [tables]
    cmp word [es:bx + CRITICAL_PTR + 2], ax
    jne failure
    cmp word [es:bx + CRITICAL_PTR], di
    jne failure
    pop es
    cmp byte [es:di], 0ffh
    jne failure
    cmp byte [es:di + 1], 6
    jne failure
    cmp byte [es:di + 2], 16h
    jne failure
    cmp byte [es:di + 3], 15h
    jne failure
    mov dx, success_message
    mov ah, 09h
    int 21h
    mov ax, 4c00h
    int 21h

failure:
    mov dx, failure_message
    mov ah, 09h
    int 21h
    mov ax, 4c01h
    int 21h

tables      dd 0              ; COMMAND's pointer tables
catalog     dw 0
catalog_end dw 0
success_message db 'COMMAND_CATALOG_HMA_PASS', 13, 10, '$'
failure_message db 'COMMAND_CATALOG_HMA_FAILURE', 13, 10, '$'
