; Transient settings. 0FFh means leave the corresponding field alone.
requested       db 4 dup (0FFh)
scroll_request  db 0FFh
lines_request   db 0
change          db 0
quiet           db 0
operation       db 0
install_only    db 0
resident_seg    dw 0

; Parse decimal suffixes in the PSP, without wrapping at 256.
number_option:
        mov     dl,[di]
        xor     bx,bx
digit_loop:
        mov     al,[si]
        sub     al,'0'
        cmp     al,9
        ja      digits_done
        cmp     bx,10
        ja      bad_argument
        mov     ah,0
        shl     bx,1
        add     ax,bx
        shl     bx,1
        shl     bx,1
        add     bx,ax
        inc     si
        jmp     digit_loop
digits_done:
        cmp     byte ptr [si], ' '
        jbe     number_found
        cmp     byte ptr [si],'/'
        jne     bad_argument
number_found:
        pop     ax
        cmp     dl,'I'
        jne     check_lines
        cmp     bx,3
        jb      bad_argument
        cmp     bx,7
        ja      bad_argument
        mov     irq_request,bl
        jmp     only_install
check_lines:
        cmp     dl,'N'
        jne     check_profile
        cmp     bx,1
        jb      bad_argument
        cmp     bx,9
        ja      bad_argument
        mov     lines_request,bl
        jmp     changed_option
check_profile:
        cmp     dl,'P'
        jne     sensitivity_option
        cmp     bx,3
        ja      bad_argument
        mov     requested+2,bl
        jmp     changed_option
sensitivity_option:
        cmp     bx,5
        jb      bad_argument
        cmp     bx,100
        ja      bad_argument
        cmp     dl,'V'
        je      vertical_option
        mov     requested,bl
        cmp     dl,'H'
        je      changed_option
vertical_option:
        mov     requested+1,bl
changed_option:
        mov     change,1
        jmp     next_argument

; Apply only after all syntax and resident interface checks have passed.
; ES = target segment, either ourselves or an already installed copy.
apply_settings:
        cmp     es:wheel_wanted,0
        jne     valid_scroll
        cmp     scroll_request,0FFh
        jne     bad_argument
        cmp     lines_request,0
        jne     bad_argument
valid_scroll:
        pushf
        cli
        mov     al,scroll_request
        cmp     al,0FFh
        je      keep_scroll
        mov     es:scroll_mode,al
keep_scroll:
        mov     al,lines_request
        or      al,al
        jz      keep_lines
        mov     es:scroll_lines,al
keep_lines:
        xor     bx,bx
setting_loop:
        mov     al,requested[bx]
        cmp     al,0FFh
        je      setting_next
        xor     ah,ah
        mov     di,bx
        shl     di,1
        mov     es:defaults[di],ax
        mov     es:sensitivity[di],ax
setting_next:
        inc     bx
        cmp     bx,3
        jb      setting_loop
        mov     al,requested+3
        cmp     al,0FFh
        je      settings_done
        mov     es:left_hand,al
        mov     es:initial_hand,al
settings_done:
        push    ds
        push    es
        pop     ds
        call    remap_buttons
        call    clear_motion
        pop     ds
        popf
        ret

print_string:
        cmp     diag_video,0
        jne     diag_string
        mov     ah,9
        int     21h
        ret
decimal:
        xor     dx,dx
        mov     bx,10
        div     bx
        push    dx
        or      ax,ax
        jz      one_digit
        call    decimal
one_digit:
        pop     dx
        add     dl,'0'
print_char:
        cmp     diag_video,0
        jne     diag_char
        mov     ah,2
        int     21h
        ret
show_status:
        mov     dx,offset ps2_text
        cmp     es:serial_port,0
        je      status_interface
        mov     dx,offset serial_text
status_interface:
        call    print_string
        cmp     es:serial_port,0
        je      report_buttons
        mov     dx,offset port_text
        call    print_string
        mov     al,es:com_number
        xor     ah,ah
        call    decimal
        mov     dx,offset irq_text
        call    print_string
        mov     al,es:serial_irq
        xor     ah,ah
        call    decimal
        mov     dx,offset ms_text
        cmp     es:protocol,2
        jb      report_protocol
        mov     dx,offset systems_text
        je      report_protocol
        mov     dx,offset logi_text
report_protocol:
        call    print_string
report_buttons:
        mov     dx,offset buttons_text
        call    print_string
        mov     ax,es:button_count
        call    decimal
        mov     dx,offset range_text
        call    print_string
        mov     ax,es:screen_x
        inc     ax
        call    decimal
        mov     dl,'x'
        call    print_char
        mov     ax,es:screen_y
        inc     ax
        call    decimal
        mov     dx,offset newline
        call    print_string
        mov     dx,offset wheel_no
        cmp     es:wheel_active,0
        je      print_wheel
        mov     dx,offset wheel_yes
print_wheel:
        call    print_string
        cmp     es:wheel_active,0
        je      report_axes
        mov     dx,offset scroll_off
        cmp     es:scroll_mode,0
        je      report_scroll
        mov     dx,offset scroll_arrows
        cmp     es:scroll_mode,1
        je      report_scroll
        mov     dx,offset scroll_page
report_scroll:
        call    print_string
        xor     ah,ah
        mov     al,es:scroll_lines
        call    decimal
        mov     dx,offset newline
        call    print_string
report_axes:
        mov     dx,offset axes_text
        call    print_string
        mov     ax,es:sensitivity
        call    decimal
        mov     dl,'/'
        call    print_char
        mov     ax,es:sensitivity+2
        call    decimal
        mov     dx,offset profile_text
        call    print_string
        mov     ax,es:profile
        call    decimal
        mov     dx,offset normal_text
        cmp     es:left_hand,0
        je      report_hand
        mov     dx,offset left_text
report_hand:
        call    print_string
        mov     ax,es:paragraphs
        inc     ax                      ; MEM /C includes the MCB
        mov     cl,4
        shl     ax,cl
        call    decimal
        mov     dx,offset low_text
        mov     ax,es
        cmp     ax,0A000h
        jb      report_memory
        mov     dx,offset high_text
report_memory:
        call    print_string
        ret
axes_text       db 'Sensitivity: $'
profile_text    db '  Profile: $'
normal_text     db '  Right-handed',13,10,'Resident: $'
left_text       db '  Left-handed',13,10,'Resident: $'
low_text        db ' bytes conventional',13,10,'$'
high_text       db ' bytes upper',13,10,'$'
wheel_yes       db 'Wheel: enabled',13,10,'$'
wheel_no        db 'Wheel: off',13,10,'$'
port_text       db 'COM$'
irq_text        db ' IRQ$'
ms_text         db ' Microsoft',13,10,'$'
systems_text    db ' Mouse Systems',13,10,'$'
logi_text       db ' MouseMan',13,10,'$'
buttons_text    db 'Buttons: $'
range_text      db '  Coordinate space: $'
newline         db 13,10,'$'
scroll_off      db 'Scroll: off     Lines: $'
scroll_arrows   db 'Scroll: arrows  Lines: $'
scroll_page     db 'Scroll: page    Lines: $'
