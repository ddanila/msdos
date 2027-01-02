; INT 33h/18h-19h. Each record has a mask and a far callback, like the
; primary handler. Bits 5..7 select Shift/Ctrl/Alt, not wheel or buttons.
alternate_set:
        mov     _AX,0FFFFh
        or      cx,cx
        jz      by_address
        test    cx,0FF00h
        jnz     alternate_done
        test    cl,0E0h
        jz      alternate_done
        test    cl,1Fh
        jz      alternate_done
        mov     ax,es
        or      ax,dx
        jz      remove_mask
        xor     di,di
        mov     si,offset alternates
find_slot:
        mov     al,[si]
        xor     al,cl
        test    al,0E0h
        jz      put_slot
        cmp     byte ptr [si],0
        jne     occupied
        mov     di,si
occupied:
        add     si,6
        cmp     si,offset alternates+18
        jb      find_slot
        or      di,di
        jz      alternate_done
        mov     si,di
put_slot:
        mov     [si],cx
        mov     [si+2],dx
        mov     [si+4],es
        mov     _AX,18h
alternate_done:
        ret
by_address:
        mov     ax,es
        mov     si,offset alternates
scan_address:
        cmp     word ptr [si],0
        je      next_address
        cmp     [si+2],dx
        jne     next_address
        cmp     [si+4],ax
        je      clear_slot
next_address:
        add     si,6
        cmp     si,offset alternates+18
        jb      scan_address
        ret
remove_mask:
        call    lookup_slot
        jne     alternate_done
clear_slot:
        xor     cx,cx
        mov     es,cx
        xor     dx,dx
        jmp     put_slot
alternate_get:
        mov     _CX,0
        or      cx,cx
        jz      alternate_done
        call    lookup_slot
        jne     alternate_done
        mov     _CX,cx
        mov     ax,[si+2]
        mov     _DX,ax
        mov     ax,[si+4]
        mov     _BX,ax
        ret
lookup_slot:
        mov     si,offset alternates
lookup_more:
        cmp     [si],cx
        je      alternate_done
        add     si,6
        cmp     si,offset alternates+18
        jb      lookup_more
        or      si,si
        ret

; Prefer a matching modifier combination. Primary events keep their
; original three-button and wheel bits. Return DS:BP -> mask, AX = event.
choose_handler:
        mov     ax,40h
        mov     es,ax
        mov     al,es:[17h]
        test    al,1
        jz      shifts_known
        or      al,2
shifts_known:
        and     al,0Eh
        jz      use_primary
        shl     al,1
        shl     al,1
        shl     al,1
        shl     al,1
        mov     si,offset alternates
try_alternate:
        mov     bl,[si]
        xor     bl,al
        test    bl,0E0h
        jnz     try_next
        mov     bx,bp
        and     bx,1Fh
        test    bx,[si]
        jz      use_primary
        xor     ah,ah
        or      ax,bx
        mov     bp,si
        ret
try_next:
        add     si,6
        cmp     si,offset alternates+18
        jb      try_alternate
use_primary:
        mov     ax,bp
        mov     bp,offset handler_mask
        ret
