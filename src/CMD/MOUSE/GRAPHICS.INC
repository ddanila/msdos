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
        mov     al,es:[49h]
        cmp     al,13h
        je      supported
        cmp     al,4
        jb      no_pixels
        cmp     al,6
        ja      no_pixels
supported:
        mov     video_mode,al
        cmp     page_number,0
        jne     no_pixels
        call    rounded
        mov     last_x,cx
        mov     last_y,dx
        mov     ax,cx
        mov     dx,640
        cmp     round_x,0FFFFh
        je      full_width
        shr     ax,1
        shr     dx,1
full_width:
        sub     ax,hot_x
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
        cmp     video_mode,13h
        jne     packed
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
raster_done:
        pop     bp
        pop     si
        ret

; At most five bytes per row in 2-bit CGA, three for a single bit plane.
video_mode      db 0
row_bytes       dw 0
row_start       dw 16 dup (0)
screen_bits     db 80 dup (0)
cursor_bits     db 80 dup (0)

packed:
        cmp     drawn,0
        je      cga
        call    align_masks
cga:    mov     ax,0B800h
        mov     es,ax
        xor     si,si
        xor     bx,bx
        mov     bp,lines
cga_row:
        mov     di,row_start[si]
        mov     cx,row_bytes
cga_byte:
        mov     al,es:[di]
        cmp     drawn,0
        je      cga_restore
        mov     background[bx],al
        and     al,screen_bits[bx]
        xor     al,cursor_bits[bx]
        mov     painted[bx],al
        jmp     short cga_write
cga_restore:
        ; Expand a mismatch to cover both bits of a mode 4/5 pixel.
        mov     ah,al
        xor     al,painted[bx]
        cmp     video_mode,6
        je      cga_merge
        mov     dl,al
        and     al,55h
        and     dl,0AAh
        shr     dl,1
        or      al,dl
        mov     dl,al
        shl     dl,1
        or      al,dl
cga_merge:
        xor     ah,background[bx]
        and     al,ah
        xor     al,background[bx]
cga_write:
        mov     es:[di],al
        inc     di
        inc     bx
        loop    cga_byte
        add     si,2
        dec     bp
        jnz     cga_row
        jmp     raster_done

; Expand each shape row to byte boundaries. Uncovered pixels retain
; AND=1, XOR=0, including both ends of a partially covered byte.
align_masks:
        push    cs
        pop     es
        mov     di,offset screen_bits
        mov     cx,40
        mov     ax,0FFFFh
        rep     stosw
        inc     ax
        mov     cx,40
        rep     stosw
        mov     bp,top_edge
        mov     si,first_mask
        xor     bx,bx
        xor     di,di
align_row:
        mov     ax,bp
        shr     ax,1
        pushf
        mov     dx,80
        mul     dx
        popf
        jnc     even_row
        add     ax,2000h
even_row:
        mov     dx,left_edge
        mov     cl,3
        cmp     video_mode,6
        jae     one_bit
        dec     cl
one_bit:
        shr     dx,cl
        add     ax,dx
        mov     row_start[di],ax
        mov     cx,left_edge
        mov     ch,80h
        cmp     video_mode,6
        jae     start_bit
        mov     ch,0C0h
        shl     cl,1
start_bit:
        and     cl,7
        ror     ch,cl
        mov     ax,shape[si]
        mov     dx,shape[si+32]
        mov     cl,skip_bits
        shl     ax,cl
        shl     dx,cl
        mov     cl,byte ptr span
        push    bx
align_pixel:
        shl     ax,1
        jc      keep_screen
        xor     screen_bits[bx],ch
keep_screen:
        shl     dx,1
        jnc     keep_cursor
        or      cursor_bits[bx],ch
keep_cursor:
        dec     cl
        jz      end_row
        cmp     video_mode,6
        jae     next_bit
        ror     ch,1
next_bit:
        ror     ch,1
        jnc     align_pixel
        inc     bx
        jmp     short align_pixel
end_row:
        inc     bx
        pop     ax
        sub     ax,bx
        neg     ax
        mov     row_bytes,ax
        inc     bp
        add     si,2
        add     di,2
        mov     ax,di
        shr     ax,1
        cmp     ax,lines
        jb      align_row
        ret
