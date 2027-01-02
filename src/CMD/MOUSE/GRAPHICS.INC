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
        cmp     vbe_mode,1
        jne     not_vbe
        mov     al,0FFh
        jmp     supported
not_vbe:
        cmp     screen_x,719
        jne     not_herc
        mov     video_mode,7
        mov     ax,0B000h
        cmp     byte ptr es:[49h],5
        jne     mono_page
        mov     ax,0B800h
mono_page:
        mov     mono_segment,ax
        jmp     position_shape
not_herc:
        mov     al,es:[49h]
        cmp     al,13h
        je      supported
        cmp     al,0Dh
        jae     planar_mode
        cmp     al,4
        jb      no_pixels
        cmp     al,6
        ja      no_pixels
        jmp     short supported
planar_mode:
        cmp     al,12h
        ja      no_pixels
        mov     video_mode,al
        mov     ax,page_number
        mul     word ptr es:[4Ch]
        or      dx,dx
        jnz     no_pixels
        mov     page_base,ax
        mov     cl,14
        mov     dx,word ptr es:[4Ch]
        dec     dx
        add     ax,dx
        jc      no_pixels
        shr     ax,cl
        cmp     al,banks
        jae     no_pixels
        jmp     short position_shape
supported:
        mov     video_mode,al
        cmp     page_number,0
        jne     no_pixels
position_shape:
        call    rounded
        mov     last_x,cx
        mov     last_y,dx
        mov     ax,cx
        mov     dx,screen_x
        inc     dx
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
        cmp     video_mode,0FFh
        je      vbe_raster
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
        call    colour_pixel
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

colour_pixel:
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
        ret

mono_segment    dw 0
; At most five bytes per row in 2-bit CGA, three for a single bit plane.
video_mode      db 0
row_bytes       dw 0
row_start       dw 16 dup (0)
screen_bits     db 80 dup (0)
cursor_bits     db 80 dup (0)

packed:
        cmp     drawn,0
        je      masks_ready
        call    align_masks
masks_ready:
        cmp     video_mode,7
        jne     other_packed
        mov     ax,mono_segment
        jmp     short cga_segment
other_packed:
        cmp     video_mode,6
        ja      planar
cga:    mov     ax,0B800h
cga_segment:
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
        jae     cga_merge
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
        cmp     video_mode,6
        jbe     banked
        cmp     video_mode,7
        jne     ega_pitch
        shr     ax,1
        shr     ax,1
        mov     dx,90
        mul     dx
        mov     dx,bp
        mov     cl,13
        shl     dx,cl
        and     dx,6000h
        add     ax,dx
        jmp     short even_row
ega_pitch:
        mov     dx,80
        cmp     video_mode,0Dh
        jne     pitch_known
        mov     dx,40
pitch_known:
        mul     dx
        add     ax,page_base
        jmp     short even_row
banked:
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

; Each plane occupies at most 16 rows of 3 bytes in background/painted.
; Before restoring anything, collect changes across ALL planes. A change
; to even one bit of a colour protects the entire pixel.
page_base       dw 0
banks           db 4                    ; 16 KB per plane in each EGA bank
adapter         db 0                    ; 0 BIOS defaults, 1 EGA.SYS, 2 VGA
changed_bits    db 48 dup (0)
plane           db 0
checking        db 0
seq_index       db 0
gc_index        db 0
; Register numbers, normal BIOS values and temporary raster settings.
; The first entry belongs to the sequencer, the rest to the GC.
indices         db 2,1,3,4,5,8
previous        db 15,0,0,0,0,255
settings        db 1,0,0,0,0,255
REG_COUNT       equ $-settings

planar:
        call    save_video
        mov     si,offset settings
        call    program_video
        mov     checking,0
        cmp     drawn,0
        jne     plane_pass
        push    cs
        pop     es
        mov     di,offset changed_bits
        xor     ax,ax
        mov     cx,24
        rep     stosw
        inc     checking
plane_pass:
        mov     ax,0A000h
        mov     es,ax
        mov     plane,0
        xor     bx,bx
select_plane:
        mov     cl,plane
        mov     ax,0102h
        shl     ah,cl
        mov     dx,3C4h
        call    out_crtc
        mov     al,4
        mov     ah,cl
        mov     dx,3CEh
        call    out_crtc
        xor     si,si
        xor     bp,bp
plane_row:
        mov     di,row_start[si]
        mov     cx,row_bytes
plane_byte:
        mov     al,es:[di]
        cmp     drawn,0
        je      plane_erase
        mov     background[bx],al
        and     al,ds:screen_bits[bp]
        xor     al,ds:cursor_bits[bp]
        mov     painted[bx],al
        jmp     short plane_store
plane_erase:
        cmp     checking,0
        je      plane_merge
        xor     al,painted[bx]
        or      ds:changed_bits[bp],al
        jmp     short plane_next
plane_merge:
        xor     al,background[bx]
        and     al,ds:changed_bits[bp]
        xor     al,background[bx]
plane_store:
        mov     es:[di],al
plane_next:
        inc     bx
        inc     bp
        inc     di
        loop    plane_byte
        add     si,2
        mov     ax,si
        shr     ax,1
        cmp     ax,lines
        jb      plane_row
        inc     plane
        cmp     plane,4
        jb      select_plane
        cmp     checking,0
        je      finish_planes
        dec     checking
        jmp     plane_pass
finish_planes:
        mov     si,offset previous
        call    program_video
        cmp     adapter,2
        jne     raster_done
        mov     dx,3C4h
        mov     al,seq_index
        out     dx,al
        mov     dx,3CEh
        mov     al,gc_index
        out     dx,al
        jmp     raster_done

save_video:
        cmp     adapter,0
        je      saved_video
        cmp     adapter,1
        je      read_shadow
        mov     dx,3CEh
        in      al,dx
        mov     gc_index,al
        mov     dx,3C4h
        in      al,dx
        mov     seq_index,al
        xor     si,si
read_register:
        mov     al,indices[si]
        out     dx,al
        inc     dx
        in      al,dx
        mov     previous[si],al
        mov     dx,3CEh
        inc     si
        cmp     si,REG_COUNT
        jb      read_register
saved_video:
        ret

; The RIL functions of EGA.SYS are memory reads. Chain directly to
; the installed handler, leaving its shadow untouched during drawing.
read_shadow:
        xor     si,si
        mov     dx,8
shadow_register:
        mov     bl,indices[si]
        mov     ah,0F0h
        pushf
        call    old10
        mov     previous[si],bl
        mov     dx,10h
        inc     si
        cmp     si,REG_COUNT
        jb      shadow_register
        ret

program_video:
        mov     dx,3C4h
        xor     bx,bx
write_register:
        mov     al,indices[bx]
        mov     ah,[si+bx]
        call    out_crtc
        mov     dx,3CEh
        inc     bx
        cmp     bx,REG_COUNT
        jb      write_register
        ret
