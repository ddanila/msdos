; Optional Bochs DISPI banked VBE backend. Probe only in the foreground
; after a successful 4F02h, while the cursor is suspended. The 256-byte
; saved background is unused here and can hold a VBE ModeInfoBlock.
vbe_pitch       dw 0
vbe_width       dw 0
vbe_height      dw 0
saved_index     dw 0
saved_bank      dw 0
active_bank     dw 0
row_offset      dd 0

vbe_probe:
        mov     cx,requested_mode
        and     cx,7FFFh
        cmp     cx,101h
        je      supported_vbe
        cmp     cx,103h
        je      supported_vbe
        cmp     cx,105h
        jne     vbe_done
supported_vbe:
        push    cs
        pop     es
        mov     di,offset background
        mov     ax,4F01h
        pushf
        call    old10
        cli
        cld
        cmp     ax,004Fh
        jne     vbe_done
        mov     al,background
        and     al,59h                  ; supported, graphics, banked
        cmp     al,19h
        jne     vbe_done
        mov     al,background+2
        and     al,7
        cmp     al,7                    ; window A readable and writable
        jne     vbe_done
        cmp     word ptr background+4,64
        jne     vbe_done
        cmp     word ptr background+6,64
        jne     vbe_done
        cmp     word ptr background+8,0A000h
        jne     vbe_done
        cmp     byte ptr background+25,8
        jne     vbe_done
        cmp     byte ptr background+27,4
        jne     vbe_done
        mov     ax,word ptr background+18
        mov     vbe_width,ax
        cmp     ax,word ptr background+16
        ja      vbe_done
        mov     ax,word ptr background+16
        mov     vbe_pitch,ax
        mov     ax,word ptr background+20
        mov     vbe_height,ax
        mov     dx,1CEh
        in      ax,dx
        push    ax
        xor     ax,ax
        out     dx,ax
        inc     dx
        in      ax,dx
        sub     ax,0B0C0h
        cmp     ax,5
        ja      probe_end
        ; Verify current resolution, bpp and pitch against the hardware.
        mov     ax,1
        call    dispi_read
        cmp     ax,vbe_width
        jne     probe_end
        mov     ax,2
        call    dispi_read
        cmp     ax,vbe_height
        jne     probe_end
        mov     ax,3
        call    dispi_read
        cmp     ax,8
        jne     probe_end
        mov     ax,6
        call    dispi_read
        cmp     ax,vbe_pitch
        jne     probe_end
        mov     vbe_mode,1
probe_end:
        mov     dx,1CEh
        pop     ax
        out     dx,ax
vbe_done:
        ret

dispi_read:
        mov     dx,1CEh
        out     dx,ax
        inc     dx
        in      ax,dx
        ret

vbe_measure:
        mov     ax,vbe_width
        dec     ax
        mov     screen_x,ax
        mov     ax,vbe_height
        dec     ax
        mov     screen_y,ax
        mov     round_x,0FFFFh
        mov     round_y,0FFFFh
        mov     graphics,1
        ret

; Preserve both the index and bank. Select a bank once per crossing,
; even if a single scanline spans two windows.
vbe_raster:
        mov     dx,1CEh
        in      ax,dx
        mov     saved_index,ax
        mov     ax,5
        call    dispi_read
        mov     saved_bank,ax
        mov     active_bank,ax
        mov     ax,0A000h
        mov     es,ax
        mov     ax,vbe_pitch
        mul     top_edge
        add     ax,left_edge
        adc     dx,0
        mov     word ptr row_offset,ax
        mov     word ptr row_offset+2,dx
        xor     bx,bx
        mov     si,first_mask
        mov     bp,lines
vbe_row:
        mov     di,word ptr row_offset
        mov     ax,word ptr row_offset+2
        call    switch_bank
        jc      bank_error
        mov     ax,shape[si]
        mov     dx,shape[si+32]
        mov     cl,skip_bits
        shl     ax,cl
        shl     dx,cl
        mov     cx,span
vbe_pixel:
        call    colour_pixel
        dec     cx
        jz      vbe_next
        or      di,di
        jnz     vbe_pixel
        push    ax
        mov     ax,active_bank
        inc     ax
        call    switch_bank
        pop     ax
        jnc     vbe_pixel
bank_error:
        mov     drawn,0
        mov     vbe_mode,2
        jmp     short bank_restore
vbe_next:
        add     si,2
        mov     ax,vbe_pitch
        add     word ptr row_offset,ax
        adc     word ptr row_offset+2,0
        dec     bp
        jnz     vbe_row
bank_restore:
        mov     dx,1CFh
        mov     ax,saved_bank
        out     dx,ax
        dec     dx
        mov     ax,saved_index
        out     dx,ax
        jmp     raster_done
switch_bank:
        cmp     ax,active_bank
        je      bank_ok
        push    dx
        mov     dx,1CFh
        out     dx,ax
        mov     active_bank,ax
        in      ax,dx
        pop     dx
        cmp     ax,active_bank
        je      bank_ok
        stc
        ret
bank_ok:
        clc
        ret
