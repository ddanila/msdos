; Edge cases of the INT 21h/71h services. The argument selects a group. Every
; case prints its name with OK, or FAIL and AX. See test_lfn_edge_qemu.sh.
bits 16
org 100h

%macro lfn 1                    ; must succeed
    mov ax,%1
    stc
    int 21h
    jc bad
%endmacro
%macro refuse 2                 ; must fail with this error
    mov ax,%1
    stc
    int 21h
    jnc bad
    cmp ax,%2
    jne bad
%endmacro
%macro case 2
    mov dx,%%name
    mov bx,%1
    call run
    jmp short %%next
%%name db %2,'$'
%%next:
%endmacro

    mov al,[82h]
    cmp al,'l'
    je leak
    cmp al,'a'
    je leak
    cmp al,'j'
    je group_join
    cmp al,'c'
    je group_page
    cmp al,'h'
    je group_handles
    cmp al,'n'
    je group_not_ready
    cmp al,'b'
    je group_phantom
    cmp al,'x'
    jne group_main
    mov al,1
    out 0f4h,al

group_main:
    case readonly,'readonly'
    case readonly_empty,'readonly_empty'
    case foreign,'foreign'
    case letter_case,'letter_case'
    case own_alias,'own_alias'
    case devices,'devices'
    case not_a_device,'not_a_device'
    case wildcards,'wildcards'
    case trailing_dot,'trailing_dot'
    case all_attributes,'all_attributes'
    case delete_while_listing,'delete_while_listing'
    case failed_move,'failed_move'
    int 20h
group_join:
    case join_find,'join_find'
    case join_open,'join_open'
    int 20h
group_page:
    case page,'page'
    int 20h
group_handles:
    case handles,'handles'
    int 20h
group_phantom:
    case phantom,'phantom'
    int 20h
group_not_ready:
    ; An Abort answer would end this program inside the service.
    mov dx,abort
    mov ax,2524h
    int 21h
    case not_ready,'not_ready'
    int 20h

run:
    mov [frame],sp
    push bx
    mov ah,9
    int 21h
    mov dx,space
    mov ah,9
    int 21h
    pop bx
    call bx
    mov dx,good
    jmp short say
bad:
    mov sp,[frame]
    push ax
    mov dx,failed
    mov ah,9
    int 21h
    pop ax
    call hex
    mov dx,crlf
say:
    mov ah,9
    int 21h
    ret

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

abort:
    mov al,2
    iret

; Fill the table of find handles and end without closing them. 'l' ends with
; INT 20h, 'a' through Abort in a conventional call, which passes no hook.
leak:
    mov cx,8
.next:
    push cx
    mov dx,any
    mov si,1
    mov cx,16h
    mov di,buf
    mov ax,714eh
    stc
    int 21h
    pop cx
    loop .next
    cmp byte [82h],'a'
    jne .exit
    mov dx,abort
    mov ax,2524h
    int 21h
    mov dx,no_disk
    mov ax,3d00h
    int 21h
    mov dx,crlf                 ; not reached
    mov ah,9
    int 21h
.exit:
    int 20h

; DS:SI name, CX attributes. Returns the handle in BX.
create:
    mov bx,1
    mov dx,10h
    lfn 716ch
    mov bx,ax
    ret
make:
    xor cx,cx
    call create
    lfn 3e00h
    ret
; DS:DX pattern, returns AX of find first, with the handle closed again.
; "*." also matches the entries "." and "..", so some cases want files only.
find_files:
    mov si,1
    xor cx,cx
    jmp short find_mask
find:
    mov si,1
    mov cx,16h
find_mask:
    mov di,buf
    mov ax,714eh
    stc
    int 21h
    jc .ret
    mov bx,ax
    mov ax,71a1h
    int 21h
.ret:
    ret
; The long name in the find data must equal DS:SI, including case.
same_name:
    mov di,buf+44
.loop:
    lodsb
    scasb
    jne bad
    or al,al
    jnz .loop
    ret

readonly:
    mov si,ro
    mov cx,1
    call create
    mov dx,payload
    mov cx,5
    lfn 4000h
    lfn 3e00h
    mov si,ro
    jmp short check_readonly
readonly_empty:
    mov si,ro2
    mov cx,1
    call create
    lfn 3e00h
    mov si,ro2
check_readonly:
    mov dx,si
    xor bx,bx
    lfn 7143h
    test cl,1
    jz bad
    ret

; The name of this file has a character of no OEM page. The host checks that
; its slots are gone.
foreign:
    mov dx,foreign_alias
    xor si,si
    lfn 7141h
    ret

letter_case:
    mov si,lower
    call make
    mov dx,lower
    mov di,mixed
    lfn 7156h
    mov dx,lower
    call find
    jc bad
    mov si,mixed_name
    call same_name
    ret

own_alias:
    mov si,longer
    call make
    mov dx,longer
    mov di,longer_alias
    lfn 7156h
    mov dx,longer_alias
    call find
    jc bad
    mov si,longer_name
    call same_name
    ret

devices:
    mov si,nul
    mov bx,1
    xor cx,cx
    mov dx,1
    lfn 716ch
    mov bx,ax
    mov ax,4400h
    int 21h
    test dl,80h
    jz bad
    lfn 3e00h
    mov si,nul_ext
    mov bx,1
    mov dx,11h
    lfn 716ch
    mov bx,ax
    lfn 3e00h
    ret

not_a_device:
    mov si,com_1
    call make
    ; No file may take the name of a port.
    mov si,com_9
    mov bx,1
    xor cx,cx
    mov dx,10h
    refuse 716ch,5
    ret

wildcards:
    mov si,bare
    call make
    mov si,plain
    call make
    mov si,long_ext
    call make
    mov dx,p_noext
    call find_files
    jc bad
    mov si,bare_name
    call same_name
    mov dx,p_plain_noext
    call find_files
    jnc bad
    mov dx,p_marks
    call find_files
    jc bad
    mov si,plain_name
    call same_name
    mov dx,p_marks_bare
    call find_files
    jc bad
    mov dx,p_three
    call find_files
    jnc bad
    ret

trailing_dot:
    mov si,bare_dot
    xor bx,bx
    xor cx,cx
    mov dx,1
    lfn 716ch
    mov bx,ax
    lfn 3e00h
    ret

all_attributes:
    mov dx,any
    mov si,1
    mov cx,3fh
    call find_mask
    jc bad
    mov dx,any
    mov si,1
    mov cx,8
    mov di,buf
    refuse 714eh,7100h
    ret

; Every step must see the deletion made since the previous one.
delete_while_listing:
    mov cx,20
.make:
    push cx
    add cl,'A'
    mov [many_letter],cl
    mov si,many
    call make
    pop cx
    loop .make
    mov dx,p_many
    mov si,1
    xor cx,cx
    mov di,buf
    lfn 714eh
    mov bx,ax
    mov bp,0
.next:
    inc bp
    push bx
    mov si,buf+44
    mov di,many_name
.copy:
    lodsb
    stosb
    or al,al
    jnz .copy
    mov dx,many
    xor si,si
    lfn 7141h
    pop bx
    mov si,1
    mov di,buf
    mov ax,714fh
    int 21h
    jnc .next
    cmp ax,18
    jne bad
    mov ax,bp
    cmp ax,20
    jne bad
    lfn 71a1h
    mov dx,p_many
    call find
    jnc bad
    ret

; The root has one free slot. SUB has a deleted entry in front of the file.
failed_move:
    mov dx,mover
    mov di,target
    refuse 7156h,112
    mov ah,59h
    xor bx,bx
    int 21h
    cmp ax,112
    jne bad
    mov al,bh
    cmp bh,1                    ; out of resources
    jne bad
    mov dx,mover
    xor bx,bx
    lfn 7143h
    ret

join_find:
    mov dx,joined
    mov si,1
    mov cx,16h
    mov di,buf
    refuse 714eh,7100h
    ret
join_open:
    mov si,joined_file
    xor bx,bx
    xor cx,cx
    mov dx,1
    refuse 716ch,7100h
    ret

page:
    mov ax,6601h
    int 21h
    mov ax,bx
    cmp bx,865
    jne bad
    mov dx,accent
    xor cx,cx
    lfn 3c00h
    mov bx,ax
    lfn 3e00h
    mov dx,accent_alias         ; DOS stores the name in upper case
    xor bx,bx
    lfn 7143h
    ; There is no table to write such a name in UTF-16.
    mov si,accent_new
    mov bx,1
    xor cx,cx
    mov dx,10h
    refuse 716ch,3
    ret

handles:
    mov dx,any
    call find
    jc bad
    ret

; Drive B: of a machine with one floppy drive. The names fill more than one
; cluster, so the directory has to be followed through the FAT and extended.
phantom:
    mov dx,phantom_dir
    lfn 7139h
    mov cx,6
.next:
    push cx
    mov si,phantom_name
    call make
    inc byte [phantom_digit]
    pop cx
    loop .next
    mov dx,phantom_last
    call find
    jc bad
    ret

not_ready:
    mov dx,no_disk
    mov si,1
    mov cx,16h
    mov di,buf
    mov ax,714eh
    stc
    int 21h
    jnc bad
    mov dx,any
    call find
    jc bad
    ret

space db ' $'
good db 'OK',13,10,'$'
failed db 'FAIL $'
crlf db 13,10,'$'
payload db 'hello'
ro db 'C:\WORK\Read only file.txt',0
ro2 db 'C:\WORK\Read only empty.txt',0
foreign_alias db 'C:\WORK\FOREIG~1.TXT',0
lower db 'C:\WORK\readme.txt',0
mixed db 'C:\WORK\'
mixed_name db 'ReadMe.txt',0
longer db 'C:\WORK\Some long name.txt',0
longer_alias db 'C:\WORK\'
longer_name db 'SOMELO~1.TXT',0
nul db 'NUL',0
nul_ext db 'C:\WORK\nul.txt',0
com_1 db 'C:\WORK\Com 1.txt',0
com_9 db 'C:\WORK\com9.txt',0
bare db 'C:\WORK\WILD\MAKEFILE',0
bare_name db 'MAKEFILE',0
bare_dot db 'C:\WORK\WILD\MAKEFILE.',0
plain db 'C:\WORK\WILD\A.TXT',0
plain_name db 'A.TXT',0
long_ext db 'C:\WORK\WILD\Page.html',0
p_noext db 'C:\WORK\WILD\*.',0
p_plain_noext db 'C:\WORK\WILD\A*.',0
p_marks db 'C:\WORK\WILD\A???????.???',0
p_marks_bare db 'C:\WORK\WILD\MAKEFILE.???',0
p_three db 'C:\WORK\WILD\Page.????x',0
any db 'C:\WORK\*.*',0
many db 'C:\WORK\'
many_name db 'Many files '
many_letter db 'A.txt',0
p_many db 'C:\WORK\Many*.txt',0
mover db 'C:\SUB\Long report name.txt',0
target db 'C:\Another long target.txt',0
joined db 'C:\DATA\*.*',0
joined_file db 'C:\DATA\FILE.TXT',0
accent db 'C:\WORK\CAF',82h,'.TXT',0
accent_alias db 'C:\WORK\CAF',90h,'.TXT',0
accent_new db 'C:\WORK\New caf',82h,'.txt',0
phantom_dir db 'B:\On drive B',0
phantom_last db 'B:\On drive B\*6.txt',0
phantom_name db 'B:\On drive B\'
    times 150 db 'n'
phantom_digit db '1.txt',0
no_disk db 'B:\*.*',0
frame dw 0
buf times 320 db 0
