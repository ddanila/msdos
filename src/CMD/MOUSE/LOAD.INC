; Re-execute with DOS's upper-first strategy before probing any hardware.
; The child receives its own PSP, environment, MCB owner and command tail.
; On EXEC failure the original process installs in conventional memory.
force_low       db 0
strategy        dw 0
link_state      dw 0
exec_block      dw 0,80h,0,5Ch,0,6Ch,0
exec_path       dd 0

place_driver:
        mov     ax,cs
        cmp     ax,0A000h
        jae     placed
        cmp     force_low,0
        jne     placed
        mov     ax,5800h
        int     21h
        jc      placed
        test    al,80h
        jnz     placed
        mov     strategy,ax
        mov     ax,5802h
        int     21h
        jc      placed
        xor     ah,ah
        mov     link_state,ax
        mov     ax,5803h
        mov     bx,1
        int     21h
        jc      placed
        mov     ax,5801h
        mov     bx,80h
        int     21h
        jc      restore_dos
        mov     es,ds:[2Ch]
        xor     di,di
        xor     ax,ax
        mov     cx,7FFFh
find_path:
        repne   scasb
        jcxz    restore_dos
        cmp     byte ptr es:[di],0
        jne     find_path
        cmp     word ptr es:[di+1],1
        jne     restore_dos
        add     di,3
        mov     word ptr exec_path,di
        mov     word ptr exec_path+2,es
        mov     exec_block+4,cs
        mov     exec_block+8,cs
        mov     exec_block+12,cs
        push    cs
        pop     es
        mov     bx,offset exec_block
        lds     dx,exec_path
        mov     ax,4B00h
        int     21h
        push    cs
        pop     ds
        jc      restore_dos
        mov     ah,4Dh
        int     21h
        push    ax
        call    restore_dos
        pop     ax
        mov     ah,4Ch
        int     21h
restore_dos:
        mov     ax,5801h
        mov     bx,strategy
        int     21h
        mov     ax,5803h
        mov     bx,link_state
        int     21h
placed: ret

; DOS merges adjacent free MCBs on an allocation scan. After freeing a
; high PSP, coalesce the UMB with its former environment and free tail.
free_driver:
        mov     ax,es
        cmp     ax,0A000h
        jae     free_upper
        mov     ah,49h
        int     21h
        ret
free_upper:
        mov     ax,5800h
        int     21h
        mov     strategy,ax
        mov     ax,5802h
        int     21h
        xor     ah,ah
        mov     link_state,ax
        mov     ax,5803h
        mov     bx,1
        int     21h
        mov     ah,49h
        int     21h
        mov     ax,5801h
        mov     bx,40h
        int     21h
        mov     ah,48h
        mov     bx,0FFFFh
        int     21h
        jmp     restore_dos
