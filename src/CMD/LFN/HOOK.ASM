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
busy    db 0
request db 0
appss   dw 0
appsp   dw 0
last_error dw 0

hook proc far
        pushf
        cmp     cs:busy,0
        jne     chain
        cmp     ah,59h
        jne     check_call
        cmp     cs:last_error,0
        je      chain
        mov     ax,cs:last_error
        mov     bx,0803h
        mov     ch,2
        popf
        iret
check_call:
        mov     cs:last_error,0
        cmp     ah,71h
        je      handle
        cmp     ah,4ch          ; release outstanding find handles on exit
        je      handle
        or      ah,ah
        jz      handle
chain:
        popf
        jmp     dword ptr cs:old21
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
        mov     ax,@data
        mov     ss,ax
        mov     sp,offset top_stack
        mov     ds,ax
        mov     es,ax
        cld
        sti
        push    cs:appss
        push    cs:appsp
        call    service
        cli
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
        popf
        jmp     dword ptr cs:old21
hook endp

install proc near
        push    bx
        push    es
        mov     ax,3521h
        int     21h
        mov     word ptr cs:old21,bx
        mov     word ptr cs:old21+2,es
        push    ds
        push    cs
        pop     ds
        mov     dx,offset hook
        mov     ax,2521h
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
