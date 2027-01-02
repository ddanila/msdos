; Transient settings. 0FFh means leave the corresponding field alone.
requested       db 4 dup (0FFh)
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
        pushf
        cli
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
        call    clear_motion
        pop     ds
        popf
        ret

print_string:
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
        mov     dx,offset axes_text
        call    print_string
        mov     ax,es:sensitivity
        call    decimal
        mov     dl,'/'
        mov     ah,2
        int     21h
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
