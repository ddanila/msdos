bits 16
org 100h

%macro call21 1
    mov ax,%1
    mov [where],word $
    stc
    int 21h
    jc fail
%endmacro

    push ds
    pop es
    mov dx,root
    mov di,buf
    mov cx,16
    call21 71a0h
    test bx,4000h
    jz fail
    cmp cx,255
    jne fail

    mov dx,pattern
    mov si,1
    mov cx,16h
    mov di,buf
    call21 714eh
    mov bx,ax
    mov si,buf+44
    mov di,fixture
    mov cx,fixture_end-fixture
    repe cmpsb
    jne fail
    call21 71a1h
    ; 2000-01-01 midnight in 100 ns units since 1601.
    mov dx,pattern
    xor si,si
    xor cx,cx
    mov di,buf
    call21 714eh
    mov bx,ax
    cmp dword [buf+20],256d4000h
    jne fail
    cmp dword [buf+24],01bf53ebh
    jne fail
    call21 71a1h
    mov si,fixture
    mov di,buf
    mov cx,1
    call21 7160h
    mov dx,buf
    call21 3d00h
    mov bx,ax
    call21 3e00h
    mov dx,folder
    call21 7139h
    mov dx,folder
    call21 713bh
    xor dx,dx
    mov si,buf
    call21 7147h
    mov di,folder
    mov si,buf
    mov cx,folder_end-folder
    repe cmpsb
    jne fail
    mov si,original
    call create
    mov si,second
    call create
    ; Both long names have the same sanitized prefix. Each alias must
    ; be independently usable by a legacy application.
    mov dx,short1
    call21 3d00h
    mov bx,ax
    call21 3e00h
    mov dx,short2
    call21 3d00h
    mov bx,ax
    call21 3e00h
    mov dx,both
    mov si,1
    xor cx,cx
    mov di,buf
    call21 714eh
    mov bx,ax
    mov si,1
    call21 714fh
    mov ax,714fh
    int 21h
    jnc fail
    cmp ax,18
    jne fail
    call21 71a1h
    mov ax,714fh
    int 21h
    jnc fail
    cmp ax,6
    jne fail
    mov dx,original
    mov di,renamed
    call21 7156h
    mov dx,second
    xor si,si
    call21 7141h
    mov dx,renamed
    xor bx,bx
    call21 7143h
    mov si,renamed
    xor bx,bx
    xor cx,cx
    mov dx,1
    call21 716ch
    mov bx,ax
    mov cx,5
    mov dx,buf
    call21 3f00h
    cmp ax,5
    jne fail
    mov di,buf
    mov si,payload
    mov cx,5
    repe cmpsb
    jne fail
    call21 3e00h
    mov si,wide1
    call create
    mov si,wide2
    call create
    mov si,wide3
    call create
    mov si,wide4
    call create
    mov dx,wide1
    call21 7141h
    mov dx,wide2
    call21 7141h
    mov dx,wide3
    call21 7141h
    mov dx,wide4
    call21 7141h
    mov si,accent
    call create
    mov dx,root
    call21 713bh
    mov ah,19h
    int 21h
    cmp al,2
    jne success
    ; No label was installed. VFAT metadata has the volume bit set,
    ; but must be invisible to the conventional DOS label search.
    mov dx,all_names
    mov cx,8
    mov ah,4eh
    int 21h
    jnc fail
    ; Damaged chains must be reachable only by the short name.
    mov dx,broken
    xor bx,bx
    mov ax,7143h
    int 21h
    jnc fail
    cmp ax,2
    jne fail
    mov dx,broken_alias
    xor bx,bx
    call21 7143h
    mov si,nospace
    mov bx,2
    xor cx,cx
    mov dx,10h
    mov ax,716ch
    int 21h
    jnc fail
    cmp ax,112
    jne fail
    xor bx,bx
    mov ah,59h
    int 21h
    cmp ax,112
    jne fail
success:
    mov dx,pass
    jmp exit
create:
    mov bx,2
    xor cx,cx
    mov dx,10h
    call21 716ch
    mov bx,ax
    mov dx,payload
    mov cx,5
    call21 4000h
    call21 3e00h
    ret
fail:
    push ax
    mov ax,[where]
    call hex
    pop ax
    call hex
    mov dx,bad
exit:
    mov ah,9
    int 21h
    mov al,1
    out 0f4h,al
    int 20h
hex:
    mov bx,ax
    mov cx,4
.loop:
    rol bx,4
    mov dl,bl
    and dl,15
    add dl,'0'
    cmp dl,'9'
    jbe .emit
    add dl,7
.emit:
    mov ah,2
    int 21h
    loop .loop
    ret
; 19 slots per name. Force a FAT chain extension on both media.
%macro wide 1
    times 230 db 'z'
    db %1, '.txt', 0
%endmacro
wide1: wide '1'
wide2: wide '2'
wide3: wide '3'
wide4: wide '4'
accent db 'Caf',82h,' test.txt',0
short1 db 'SIMILA~1.TXT',0
short2 db 'SIMILA~2.TXT',0
both db 'Similar*.txt',0
all_names db '*.*',0
broken db 'Damaged chain.txt',0
broken_alias db 'DAMAGE~1.TXT',0
nospace db 'No space available.txt',0
where dw 0
pass db 'LFN_PASS',13,10,'$'
bad db ' LFN_FAIL (offset and AX in hex)',13,10,'$'
root db '\',0
pattern db 'Host*.*',0
fixture db 'Host generated long name.txt',0
fixture_end:
folder db 'Long directory name',0
folder_end:
original db 'Similar filename one.txt',0
second db 'Similar filename two.txt',0
renamed db 'Renamed file on disk.txt',0
payload db 'hello'
buf times 320 db 0
