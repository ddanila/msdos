; Transient /TEST. Use the visible text page even with redirected stdout.
diag_video      dw 0
diag_base       dw 0
diag_row        dw 0
diag_words      dw 0
diag_page       dw 0
diag_help       db 0
diag_error      db 'TEST needs 80-column text mode and free memory.',13,10,'$'
diag_title      db 'MOUSE diagnostics',13,10,13,10,'$'
diag_keys       db 'F1 Help      F2 Reset counters      Esc Return to DOS$'
diag_hint       db 'Move the pointer and click. Held bits: left 1, right 2, middle 4.$'
diag_empty      db '                                                                  $'
diag_x          db 'X: $'
diag_y          db '   Y: $'
diag_held       db '   Held: $'
diag_wheel      db '   Wheel: $'
diag_press      db 'Presses   L / R / M    $'
diag_release    db 'Releases  L / R / M    $'
diag_raw        db 'Raw movement X / Y     $'
diag_gap        db '    $'

diag_string:
        push    si
        mov     si,dx
diag_next:
        lodsb
        cmp     al,'$'
        je      diag_done
        cmp     al,13
        je      diag_next
        cmp     al,10
        jne     diag_put
        add     diag_row,160
        mov     di,diag_row
        jmp     diag_next
diag_put:
        mov     dl,al
        call    diag_char
        jmp     diag_next
diag_done:
        pop     si
        ret
diag_char:
        push    es
        mov     es,diag_video
        mov     al,dl
        mov     ah,1Fh
        stosw
        pop     es
        ret

diag_signed:
        or      ax,ax
        jns     decimal
        neg     ax
        push    ax
        mov     dl,'-'
        call    diag_char
        pop     ax
        jmp     decimal

; Read each count without consuming it. Redraw only while the cursor is hidden.
diag_counts:
        call    print_string
        mov     cx,3
diag_count:
        mov     ax,es:[si]
        call    decimal
        mov     dx,offset diag_gap
        call    print_string
        add     si,6
        loop    diag_count
        ret

diagnostics:
        cld
        cmp     sp,offset diag_end+512
        jb      diag_fail
        mov     ax,40h
        mov     es,ax
        cmp     word ptr es:[4Ah],80
        jne     diag_fail
        mov     al,es:[49h]
        mov     dx,0B000h
        cmp     al,7
        je      diag_mode
        mov     dx,0B800h
        and     al,0FEh
        cmp     al,2
        jne     diag_fail
diag_mode:
        mov     al,es:[84h]
        or      al,al
        jnz     diag_rows
        mov     al,24
diag_rows:
        cmp     al,24
        jb      diag_fail
        cmp     al,49
        jbe     diag_save
diag_fail:
        mov     dx,offset diag_error
        jmp     fail
diag_save:
        inc     al
        mov     ah,80
        mul     ah
        mov     diag_words,ax
        mov     ax,es:[4Eh]
        mov     diag_base,ax
        mov     al,es:[62h]
        mov     byte ptr diag_page,al
        mov     diag_video,dx
        push    cs
        pop     es
        mov     dx,offset diag_state
        mov     ax,16h
        int     33h
        mov     ax,2
        int     33h
        mov     si,diag_base
        mov     di,offset diag_cells
        mov     cx,diag_words
        push    ds
        mov     ds,diag_video
        rep     movsw
        pop     ds
diag_reset:
        xor     ax,ax
        int     33h
        mov     ax,11h                  ; native wheel, no translated keystrokes
        int     33h
        mov     bx,diag_page
        mov     ax,1Dh
        int     33h
        mov     es,diag_video
        mov     di,diag_base
        mov     cx,diag_words
        mov     ax,1F20h
        rep     stosw
        mov     es,resident_seg
        mov     di,diag_base
        add     di,164
        mov     diag_row,di
        mov     dx,offset diag_title
        call    print_string
        call    show_status
        mov     di,diag_base
        add     di,160*22+4
        mov     dx,offset diag_keys
        call    print_string
diag_refresh:
        mov     es,diag_video
        mov     di,diag_base
        add     di,160*11
        mov     cx,80*5
        mov     ax,1F20h
        rep     stosw
        mov     es,resident_seg
        mov     di,diag_base
        add     di,160*11+4
        mov     dx,offset diag_x
        call    print_string
        mov     ax,es:pos_x
        call    decimal
        mov     dx,offset diag_y
        call    print_string
        mov     ax,es:pos_y
        call    decimal
        mov     dx,offset diag_held
        call    print_string
        mov     al,es:buttons
        xor     ah,ah
        call    decimal
        mov     dx,offset diag_wheel
        call    print_string
        mov     ax,es:wheel_count
        call    diag_signed
        mov     di,diag_base
        add     di,160*12+4
        mov     dx,offset diag_press
        mov     si,offset presses
        call    diag_counts
        mov     di,diag_base
        add     di,160*13+4
        mov     dx,offset diag_release
        mov     si,offset releases
        call    diag_counts
        mov     di,diag_base
        add     di,160*14+4
        mov     dx,offset diag_raw
        call    print_string
        mov     ax,es:mickeys_x
        call    diag_signed
        mov     dx,offset diag_gap
        call    print_string
        mov     ax,es:mickeys_y
        call    diag_signed
        mov     di,diag_base
        add     di,160*20+4
        mov     dx,offset diag_empty
        cmp     diag_help,0
        je      diag_footer
        mov     dx,offset diag_hint
diag_footer:
        call    print_string
        mov     ax,1
        int     33h
        sti
        hlt
        mov     ax,2
        int     33h
        mov     ah,1
        int     16h
        jz      diag_refresh
        xor     ah,ah
        int     16h
        cmp     ah,3Ch
        je      diag_reset
        cmp     ah,3Bh
        jne     diag_escape
        xor     diag_help,1
        jmp     diag_refresh
diag_escape:
        cmp     al,27
        jne     diag_refresh
        mov     di,diag_base
        mov     es,diag_video
        mov     si,offset diag_cells
        mov     cx,diag_words
        rep     movsw
        push    cs
        pop     es
        mov     dx,offset diag_state
        mov     ax,17h
        int     33h
        jmp     success
