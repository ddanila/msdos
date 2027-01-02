; Optional wheel transport. Ask the BIOS for four-byte reports first.
; Some BIOSes (including SeaBIOS) only accept size 3. In that case the
; BIOS still manages the device but we collect the bytes on IRQ12.
wheel_start:
        cmp     wheel_active,0
        jne     wheel_return
        mov     direct,0
        mov     ax,0C205h
        mov     bh,4
        int     15h
        jnc     rates
        inc     direct
        mov     ax,0C205h
        mov     bh,3
        int     15h
        jc      wheel_failed
rates:
        mov     bh,6                    ; 200, 100, 80 samples/s
        call    sample
        jc      wheel_failed
        mov     bh,5
        call    sample
        jc      wheel_failed
        mov     bh,4
        call    sample
        jc      wheel_failed
        mov     ax,0C204h
        int     15h
        jc      wheel_failed
        cmp     bh,3
        jne     wheel_failed
        mov     wheel_active,1
        mov     packet_length,0
        cmp     direct,0
        je      wheel_return
        pushf
        cli
        xor     ax,ax
        mov     es,ax
        mov     ax,offset wheel_irq
        xchg    es:[74h*4],ax
        mov     word ptr prior74,ax
        mov     ax,cs
        xchg    es:[74h*4+2],ax
        mov     word ptr prior74+2,ax
        popf
wheel_return:
        clc
        ret
sample: mov     ax,0C202h
        int     15h
        ret
wheel_failed:
        mov     direct,0
        mov     ax,0C201h               ; restore standard protocol
        int     15h
        stc
        ret

wheel_stop:
        mov     wheel_active,0
        cmp     direct,0
        je      wheel_reset
        xor     ax,ax
        mov     es,ax
        mov     ax,word ptr prior74
        mov     es:[74h*4],ax
        mov     ax,word ptr prior74+2
        mov     es:[74h*4+2],ax
        mov     direct,0
wheel_reset:
        mov     ax,0C201h
        int     15h
        ret

wheel_irq proc far
        push    ax
        in      al,64h
        and     al,21h
        cmp     al,21h
        je      got_aux
        pop     ax
        jmp     cs:prior74
got_aux:
        push    bx
        push    cx
        push    dx
        push    si
        push    di
        push    ds
        push    es
        push    cs
        pop     ds
        in      al,60h
        mov     bl,packet_length
        xor     bh,bh
        or      bl,bl
        jnz     wheel_byte
        test    al,8
        jz      wheel_ack
wheel_byte:
        mov     packet[bx],al
        inc     packet_length
wheel_ack:
        mov     al,20h
        out     0A0h,al
        out     20h,al
        cmp     packet_length,4
        jb      wheel_iret
        mov     packet_length,0
        mov     al,packet+3
        call    scroll
        mov     al,packet
        mov     cl,packet+1
        mov     dl,packet+2
        call    ps2_decode
wheel_iret:
        pop     es
        pop     ds
        pop     di
        pop     si
        pop     dx
        pop     cx
        pop     bx
        pop     ax
        iret
wheel_irq endp

; Signed displacement. Keyboard emulation is exclusive with the native
; API. Use the standard BIOS ring only, never overwrite a queued key.
scroll: or      al,al
        jz      scroll_done
        cmp     native_api,0
        jne     native_scroll
        cmp     scroll_mode,0
        je      native_scroll
        mov     dh,48h
        or      al,al
        js      scroll_up
        mov     dh,50h
        neg     al
scroll_up:
        neg     al
        cmp     scroll_mode,1
        je      arrows
        cmp     dh,48h
        jne     page_down
        mov     dh,49h
        jmp     short arrows
page_down:
        mov     dh,51h
arrows:
        mul     scroll_lines
        mov     cx,ax
        xor     dl,dl
        mov     ax,40h
        mov     es,ax
queue_key:
        mov     bx,es:[1Ch]
        cmp     bx,1Eh
        jb      scroll_done
        cmp     bx,3Ch
        ja      scroll_done
        test    bl,1
        jnz     scroll_done
        lea     ax,[bx+2]
        cmp     ax,3Eh
        jb      key_tail
        mov     ax,1Eh
key_tail:
        cmp     ax,es:[1Ah]
        je      scroll_done
        mov     es:[bx],dx
        mov     es:[1Ch],ax
        loop    queue_key
scroll_done:
        ret
native_scroll:
        cbw
        add     wheel_count,ax
        add     wheel_cb,al
        mov     wheel_pending,80h
        ret
