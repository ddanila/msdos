; Mouse Systems: 10000LRM (active low, physical order left, middle,
; right), followed by two signed X/Y pairs. Payload bytes can look
; exactly like headers. Resynchronize only at idle gaps or UART errors.
systems_byte:
        mov     ax,40h
        mov     es,ax
        mov     cx,es:[6Ch]
        mov     dx,cx
        sub     dx,serial_tick
        mov     serial_tick,cx
        cmp     dx,2
        jb      systems_cont
        xor     bx,bx
systems_cont:
        mov     al,serial_data
        or      bx,bx
        jnz     systems_store
        mov     packet_length,0
        mov     ah,al
        and     ah,0F8h
        cmp     ah,80h
        jne     systems_done
systems_store:
        mov     packet[bx],al
        inc     bx
        mov     packet_length,bl
        cmp     bl,5
        jb      systems_done
        mov     packet_length,0
        mov     al,packet+1
        cbw
        mov     cx,ax
        mov     al,packet+3
        cbw
        add     cx,ax
        mov     al,packet+2
        cbw
        mov     dx,ax
        mov     al,packet+4
        cbw
        add     dx,ax
        neg     dx
        mov     al,packet
        not     al
        and     al,7
        mov     bl,al
        shl     al,1
        and     al,6
        shr     bl,1
        shr     bl,1
        or      al,bl
        call    event
systems_done:
        ret
