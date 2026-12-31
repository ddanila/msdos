; Save the application frame on its own stack. Resident C code runs
; with SS = DS = DGROUP and never borrows the application's DTA.
        .model small,c
        .286
        .data
private_stack db 6144 dup (?)
top_stack label byte
        .code
        extrn service:near
        public install
old21   dd 0
old20   dd 0
old23   dd 0
old24   dd 0
busy    db 0
request db 0
appss   dw 0
appsp   dw 0
last_error dw 0
touched dw 0                    ; another DOS call since the last LFN call

; Error, action and class for AH=59h, following ERR_TABLE_21 and
; ERR_TABLE_24 in the kernel (src/DOS/MS_TABLE.ASM). Zero ends the table.
classes db 2,3,8, 3,3,8, 4,4,1, 5,3,3, 6,4,7, 12,4,7, 15,3,8
        db 16,3,3, 17,3,13, 18,3,8, 19,7,11, 21,7,5, 29,4,5, 30,4,5
        db 32,2,10, 33,2,10, 80,3,12, 82,4,1, 112,4,1
        db 0,4,13

hook proc far
        pushf
        cmp     cs:busy,0
        jne     chain
        cmp     ah,59h
        jne     check_call
        cmp     cs:last_error,0
        je      chain
        mov     ax,cs:last_error
        push    si
        mov     si,offset classes
find_class:
        cmp     byte ptr cs:[si],0
        je      class_found
        cmp     al,cs:[si]
        je      class_found
        add     si,3
        jmp     find_class
class_found:
        mov     bx,cs:[si+1]
        pop     si
        mov     ch,2
        popf
        iret
check_call:
        mov     cs:last_error,0
        cmp     ah,71h
        je      settle
        mov     cs:touched,1
        cmp     ah,4ch          ; release outstanding find handles on exit
        je      handle
        cmp     ah,31h
        je      handle
        or      ah,ah
        jz      handle
chain:
        popf
        jmp     dword ptr cs:old21
; Write what the application has left in the DOS buffers, on any drive, while
; its own critical error handler can still offer a retry. The service fails
; such errors, and DOS then drops the data. Between the steps of a search, or
; when one is closed, nothing is left unless DOS was called since.
settle:
        cmp     al,0a1h
        je      check_touched
        cmp     al,4fh
        jne     write_buffers
check_touched:
        cmp     cs:touched,0
        je      handle
write_buffers:
        push    ax
        mov     ah,0dh
        pushf
        call    dword ptr cs:old21
        pop     ax
handle:
        popf
        push    es
        push    ds
        push    bp
        push    di
        push    si
        push    dx
        push    cx
        push    bx
        push    ax
        mov     cs:request,ah
        mov     cs:busy,1
        mov     cs:appss,ss
        mov     cs:appsp,sp
; An abort inside a nested call would never return here and leave busy set.
; Fail critical errors and ignore Ctrl-C until the service has finished.
        cli
        xor     ax,ax
        mov     ds,ax
        mov     ax,ds:[8ch]
        mov     word ptr cs:old23,ax
        mov     ax,ds:[8eh]
        mov     word ptr cs:old23+2,ax
        mov     ax,ds:[90h]
        mov     word ptr cs:old24,ax
        mov     ax,ds:[92h]
        mov     word ptr cs:old24+2,ax
        mov     word ptr ds:[8ch],offset ignore_break
        mov     word ptr ds:[8eh],cs
        mov     word ptr ds:[90h],offset fail_error
        mov     word ptr ds:[92h],cs
        mov     ax,@data
        mov     ss,ax
        mov     sp,offset top_stack
        mov     ds,ax
        mov     es,ax
        cld
        sti
        push    cs:touched
        push    cs:appss
        push    cs:appsp
        call    service
        cli
        mov     cs:touched,0
        xor     bx,bx
        mov     ds,bx
        mov     bx,word ptr cs:old23
        mov     ds:[8ch],bx
        mov     bx,word ptr cs:old23+2
        mov     ds:[8eh],bx
        mov     bx,word ptr cs:old24
        mov     ds:[90h],bx
        mov     bx,word ptr cs:old24+2
        mov     ds:[92h],bx
        mov     cs:last_error,ax
        mov     ss,cs:appss
        mov     sp,cs:appsp
        mov     bp,sp
        and     word ptr [bp+22],0fffeh
        or      ax,ax
        jz      done
        mov     [bp],ax
        or      word ptr [bp+22],1
done:
        mov     cs:busy,0
        pop     ax
        pop     bx
        pop     cx
        pop     dx
        pop     si
        pop     di
        pop     bp
        pop     ds
        pop     es
        pushf
        cmp     cs:request,71h
        jne     forward
        popf
        iret
forward:
        cmp     cs:request,20h
        je      forward20
        popf
        jmp     dword ptr cs:old21
forward20:
        popf
        jmp     dword ptr cs:old20
hook endp

; INT 20h, also reached by returning to PSP:0. DOS enters its own exit code
; without INT 21h, so release the find handles here.
hook20 proc far
        pushf
        cmp     cs:busy,0
        jne     chain20
        mov     cs:last_error,0
        mov     cs:touched,1
        mov     ah,20h
        jmp     handle
chain20:
        popf
        jmp     dword ptr cs:old20
hook20 endp

fail_error proc far
        mov     al,3
ignore_break label far
        iret
fail_error endp

install proc near
        push    bx
        push    es
        mov     ax,3521h
        int     21h
        mov     word ptr cs:old21,bx
        mov     word ptr cs:old21+2,es
        mov     ax,3520h
        int     21h
        mov     word ptr cs:old20,bx
        mov     word ptr cs:old20+2,es
        push    ds
        push    cs
        pop     ds
        mov     dx,offset hook
        mov     ax,2521h
        int     21h
        mov     dx,offset hook20
        mov     ax,2520h
        int     21h
        pop     ds
        mov     ah,62h
        int     21h
        mov     ax,ss
        sub     ax,bx
        mov     dx,sp
        add     dx,15
        shr     dx,4
        add     ax,dx
        pop     es
        pop     bx
        ret
install endp
        end
