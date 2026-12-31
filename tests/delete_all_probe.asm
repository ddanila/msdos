; Clear the root directory of B: with the FCB call that deletes every entry:
; attributes 1Fh and only question marks as the name.
org 100h
    mov ah,13h
    mov dx,fcb
    int 21h
    mov dx,passed
    or al,al
    jz .show
    mov dx,failed
.show:
    mov ah,9
    int 21h
    mov ah,0dh
    int 21h
    mov ax,4c00h
    int 21h
fcb db 0ffh,0,0,0,0,0,1fh,2
    times 11 db '?'
    times 25 db 0
passed db 'DELETE_ALL_DONE',13,10,'$'
failed db 'DELETE_ALL_ERROR',13,10,'$'
