; INT 33h/09h. Each word describes one row, leftmost pixel in bit 15.
; A black outline surrounds the white interior of the arrow.
arrow   dw 7FFFh,3FFFh,1FFFh,0FFFh,07FFh,03FFh,01FFh,00FFh
        dw 007Fh,003Fh,01FFh,10FFh,30FFh,787Fh,0F87Fh,0FCFFh
        dw 0,0,4000h,6000h,7000h,7800h,7C00h,7E00h
        dw 7F00h,7F80h,6C00h,4600h,0600h,0300h,0300h,0

set_shape:
        push    es
        call    erase
        pop     ds
        push    cs
        pop     es
        mov     es:hot_x,bx
        mov     es:hot_y,cx
        mov     si,dx
        mov     di,offset shape
        mov     cx,32
        rep     movsw
        push    cs
        pop     ds
        jmp     draw

; Only the definition belongs in the state saved by function 16h. Keep
; the clipped footprint of the last drawing independent of the new position.
last_x          dw 0
last_y          dw 0
left_edge       dw 0
top_edge        dw 0
span            dw 0
lines           dw 0
first_mask      dw 0
skip_bits       db 0
background      db 256 dup (0)
painted         db 256 dup (0)

; Clip one axis. AX = origin, DX = physical size. Return AX = first
; pixel, BX = pixels skipped in the shape, CX = count. CF if empty.
clip_axis:
        xor     bx,bx
        mov     cx,16
        or      ax,ax
        jns     clip_right
        add     cx,ax
        jle     empty_axis
        sub     bx,ax
        xor     ax,ax
clip_right:
        sub     dx,ax
        jbe     empty_axis
        cmp     cx,dx
        jbe     fits_axis
        mov     cx,dx
fits_axis:
        clc
        ret
empty_axis:
        stc
        ret

; ES points at the BIOS data area. Only touch known framebuffer layouts.
draw_graphics:
        cmp     byte ptr es:[49h],13h
        jne     no_pixels
        cmp     page_number,0
        jne     no_pixels
        call    rounded
        mov     last_x,cx
        mov     last_y,dx
        mov     ax,cx
        shr     ax,1
        sub     ax,hot_x
        mov     dx,320
        call    clip_axis
        jc      no_pixels
        mov     left_edge,ax
        mov     span,cx
        mov     skip_bits,bl
        mov     ax,last_y
        sub     ax,hot_y
        mov     dx,screen_y
        inc     dx
        call    clip_axis
        jc      no_pixels
        mov     top_edge,ax
        mov     lines,cx
        shl     bx,1
        mov     first_mask,bx
        mov     drawn,2
        jmp     raster
no_pixels:
        ret

; erase must preserve BX,CX,DX for INT 33h and the chained video BIOS.
erase_graphics:
        mov     drawn,0
        push    bx
        push    cx
        push    dx
        call    raster
        pop     dx
        pop     cx
        pop     bx
        ret

; Mode 13h. Save both colours so that hiding a cursor does not undo
; application writes. No BIOS calls or allocations in the IRQ path.
raster:
        push    si
        push    bp
        mov     ax,0A000h
        mov     es,ax
        mov     ax,320
        mul     top_edge
        add     ax,left_edge
        mov     di,ax
        mov     bp,lines
        mov     si,first_mask
        xor     bx,bx
vga_row:
        mov     ax,shape[si]
        mov     dx,shape[si+32]
        mov     cl,skip_bits
        shl     ax,cl
        shl     dx,cl
        mov     cx,span
vga_pixel:
        push    ax
        mov     al,es:[di]
        cmp     drawn,0
        je      vga_restore
        mov     background[bx],al
        test    ah,80h
        jnz     vga_xor
        xor     al,al
vga_xor:
        test    dh,80h
        jz      vga_save
        not     al
vga_save:
        mov     painted[bx],al
        jmp     short vga_store
vga_restore:
        cmp     painted[bx],al
        jne     vga_next
        mov     al,background[bx]
vga_store:
        mov     es:[di],al
vga_next:
        pop     ax
        shl     ax,1
        shl     dx,1
        inc     di
        inc     bx
        loop    vga_pixel
        add     di,320
        sub     di,span
        add     si,2
        dec     bp
        jnz     vga_row
        pop     bp
        pop     si
        ret
