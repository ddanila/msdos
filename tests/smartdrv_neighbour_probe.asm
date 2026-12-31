; Write single sectors through INT 13h. The sectors around them must not change.
; The test script has filled this track, cylinder 5 of head 1, with 5Ah.
org 100h
    cld
    mov si,3                ; the first write fetches the track, the next find it
.next:
    mov bx,record
    mov ax,0301h
    mov cx,si
    call disk
    mov bx,back
    mov ax,0209h
    mov cl,1
    call disk
    call check
    add si,2
    cmp si,9
    jb .next
    mov dx,passed
    jmp finish
check:                      ; written: the odd sectors from 3 to SI
    mov di,back
    mov bx,1
.sector:
    mov ax,5a5ah
    cmp bx,3
    jb .expect
    cmp bx,si
    ja .expect
    test bl,1
    jz .expect
    mov ax,0c3c3h
.expect:
    mov cx,256
    repe scasw
    jne fail
    inc bx
    cmp bx,9
    jbe .sector
    ret
disk:                       ; AX, CL = sector, BX = buffer
    mov ch,5
    mov dx,0180h
    int 13h
    jc fail
    ret
fail:
    mov dx,failed
finish:
    mov ah,9
    int 21h
    mov ax,4c00h
    int 21h
passed db 'NEIGHBOUR_PASS',13,10,'$'
failed db 'NEIGHBOUR_FAIL',13,10,'$'
record times 512 db 0c3h
    times 512 db 0ffh       ; what a write that is too long would add
section .bss
back resb 512*9
