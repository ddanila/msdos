; MOUSE.COM: a resident driver for PS/2 and serial mice, with the INT 33h
; interface of the Microsoft Mouse driver. See README.md. It runs on an 8086.
;
; INT 33h runs with interrupts off from start to end, so the handlers of the
; hardware never see the data below half changed.

CODE SEGMENT PUBLIC
        ORG     100h
        ASSUME  CS:CODE,DS:CODE,ES:NOTHING,SS:CODE

VERSION         EQU 0700h               ; what function 24h answers
PRIVATE         EQU 4D4Fh               ; our own function: AX, and what it does
PRIVATE_FIND    EQU 5553h               ; in BX: answer with BX turned around
PRIVATE_STOP    EQU 5554h               ; the same, and let go of the mouse

start:  jmp     install

; ---------------------------------------------------------------------------
; Resident data

; Functions 16h and 17h save and restore this part.
state           label byte
pos_x           dw 0
pos_y           dw 0
min_x           dw 0
max_x           dw 0
min_y           dw 0
max_y           dw 0
rest_x          dw 0                    ; movement too small for a pixel
rest_y          dw 0
mickeys_x       dw 0
mickeys_y       dw 0
ratio_x         dw 8                    ; mickeys for 8 pixels
ratio_y         dw 16
visible         dw -1                   ; the cursor is shown at 0
cursor_kind     dw 0                    ; 0: changes the cell, 1: blinking
and_mask        dw 0FFFFh
xor_mask        dw 7700h
page_number     dw 0
handler_mask    dw 0
handler         dd 0
alternates      dw 9 dup (0)
left_hand       db 0
excluded        db 0                    ; hide the cursor in this rectangle
exclude_x1      dw 0
exclude_y1      dw 0
exclude_x2      dw 0
exclude_y2      dw 0
sensitivity     dw 50,50
profile         dw 0
fraction        dw 0,0
threshold       dw 64
presses         dw 9 dup (0)            ; count, x and y for each button
releases        dw 9 dup (0)
hot_x           dw 0
hot_y           dw 0
shape           dw 32 dup (0)
wheel_count     dw 0
wheel_x         dw 0
wheel_y         dw 0
wheel_cb        db 0
native_api      db 0
STATE_SIZE      EQU $-state

defaults        dw 50,50,0
initial_hand    db 0
scroll_mode     db 0
scroll_lines    db 1
startup         db 9 dup (0)
wheel_wanted    db 0
wheel_active    db 0
direct          db 0
prior74         dd 0
wheel_pending   db 0
physical        db 0
paragraphs      dw 0
buttons         db 0
button_count    dw 2
drawn           db 0                    ; the cursor is in the cell drawn_at
drawn_at        dd 0
drawn_cell      dw 0
saved_cell      dw 0
suspended       db 0                    ; the video mode is being changed
in_handler      db 0

hercules        db 0
use_vesa        db 0
vbe_mode        db 0                    ; 1 supported, 2 unknown layout
requested_mode  dw 0
bios_op         db 0
graphics        db 0                    ; set by geometry
columns         dw 80
cell_shift      db 3
round_x         dw 0
round_y         dw 0
screen_x        dw 639
screen_y        dw 199

serial_port     dw 0                    ; 0: PS/2
serial_irq      db 0
com_number      db 0
old_pic         db 0
protocol        db 0                    ; 1 MS, 2 Mouse Systems, 3 MouseMan
serial_tick     dw 0
serial_data     db 0
packet          db 5 dup (0)
packet_length   db 0

old33           dd 0
old10           dd 0
old19           dd 0
old_irq         dd 0

functions       dw reset, show, hide, status, set_position
                dw press_info, release_info, limit_x, limit_y, set_shape
                dw set_cursor, motion, set_handler, nothing, nothing
                dw set_ratio, exclude, wheel_api, nothing, set_threshold
                dw swap_handler, state_size_info, save_state, restore_state, alternate_set
                dw alternate_get, set_sensitivity, get_sensitivity, nothing, set_page
                dw get_page, disable, enable, reset, nothing
                dw get_language, get_version, nothing, get_maximum
LAST_FUNCTION   EQU ($-functions)/2-1

; The registers of the caller, from BP
_AX     EQU word ptr [bp]
_BX     EQU word ptr [bp+2]
_CX     EQU word ptr [bp+4]
_DX     EQU word ptr [bp+6]
_SI     EQU word ptr [bp+8]
_DI     EQU word ptr [bp+10]
_ES     EQU word ptr [bp+14]

; ---------------------------------------------------------------------------
int33   proc far
        push    ds
        push    es
        push    bp
        push    di
        push    si
        push    dx
        push    cx
        push    bx
        push    ax
        mov     bp,sp
        cld
        push    cs
        pop     ds
        cmp     ax,LAST_FUNCTION
        ja      other
        mov     di,ax
        shl     di,1
        call    functions[di]
        jmp     short leave33
other:  cmp     ax,PRIVATE
        jne     leave33
        cmp     bx,PRIVATE_FIND
        je      answer
        cmp     bx,PRIVATE_STOP
        jne     leave33
        cmp     dx,4D08h
        jne     leave33
        call    erase
        mov     visible,-1
        call    hardware_off
        cmp     serial_port,0
        je      answer
        call    restore_line
answer: mov     _DX,4D08h
        xchg    bl,bh
        mov     _BX,bx
        mov     _ES,cs
leave33:
        pop     ax
        pop     bx
        pop     cx
        pop     dx
        pop     si
        pop     di
        pop     bp
        pop     es
        pop     ds
        iret
int33   endp

; 00h and 21h
reset:  call    erase
        call    geometry
        push    cs
        pop     es
        xor     ax,ax
        mov     al,initial_hand
        mov     left_hand,al
        call    remap_buttons
        xor     ax,ax
        mov     wheel_count,ax
        mov     native_api,al
        mov     wheel_cb,al
        mov     wheel_pending,al
        mov     hot_x,ax
        mov     hot_y,ax
        mov     si,offset arrow
        mov     di,offset shape
        mov     cx,32
        rep     movsw
        mov     min_x,ax
        mov     min_y,ax
        mov     rest_x,ax
        mov     rest_y,ax
        mov     mickeys_x,ax
        mov     mickeys_y,ax
        mov     cursor_kind,ax
        mov     page_number,ax
        mov     handler_mask,ax
        mov     di,offset alternates
        mov     cx,9
        rep     stosw
        mov     excluded,al
        mov     in_handler,al           ; the last one may not have returned
        mov     di,offset presses
        mov     cx,18
        rep     stosw
        mov     visible,-1
        mov     and_mask,0FFFFh
        mov     xor_mask,7700h
        mov     ratio_x,8
        mov     ratio_y,16
        mov     si,offset defaults
        mov     di,offset sensitivity
        mov     cx,3
        rep     movsw
        call    clear_motion
        mov     threshold,64
        mov     ax,screen_x
        mov     max_x,ax
        inc     ax
        shr     ax,1
        mov     pos_x,ax
        mov     ax,screen_y
        mov     max_y,ax
        inc     ax
        shr     ax,1
        mov     pos_y,ax
        mov     _AX,0FFFFh
        mov     ax,button_count
        mov     _BX,ax
nothing:
        ret

; 01h
show:   mov     excluded,0
        cmp     visible,0
        je      shown
        inc     visible
shown:  jmp     redraw

; 02h
hide:   dec     visible
        jmp     erase

; CuteMouse wheel API. Polling and callback counters are independent.
wheel_api:
        mov     _AX,574Dh
        mov     _BX,0
        xor     ax,ax
        mov     al,wheel_active
        mov     _CX,ax
        mov     native_api,1
        ret

; 03h
status: mov     bl,buttons
        mov     bh,byte ptr wheel_count
        mov     wheel_count,0
        mov     _BX,bx
        call    rounded
        mov     _CX,cx
        mov     _DX,dx
        ret

; 04h
set_position:
        mov     pos_x,cx
        mov     pos_y,dx
        jmp     moved

; 05h and 06h
press_info:
        mov     si,offset presses
        jmp     short button_info
release_info:
        mov     si,offset releases
button_info:
        mov     al,buttons
        mov     ah,0
        mov     _AX,ax
        cmp     bx,0FFFFh
        jne     ordinary_button
        cmp     wheel_active,0
        je      ordinary_button
        xor     ax,ax
        xchg    ax,wheel_count
        mov     _BX,ax
        mov     ax,wheel_x
        mov     _CX,ax
        mov     ax,wheel_y
        mov     _DX,ax
        ret
ordinary_button:
        cmp     bx,2
        jbe     known_button
        xor     bx,bx
known_button:
        mov     ax,bx                   ; six bytes for each button
        shl     bx,1
        add     bx,ax
        shl     bx,1
        add     si,bx
        xor     ax,ax
        xchg    ax,[si]
        mov     _BX,ax
        mov     ax,[si+2]
        mov     _CX,ax
        mov     ax,[si+4]
        mov     _DX,ax
        ret

; 07h and 08h
limit_x:
        mov     si,offset min_x
        jmp     short set_limit
limit_y:
        mov     si,offset min_y
set_limit:
        cmp     cx,dx
        jle     limit_sorted
        xchg    cx,dx
limit_sorted:
        mov     [si],cx
        mov     [si+2],dx
        jmp     moved

; 0Ah
set_cursor:
        push    cx
        push    dx
        call    erase
        pop     dx
        pop     cx
        mov     cursor_kind,bx
        or      bx,bx
        jnz     blinking
        mov     and_mask,cx
        mov     xor_mask,dx
        jmp     draw
blinking:
        mov     ch,cl
        mov     cl,dl
        mov     and_mask,cx             ; requested CRTC shape
        jmp     draw

; 0Bh
motion: xor     ax,ax
        xchg    ax,mickeys_x
        mov     _CX,ax
        xor     ax,ax
        xchg    ax,mickeys_y
        mov     _DX,ax
        ret

; 0Ch
set_handler:
        mov     handler_mask,cx
        mov     word ptr handler,dx
        mov     word ptr handler+2,es
        ret

; 0Fh
set_ratio:
        or      cx,cx
        jle     ratio_x_kept
        mov     ratio_x,cx
ratio_x_kept:
        or      dx,dx
        jle     ratio_y_kept
        mov     ratio_y,dx
ratio_y_kept:
        jmp     clear_motion

; 10h
exclude:
        mov     exclude_x1,cx
        mov     exclude_y1,dx
        mov     exclude_x2,si
        mov     ax,_DI
        mov     exclude_y2,ax
        mov     excluded,1
        jmp     redraw

; 13h
set_threshold:
        or      dx,dx
        jnz     threshold_given
        mov     dx,64
threshold_given:
        mov     threshold,dx
        mov     profile,1
        jmp     clear_motion

; 14h
swap_handler:
        xchg    cx,handler_mask
        mov     _CX,cx
        xchg    dx,word ptr handler
        mov     _DX,dx
        mov     ax,es
        xchg    ax,word ptr handler+2
        mov     _ES,ax
        ret

; 15h
state_size_info:
        mov     _BX,STATE_SIZE
        ret

; 16h
save_state:
        mov     si,offset state
        mov     di,dx
        mov     cx,STATE_SIZE
        rep     movsb
        ret

; 17h
restore_state:
        push    es
        call    erase
        pop     ds
        push    cs
        pop     es
        mov     si,_DX
        mov     di,offset state
        mov     cx,STATE_SIZE
        rep     movsb
        push    cs
        pop     ds
        call    remap_buttons
        jmp     moved

        include ALTERNATE.INC

; 1Ah and 1Bh
set_sensitivity:
        dec     bx
        cmp     bx,99
        ja      keep_horizontal
        inc     bx
        mov     sensitivity,bx
keep_horizontal:
        dec     cx
        cmp     cx,99
        ja      keep_vertical
        inc     cx
        mov     sensitivity+2,cx
keep_vertical:
        jmp     set_threshold
get_sensitivity:
        mov     ax,sensitivity
        mov     _BX,ax
        mov     ax,sensitivity+2
        mov     _CX,ax
        mov     ax,threshold
        mov     _DX,ax
        ret

; 1Dh and 1Eh
set_page:
        push    bx
        call    erase
        pop     page_number
        jmp     draw
get_page:
        mov     ax,page_number
        mov     _BX,ax
        ret

; 1Fh and 20h
disable:
        call    erase
        mov     visible,-1
        call    hardware_off
        mov     ax,word ptr old33
        mov     _BX,ax
        mov     ax,word ptr old33+2
        mov     _ES,ax
        ret
enable: jmp     hardware_on

; 23h: English
get_language:
        mov     _BX,0
        ret

; 24h
get_version:
        mov     _BX,VERSION
        mov     ch,4                    ; PS/2
        mov     cl,0
        cmp     serial_port,0
        je      type_known
        mov     ch,2
        mov     cl,serial_irq
type_known:
        mov     _CX,cx
        ret

; 26h
get_maximum:
        call    geometry
        mov     _BX,0
        mov     ax,screen_x
        mov     _CX,ax
        mov     ax,screen_y
        mov     _DX,ax
        ret

; ---------------------------------------------------------------------------
        include GRAPHICS.INC

; The screen.

; Learn about the video mode. Limits that were those of the whole screen become
; those of the new one. Changes AX, BX, DX and ES.
geometry:
        push    screen_x
        push    screen_y
        call    measure
        pop     bx
        pop     dx
        cmp     min_x,0
        jne     own_limits
        cmp     min_y,0
        jne     own_limits
        cmp     dx,max_x
        jne     own_limits
        cmp     bx,max_y
        jne     own_limits
        mov     ax,screen_x
        mov     max_x,ax
        mov     ax,screen_y
        mov     max_y,ax
        call    clamp
own_limits:
        ret

measure:
        mov     ax,40h
        mov     es,ax
        cmp     vbe_mode,1
        je      vbe_measure
        mov     al,es:[49h]
        cmp     hercules,0
        je      standard_bios
        cmp     al,5
        je      mono_graphics
        cmp     al,6
        jne     standard_bios
mono_graphics:
        mov     graphics,1
        mov     round_x,0FFFFh
        mov     round_y,0FFFFh
        mov     screen_x,719
        mov     screen_y,347
        ret
standard_bios:
        cmp     al,7
        je      text_mode
        cmp     al,3
        jbe     text_mode
        cmp     al,13h
        jbe     graphics_mode
        mov     dx,3CEh                 ; a mode of the adapter: ask the VGA
        in      al,dx
        mov     ah,al
        mov     al,6
        out     dx,al
        inc     dx
        in      al,dx
        xchg    al,ah
        dec     dx
        out     dx,al
        mov     al,12h
        test    ah,1
        jz      text_mode
graphics_mode:
        mov     graphics,1
        mov     bx,0FFFFh               ; 320 pixels: only even positions
        cmp     al,0Dh
        je      wide_pixels
        cmp     al,13h
        je      wide_pixels
        cmp     al,5
        ja      pixels_known
wide_pixels:
        dec     bx
pixels_known:
        mov     round_x,bx
        mov     round_y,0FFFFh
        mov     screen_x,639
        mov     bx,479
        cmp     al,11h
        je      height_known
        cmp     al,12h
        je      height_known
        mov     bx,349
        cmp     al,0Fh
        je      height_known
        cmp     al,10h
        je      height_known
        mov     bx,199
height_known:
        mov     screen_y,bx
        ret
text_mode:
        mov     graphics,0
        mov     round_y,0FFF8h
        mov     al,es:[84h]             ; last row, 0 before the EGA
        mov     ah,0
        or      al,al
        jnz     rows_known
        mov     al,24
rows_known:
        inc     ax
        shl     ax,1
        shl     ax,1
        shl     ax,1
        dec     ax
        mov     screen_y,ax
        mov     ax,es:[4Ah]
        mov     columns,ax
        mov     cell_shift,3
        mov     round_x,0FFF8h
        cmp     ax,40
        ja      columns_known
        shl     ax,1
        mov     cell_shift,4
        mov     round_x,0FFF0h
columns_known:
        shl     ax,1
        shl     ax,1
        shl     ax,1
        dec     ax
        mov     screen_x,ax
        ret

; The position as programs see it: CX and DX
rounded:
        mov     cx,pos_x
        and     cx,round_x
        mov     dx,pos_y
        and     dx,round_y
        ret

moved:  call    clamp
        cmp     drawn,2
        jne     redraw
        call    rounded
        cmp     cx,last_x
        jne     redraw
        cmp     dx,last_y
        jne     redraw
        ret
redraw: call    erase

; Put the cursor on the screen. Changes AX, BX, CX, DX, DI and ES.
draw:   cmp     visible,0
        jne     draw_done
        cmp     suspended,0
        jne     draw_done
        cmp     vbe_mode,2
        je      draw_done
        call    geometry
        cmp     excluded,0
        je      not_excluded
        call    rounded
        cmp     cx,exclude_x1
        jl      not_excluded
        cmp     cx,exclude_x2
        jg      not_excluded
        cmp     dx,exclude_y1
        jl      not_excluded
        cmp     dx,exclude_y2
        jle     draw_done
not_excluded:
        cmp     graphics,0
        jne     draw_graphics
        mov     ax,pos_y
        mov     cl,3
        shr     ax,cl
        mul     columns
        mov     di,pos_x
        mov     cl,cell_shift
        shr     di,cl
        add     di,ax
        shl     di,1
        mov     ax,page_number
        mul     word ptr es:[4Ch]
        add     di,ax
        cmp     cursor_kind,0
        jne     draw_blinking
        mov     ax,0B800h
        cmp     byte ptr es:[49h],7
        jne     segment_known
        mov     ax,0B000h
segment_known:
        mov     es,ax
        mov     word ptr drawn_at,di
        mov     word ptr drawn_at+2,es
        mov     ax,es:[di]
        mov     saved_cell,ax
        and     ax,and_mask
        xor     ax,xor_mask
        mov     drawn_cell,ax
        mov     es:[di],ax
        mov     drawn,1
draw_done:
        ret
; Save the original cursor position and BIOS shape. Avoid changing
; the application's BIOS cursor data when displaying the mouse.
cursor_port     dw 0
cursor_shape    dw 0
cursor_pos      dw 0
draw_blinking:
        mov     dx,es:[63h]
        mov     cursor_port,dx
        mov     ax,es:[60h]
        mov     cursor_shape,ax
        cmp     adapter,2
        jne     read_position
        mov     al,0Ah
        call    read_crtc
        mov     byte ptr cursor_shape+1,al
        mov     al,0Bh
        call    read_crtc
        mov     byte ptr cursor_shape,al
read_position:
        mov     al,0Eh
        call    read_crtc
        mov     byte ptr cursor_pos+1,al
        mov     al,0Fh
        call    read_crtc
        mov     byte ptr cursor_pos,al
        mov     drawn,3
        mov     cx,and_mask
        shr     di,1
        mov     bx,di
        jmp     short write_cursor
read_crtc:
        out     dx,al
        inc     dx
        in      al,dx
        dec     dx
        ret
erase_blinking:
        mov     drawn,0
        push    bx
        push    cx
        push    dx
        mov     dx,cursor_port
        mov     cx,cursor_shape
        mov     bx,cursor_pos
        call    write_cursor
        pop     dx
        pop     cx
        pop     bx
        ret
write_cursor:
        mov     al,0Ah
        mov     ah,ch
        call    out_crtc
        mov     al,0Bh
        mov     ah,cl
        call    out_crtc
        mov     al,0Eh
        mov     ah,bh
        call    out_crtc
        mov     al,0Fh
        mov     ah,bl
out_crtc:
        out     dx,al
        inc     dx
        xchg    al,ah
        out     dx,al
        dec     dx
        ret

; Take the cursor away, unless a program has written over it. Changes AX, DI, ES.
erase:  cmp     drawn,0
        je      erase_done
        cmp     drawn,2
        je      erase_graphics
        cmp     drawn,3
        je      erase_blinking
        mov     drawn,0
        les     di,drawn_at
        mov     ax,drawn_cell
        cmp     es:[di],ax
        jne     erase_done
        mov     ax,saved_cell
        mov     es:[di],ax
erase_done:
        ret

; Keep the position in its limits. Changes AX.
clamp:  mov     ax,pos_x
        cmp     ax,max_x
        jle     right_ok
        mov     ax,max_x
        mov     rest_x,0
right_ok:
        cmp     ax,min_x
        jge     left_ok
        mov     ax,min_x
        mov     rest_x,0
left_ok:
        mov     pos_x,ax
        mov     ax,pos_y
        cmp     ax,max_y
        jle     bottom_ok
        mov     ax,max_y
        mov     rest_y,0
bottom_ok:
        cmp     ax,min_y
        jge     top_ok
        mov     ax,min_y
        mov     rest_y,0
top_ok: mov     pos_y,ax
        ret

; A new video mode clears the screen, and our cursor with it.
int10   proc far
        cmp     cs:suspended,0
        jne     pass_video
        cmp     ah,11h
        je      new_mode
        cmp     ah,5
        je      new_mode
        cmp     ax,4F06h
        jne     video_set
        cmp     cs:vbe_mode,0
        je      pass_video
        jmp     short new_mode
video_set:
        or      ah,ah
        jz      new_mode
        cmp     ax,4F02h
        je      new_mode
pass_video:
        jmp     cs:old10
new_mode:
        mov     cs:bios_op,ah
        cmp     ax,4F02h
        jne     save_video_args
        mov     cs:requested_mode,bx
save_video_args:
        push    ax
        push    di
        push    ds
        push    es
        push    cs
        pop     ds
        cld
        mov     suspended,1
        call    erase
        pop     es
        pop     ds
        pop     di
        pop     ax
        pushf
        call    cs:old10
        cli
        push    ax
        push    bx
        push    cx
        push    dx
        push    di
        push    ds
        push    es
        push    cs
        pop     ds
        cld
        cmp     bios_op,5
        je      mode_ready
        cmp     bios_op,11h
        je      mode_ready
        cmp     bios_op,0
        je      legacy_mode
        cmp     ax,004Fh
        jne     mode_ready
        mov     vbe_mode,2
        cmp     use_vesa,0
        je      mode_ready
        push    si
        push    bp
        call    vbe_probe
        pop     bp
        pop     si
        jmp     short mode_ready
legacy_mode:
        mov     vbe_mode,0
mode_ready:
        mov     suspended,0
        call    geometry                ; also while the cursor is hidden
        call    draw
        pop     es
        pop     ds
        pop     di
        pop     dx
        pop     cx
        pop     bx
        pop     ax
        iret
int10   endp

; The system is loaded again, without a reset of the hardware. Nothing may lead
; to this driver any more.
int19   proc far
        cli
        cld
        push    cs
        pop     ds
        call    erase
        call    hardware_off
        cmp     serial_port,0
        je      reboot_vectors
        call    restore_line
reboot_vectors:
        cli
        xor     ax,ax
        mov     es,ax
        mov     si,offset old10
        mov     di,10h*4
        movsw
        movsw
        mov     si,offset old19
        mov     di,19h*4
        movsw
        movsw
        mov     si,offset old33
        mov     di,33h*4
        movsw
        movsw
        cmp     serial_port,0
        je      boot
        mov     al,serial_irq
        add     al,8
        shl     ax,1
        shl     ax,1
        mov     di,ax
        mov     si,offset old_irq
        movsw
        movsw
boot:   jmp     old19
int19   endp

; ---------------------------------------------------------------------------
; News from the mouse: AL = buttons, CX and DX = mickeys to the right and down.
; DS is ours. Changes AX, BX, CX, DX, SI, DI and ES.
map_buttons:
        cmp     left_hand,0
        je      mapped
        mov     ah,al
        and     ah,3
        jz      mapped
        cmp     ah,3
        je      mapped
        xor     al,3
mapped: ret

remap_buttons:
        mov     al,physical
        call    map_buttons
        mov     buttons,al
        ret

event:  push    bp
        cld
        xor     bp,bp                   ; what happened, as for function 0Ch
        mov     physical,al
        call    map_buttons
        mov     ah,buttons
        mov     buttons,al
        push    ax
        mov     ax,cx
        or      ax,dx
        jz      no_motion
        inc     bp
        add     mickeys_x,cx
        add     mickeys_y,dx
        call    speed
        push    dx
        mov     ax,cx
        xor     si,si
        call    scale_axis
        pop     ax
        mov     si,2
        call    scale_axis
        call    moved
no_motion:
        call    rounded
        cmp     wheel_pending,0
        je      no_wheel
        mov     wheel_pending,0
        mov     wheel_x,cx
        mov     wheel_y,dx
        or      bp,80h
no_wheel:
        pop     ax
        xor     ah,al                   ; the buttons that changed
        mov     di,2                    ; the event bit of the button
        xor     bx,bx                   ; its counters
each_button:
        shr     ah,1
        jc      changed
        shr     al,1
        jmp     short next_button
changed:
        mov     si,offset presses
        push    di
        shr     al,1
        jc      pressed
        mov     si,offset releases
        shl     di,1
pressed:
        or      bp,di
        pop     di
        inc     word ptr [si+bx]
        mov     [si+bx+2],cx
        mov     [si+bx+4],dx
next_button:
        add     bx,6
        shl     di,1
        shl     di,1
        cmp     bx,18
        jb      each_button

        call    choose_handler
        test    ax,ds:[bp]
        jz      event_done
        cmp     in_handler,0
        jne     event_done
        mov     in_handler,1
        mov     bl,buttons
        xor     bh,bh
        xchg    bh,wheel_cb
        mov     si,mickeys_x
        mov     di,mickeys_y
        push    ds
        call    dword ptr ds:[bp+2]
        cli                             ; it may have allowed interrupts
        cld
        pop     ds
        mov     in_handler,0
event_done:
        pop     bp
        ret

; After an addition: the nearest number if the sum does not fit.
saturate:
        jno     sum_fits
        mov     ax,7FFFh
        js      sum_fits                ; too large looks negative
        inc     ax
sum_fits:
        ret

        include MOTION.INC


; The BIOS calls this with the status, X, Y and Z on the stack.
ps2     proc far
        push    bp
        mov     bp,sp
        pushf
        cli                             ; some BIOSes allow interrupts here
        push    ax
        push    bx
        push    cx
        push    dx
        push    si
        push    di
        push    ds
        push    es
        push    cs
        pop     ds
        mov     al,[bp+12]
        mov     cl,[bp+10]
        mov     dl,[bp+8]
        cmp     wheel_active,0
        je      ps2_three
        mov     al,[bp+6]
        call    scroll
        mov     al,[bp+12]
        mov     cl,[bp+10]
        mov     dl,[bp+8]
ps2_three:
        call    ps2_decode
        pop     es
        pop     ds
        pop     di
        pop     si
        pop     dx
        pop     cx
        pop     bx
        pop     ax
        popf
        pop     bp
        ret
ps2     endp

ps2_decode:
        mov     ch,0
        mov     dh,0
        test    al,10h
        jz      x_positive
        dec     ch
x_positive:
        test    al,20h
        jz      y_positive
        dec     dh
y_positive:
        neg     dx                      ; the mouse counts upwards
        test    al,0C0h
        jz      no_overflow
        xor     cx,cx
        xor     dx,dx
no_overflow:
        and     al,7
        call    event
        ret

; Three bytes of 7 bits, the first with bit 6 set. Mice with a third button add
; a fourth byte while it is down and once when it goes up.
serial  proc far
        push    ax
        push    bx
        push    cx
        push    dx
        push    si
        push    di
        push    ds
        push    es
        push    cs
        pop     ds
        mov     al,20h
        out     20h,al
next_byte:
        mov     dx,serial_port
        add     dx,5
        in      al,dx
        test    al,1
        jz      serial_done
        test    al,1Eh
        jz      byte_ok
        mov     packet_length,0
        sub     dx,5
        in      al,dx
        jmp     next_byte
byte_ok:
        sub     dx,5
        in      al,dx
        mov     bl,packet_length
        mov     bh,0
        cmp     protocol,2
        jne     microsoft_byte
        mov     serial_data,al
        call    systems_byte
        jmp     next_byte
microsoft_byte:
        test    al,40h
        jz      not_first
        xor     bx,bx
        jmp     short store
not_first:
        or      bl,bl
        jz      next_byte
        cmp     bl,3
        je      fourth
store:  mov     packet[bx],al
        inc     bx
        mov     packet_length,bl
        cmp     bl,3
        jne     next_byte
        mov     ah,packet
        mov     cl,ah                   ; bits 0 and 1 are the high bits of X
        ror     cl,1
        ror     cl,1
        and     cl,0C0h
        mov     al,packet+1
        and     al,3Fh
        or      al,cl
        cbw
        mov     cx,ax
        mov     ah,packet
        mov     dl,ah                   ; bits 2 and 3 those of Y
        shl     dl,1
        shl     dl,1
        shl     dl,1
        shl     dl,1
        and     dl,0C0h
        mov     al,packet+2
        and     al,3Fh
        or      al,dl
        cbw
        mov     dx,ax
        mov     al,physical
        and     al,4
        test    packet,20h
        jz      left_up
        or      al,1
left_up:
        test    packet,10h
        jz      right_up
        or      al,2
right_up:
        call    event
        jmp     next_byte
fourth: mov     packet_length,0
        mov     ah,physical
        and     ah,3
        test    al,20h
        mov     al,ah
        jz      middle_up
        or      al,4
middle_up:
        xor     cx,cx
        xor     dx,dx
        call    event
        jmp     next_byte
serial_done:
        pop     es
        pop     ds
        pop     di
        pop     si
        pop     dx
        pop     cx
        pop     bx
        pop     ax
        iret
serial  endp

; ---------------------------------------------------------------------------
; Start and stop the mouse. CF is set when a PS/2 mouse does not answer.
hardware_on:
        mov     buttons,0
        mov     physical,0
        cmp     serial_port,0
        jne     serial_on
        push    cs
        pop     es
        cmp     wheel_wanted,0
        je      plain_ps2
        call    wheel_start
        jnc     resolution
plain_ps2:
        mov     ax,0C205h               ; packets of three bytes
        mov     bh,3
        int     15h
        jc      hardware_done
resolution:
        mov     ax,0C203h               ; 8 counts for a millimetre; the speed
        mov     bh,3                    ; of a serial mouse
        int     15h
        mov     ax,0C207h
        push    cs
        pop     es
        mov     bx,offset ps2
        int     15h
        jc      hardware_done
        mov     ax,0C200h
        mov     bh,1
        int     15h
        jmp     short hardware_done
serial_on:
        mov     packet_length,0
        call    serial_line
        mov     dx,serial_port
        in      al,dx
        inc     dx
        mov     al,1                    ; interrupt for each byte
        out     dx,al
        add     dx,3
        mov     al,0Bh
        out     dx,al
        call    irq_bit
        in      al,21h
        mov     old_pic,al
        not     ah
        and     al,ah
        out     21h,al
        clc
hardware_done:
        push    cs
        pop     ds
        ret

hardware_off:
        cmp     serial_port,0
        jne     serial_off
        mov     ax,0C200h
        mov     bh,0
        int     15h
        xor     bx,bx
        mov     es,bx
        mov     ax,0C207h
        int     15h
        cmp     wheel_active,0
        je      hardware_done
        call    wheel_stop
        jmp     hardware_done
serial_off:
        mov     dx,serial_port
        inc     dx
        mov     al,0
        out     dx,al
        add     dx,3
        mov     al,3                    ; without power it would forget, and say
        out     dx,al                   ; again what it is
        call    irq_bit
        and     old_pic,ah
        in      al,21h
        or      al,old_pic
        out     21h,al
        ret

irq_bit:
        mov     cl,serial_irq
        mov     ah,1
        shl     ah,cl
        ret

; 1200 bit/s, 7 data bits, no parity, 1 stop bit. Changes AL and DX.
serial_line:
        mov     dx,serial_port
        add     dx,3
        mov     al,80h
        out     dx,al
        sub     dx,3
        mov     al,96
        out     dx,al
        inc     dx
        mov     al,0
        out     dx,al
        add     dx,2
        mov     al,2
        cmp     protocol,2
        jne     frame_ready
        mov     al,7                    ; Mouse Systems 1200 8N2
frame_ready:
        out     dx,al
        ret

old_speed       dw 0                    ; of a port without a mouse
old_line        db 0
old_control     db 0
old_enable      db 0

restore_line:
        mov     dx,serial_port
        add     dx,3
        mov     al,80h
        out     dx,al
        sub     dx,3
        mov     ax,old_speed
        out     dx,al
        inc     dx
        mov     al,ah
        out     dx,al
        add     dx,2
        mov     al,old_line
        out     dx,al
        inc     dx
        mov     al,old_control
        out     dx,al
        sub     dx,3
        mov     al,old_enable
        out     dx,al
        ret

        include SERIAL.INC
resident_end    label byte
        include WHEEL.INC
wheel_end       label byte
        include VESA.INC
extended_end    label byte

; ---------------------------------------------------------------------------
; Installation

use_port        db 0                    ; 1 and 2: COM1 and COM2, 5: PS/2
turn_off        db 0
irq_request     db 0
        include LOAD.INC
        include OPTIONS.INC
        include DIAG.INC

install:
        cld
        mov     si,81h
next_argument:
        lodsb
        cmp     al,13
        je      arguments_done
        cmp     al,' '
        je      next_argument
        cmp     al,9
        je      next_argument
        dec     si
        mov     di,offset words
try_word:
        cmp     byte ptr [di],0
        je      bad_argument
        push    si
compare_word:
        mov     ah,[di]
        inc     di
        or      ah,ah
        jz      word_matches
        lodsb
        call    upper
        cmp     al,ah
        je      compare_word
skip_word:
        cmp     byte ptr [di],0
        lea     di,[di+1]
        jne     skip_word
        jmp     short not_this_word
word_matches:
        cmp     byte ptr [di],'H'
        jb      match_end
        cmp     byte ptr [di],'V'
        ja      match_end
        cmp     byte ptr [si],'0'
        jb      match_end
        cmp     byte ptr [si],'9'
        jbe     number_option
match_end:
        mov     al,[si]
        cmp     al,' '
        jbe     word_found
        cmp     al,'/'
        je      word_found
not_this_word:
        inc     di                      ; its value
        pop     si
        jmp     try_word
word_found:
        pop     ax
        mov     al,[di]
        cmp     al,'?'
        je      help
        cmp     al,'q'
        jne     not_quiet
        mov     quiet,1
        jmp     next_argument
not_quiet:
        cmp     al,'l'
        je      hand_option
        cmp     al,'r'
        jne     not_hand
hand_option:
        and     al,1                    ; l and r are both even
        cmp     byte ptr [di],'l'
        jne     right_option
        inc     al
right_option:
        mov     requested+3,al
        jmp     changed_option
not_hand:
        cmp     al,'v'
        jne     try_herc
        mov     use_vesa,1
        jmp     only_install
try_herc:
        cmp     al,'h'
        jne     try_wheel
        mov     hercules,1
        jmp     only_install
try_wheel:
        cmp     al,'w'
        jne     scroll_option
        mov     wheel_wanted,1
        mov     install_only,1
        jmp     next_argument
scroll_option:
        cmp     al,10
        jb      not_scroll
        cmp     al,12
        ja      not_scroll
        sub     al,10
        mov     scroll_request,al
        jmp     changed_option
not_scroll:
        cmp     al,'e'
        jne     not_low
        mov     force_low,1
        mov     install_only,1
        jmp     next_argument
not_low:
        cmp     al,'t'
        je      command_option
        cmp     al,'-'
        je      command_option
        cmp     al,'s'
        je      command_option
        cmp     al,'d'
        je      command_option
        cmp     al,21
        jb      serial_choice
        cmp     al,23
        ja      bad_argument
        sub     al,20
        mov     protocol,al
        jmp     only_install
serial_choice:
        cmp     al,5
        ja      bad_argument
        mov     use_port,al
only_install:
        mov     install_only,1
        jmp     next_argument
command_option:
        cmp     operation,0
        jne     bad_argument
        mov     operation,al
        jmp     next_argument
bad_argument:
        mov     dx,offset bad_text
        jmp     fail
help:   mov     dx,offset help_text
        mov     ah,9
        int     21h
        mov     ax,4C00h
        int     21h

arguments_done:
        cmp     operation,0
        je      query_resident
        mov     al,install_only
        or      al,change
        jnz     bad_argument
query_resident:
        mov     bx,PRIVATE_FIND
        xor     dx,dx
        call    resident
        or      bx,bx
        jz      new_driver
        cmp     dx,4D08h
        jne     incompatible
        mov     resident_seg,es
        cmp     operation,'t'
        je      diagnostics
        cmp     operation,'-'
        je      remove
        cmp     operation,'s'
        jne     not_status
        call    show_status
        jmp     success
not_status:
        cmp     operation,'d'
        jne     live
        cli
        push    ds
        push    es
        pop     ds
        mov     si,offset startup
        mov     di,offset defaults
        mov     cx,9
        rep     movsb
        pop     ds
        xor     ax,ax
        int     33h
        sti
        jmp     success
live:
        mov     dx,offset already_text
        cmp     install_only,0
        jne     fail
        cmp     change,0
        je      fail
        call    apply_settings
success:
        mov     ax,4C00h
        int     21h
incompatible:
        mov     dx,offset other_text
        jmp     fail
new_driver:
        cmp     scroll_request,0FFh
        jne     need_wheel
        cmp     lines_request,0
        je      wheel_valid
need_wheel:
        cmp     wheel_wanted,0
        je      bad_argument
wheel_valid:
        cmp     wheel_wanted,0
        je      hardware_valid
        cmp     use_port,0
        je      hardware_valid
        cmp     use_port,5
        jne     bad_argument
hardware_valid:
        mov     al,protocol
        or      al,irq_request
        jz      serial_valid
        cmp     use_port,1
        jb      bad_argument
        cmp     use_port,4
        ja      bad_argument
serial_valid:
        mov     dx,offset absent_text
        cmp     operation,0
        jne     fail
        mov     sp,offset local_stack
        push    cs
        pop     es
        mov     bx,(offset local_stack-offset start+100h+15)/16
        mov     ah,4Ah
        int     21h
        call    place_driver
        push    cs
        pop     es
        call    apply_settings
        mov     si,offset defaults
        mov     di,offset startup
        mov     cx,9
        rep     movsb
        mov     paragraphs,(offset resident_end-offset start+100h+15)/16
        cmp     wheel_wanted,0
        je      size_ready
        mov     paragraphs,(offset wheel_end-offset start+100h+15)/16
size_ready:
        cmp     use_vesa,0
        je      selected_size
        mov     paragraphs,(offset extended_end-offset start+100h+15)/16
selected_size:
        mov     ax,3533h                ; function 00h of another driver
        int     21h
        mov     ax,es
        or      ax,bx
        jz      no_other
        xor     ax,ax
        int     33h
        push    cs
        pop     ds
        mov     dx,offset other_text
        inc     ax
        jz      fail
no_other:
        ; Detect readable VGA registers, EGA memory and the optional RIL
        ; before installing IRQ handlers. Never probe the BIOS from an IRQ.
        mov     ax,1A00h
        int     10h
        cmp     al,1Ah
        jne     try_ega
        mov     adapter,2
        jmp     short check_mouse
try_ega:
        mov     bx,0FF10h
        mov     ah,12h
        int     10h
        cmp     bl,3
        ja      check_mouse
        inc     bl
        mov     banks,bl
        mov     ax,0BC00h
        xor     bx,bx
        int     2Fh
        cmp     bx,5456h
        jne     check_mouse
        cmp     al,0FFh
        jne     check_mouse
        mov     adapter,1
check_mouse:
        cmp     use_port,5
        je      try_ps2
        cmp     use_port,0
        jne     try_serial
try_ps2:
        mov     ax,0C205h
        mov     bh,3
        stc
        int     15h
        push    cs
        pop     ds
        jc      no_ps2
        mov     ax,0C201h               ; does a mouse answer?
        stc
        int     15h
        push    cs
        pop     ds
        jc      no_ps2
        call    hardware_on
        jc      not_started
        mov     button_count,3
        mov     dx,offset ps2_text
        jmp     found
not_started:
        call    hardware_off            ; the BIOS may know our handler already
no_ps2: cmp     use_port,0
        jne     no_mouse
try_serial:
        mov     al,use_port
        xor     ah,ah
        or      al,al
        jz      port_index
        dec     ax
port_index:
        shl     ax,1
        mov     si,ax
        call    find_serial
        jc      serial_found
        cmp     use_port,0
        jne     no_mouse
second_port:
        mov     si,2
        call    find_serial
        jnc     no_mouse
serial_found:
        mov     al,serial_irq           ; IRQ 0 is INT 8
        add     al,8
        push    ax
        mov     ah,35h
        int     21h
        mov     word ptr old_irq,bx
        mov     word ptr old_irq+2,es
        pop     ax
        mov     ah,25h
        mov     dx,offset serial
        int     21h
        cli
        call    hardware_on
        sti
        mov     dx,offset serial_text
found:  push    dx
        mov     ax,3533h
        int     21h
        mov     word ptr old33,bx
        mov     word ptr old33+2,es
        mov     ax,3510h
        int     21h
        mov     word ptr old10,bx
        mov     word ptr old10+2,es
        mov     ax,3519h
        int     21h
        mov     word ptr old19,bx
        mov     word ptr old19+2,es
        mov     ax,2519h
        mov     dx,offset int19
        int     21h
        mov     ax,2533h
        mov     dx,offset int33
        int     21h
        mov     ax,2510h
        mov     dx,offset int10
        int     21h
        xor     ax,ax
        int     33h
        mov     es,ds:[2Ch]
        mov     ah,49h
        int     21h
        pop     dx
        cmp     quiet,0
        jne     stay
        call    print_string
stay:   mov     dx,paragraphs
        mov     ax,3100h
        int     21h

no_mouse:
        mov     dx,offset none_text
fail:   mov     ah,9
        int     21h
        mov     ax,4C01h
        int     21h

; MOUSE OFF
remove: mov     dx,offset absent_text
        or      bx,bx
        jz      fail
        mov     si,offset int33         ; still first in line?
        mov     al,33h
        call    is_ours
        jne     not_last
        mov     si,offset int10
        mov     al,10h
        call    is_ours
        jne     not_last
        mov     si,offset int19
        mov     al,19h
        call    is_ours
        jne     not_last
        cmp     es:direct,0
        je      check_port
        mov     si,offset wheel_irq
        mov     al,74h
        call    is_ours
        jne     not_last
check_port:
        mov     di,es:serial_port
        or      di,di
        jz      can_stop
        mov     si,offset serial
        mov     al,es:serial_irq
        add     al,8
        call    is_ours
        je      can_stop
not_last:
        mov     dx,offset not_last_text
        jmp     fail
can_stop:
        mov     dx,4D08h
        mov     bx,PRIVATE_STOP
        call    resident
        push    ds
        lds     dx,es:old33
        mov     ax,2533h
        int     21h
        lds     dx,es:old10
        mov     ax,2510h
        int     21h
        lds     dx,es:old19
        mov     ax,2519h
        int     21h
        or      di,di
        jz      vectors_back
        lds     dx,es:old_irq
        mov     al,es:serial_irq
        add     al,8
        mov     ah,25h
        int     21h
vectors_back:
        pop     ds
        call    free_driver
        cmp     quiet,0
        jne     success
        mov     dx,offset off_text
        mov     ah,9
        int     21h
        mov     ax,4C00h
        int     21h

; Call the resident driver with BX. Returns ES = its segment, or BX = 0.
resident:
        push    bx
        mov     ax,3533h
        int     21h
        mov     ax,es
        or      ax,bx
        pop     bx
        jz      no_resident
        push    bx
        mov     ax,PRIVATE
        int     33h
        pop     ax
        xchg    al,ah
        cmp     ax,bx
        je      resident_done
no_resident:
        xor     bx,bx
resident_done:
        ret

; Does the vector AL point to ES:SI? Keeps ES.
is_ours:
        push    es
        mov     cx,es
        mov     ah,35h
        int     21h
        mov     ax,es
        pop     es
        cmp     ax,cx
        jne     is_ours_done
        cmp     bx,si
is_ours_done:
        ret

; A serial mouse says "M" when it gets power. SI = 0 for COM1, 2 for COM2.
; CF is set when there is one.
find_serial:
        mov     ax,40h
        mov     es,ax
        mov     ax,si
        shr     ax,1
        inc     ax
        mov     com_number,al
        mov     dx,es:[si]
        or      dx,dx
        jz      no_serial
        mov     serial_port,dx
        mov     serial_irq,4
        test    dh,1                    ; 3F8h and 3E8h, or 2F8h and 2E8h
        jnz     irq_known
        mov     serial_irq,3
irq_known:
        mov     al,irq_request
        or      al,al
        jz      check_irq
        mov     serial_irq,al
check_irq:
        ; Do not steal an enabled IRQ. The previous vector might be in use.
        call    irq_bit
        in      al,21h
        test    al,ah
        jnz     irq_free
        mov     serial_port,0
        jmp     no_serial
irq_free:
        mov     dx,serial_port
        add     dx,3
        in      al,dx
        test    al,80h                  ; another user is setting the divisor
        jz      port_free
        mov     serial_port,0
        jmp     no_serial
port_free:
        call    save_line
        call    serial_line
        mov     dx,serial_port
        inc     dx
        mov     al,0
        out     dx,al
        add     dx,3
        out     dx,al                   ; power off
        mov     cx,4
        call    wait_ticks
        call    flush_serial
        mov     dx,serial_port
        add     dx,4
        mov     al,3                    ; power on
        out     dx,al
        cmp     protocol,2
        jne     identify_ms
        mov     button_count,3          ; /MSC explicitly selects a passive mouse
        stc
        ret
identify_ms:
        mov     di,16                   ; other bytes that may come before it
find_m: mov     cx,6
        call    wait_byte
        jnc     not_serial
        cmp     al,'M'
        je      is_mouse
        dec     di
        jnz     find_m
        jmp     not_serial
is_mouse:
        mov     cx,3
        call    wait_byte
        jnc     two_buttons
        cmp     al,'3'
        jne     two_buttons
        mov     button_count,3
two_buttons:
        cmp     protocol,3
        jne     serial_identified
        mov     button_count,3
serial_identified:
        mov     di,200                  ; some send more about themselves
skip_rest:
        mov     cx,2
        call    wait_byte
        jnc     silent
        dec     di
        jnz     skip_rest
silent: stc
        ret
not_serial:
        call    restore_line
        mov     serial_port,0
no_serial:
        clc
        ret

; Remember the speed and the settings of the port.
save_line:
        mov     dx,serial_port
        inc     dx
        in      al,dx
        mov     old_enable,al
        add     dx,2
        in      al,dx
        mov     old_line,al
        inc     dx
        in      al,dx
        mov     old_control,al
        dec     dx
        mov     al,80h
        out     dx,al
        sub     dx,2
        in      al,dx
        mov     ah,al
        dec     dx
        in      al,dx
        mov     old_speed,ax
        add     dx,3
        mov     al,old_line
        out     dx,al
        ret

flush_serial:
        mov     cx,32
flush_next:
        mov     dx,serial_port
        in      al,dx
        loop    flush_next
        ret

; Wait for CX ticks of the clock.
wait_ticks:
        push    es
        mov     ax,40h
        mov     es,ax
next_tick:
        mov     ax,es:[6Ch]
same_tick:
        cmp     ax,es:[6Ch]
        je      same_tick
        loop    next_tick
        pop     es
        ret

; Wait up to CX ticks for a byte. CF is set when AL has it.
wait_byte:
        push    es
        mov     ax,40h
        mov     es,ax
byte_tick:
        mov     bx,es:[6Ch]
byte_poll:
        mov     dx,serial_port
        add     dx,5
        in      al,dx
        test    al,1
        jnz     byte_there
        cmp     bx,es:[6Ch]
        je      byte_poll
        loop    byte_tick
        pop     es
        clc
        ret
byte_there:
        sub     dx,5
        in      al,dx
        pop     es
        and     al,7Fh
        stc
        ret

upper:  cmp     al,'a'
        jb      upper_done
        cmp     al,'z'
        ja      upper_done
        sub     al,20h
upper_done:
        ret

words           db '/?',0,'?'            ; each with its value
                db '/Z',0,5             ; the values of use_port
                db '/C1',0,1
                db '/C2',0,2,'/C3',0,3,'/C4',0,4
                db '/IRQ',0,'I','/MS',0,21,'/MSC',0,22,'/LOGI',0,23
                db '/S',0,'S','/H',0,'H','/V',0,'V','/P',0,'P'
                db '/HERC',0,'h','/VESA',0,'v'
                db '/WHEEL',0,'w','/LINES:',0,'N'
                db '/SCROLL:ARROWS',0,11,'/SCROLL:PAGE',0,12,'/SCROLL:OFF',0,10
                db '/E',0,'e'
                db '/L',0,'l','/RIGHT',0,'r','/Q',0,'q'
                db '/STATUS',0,'s','/RESET',0,'d','/TEST',0,'t'
                db 'OFF',0,'-'
                db 0
ps2_text        db 'Mouse driver installed for a PS/2 mouse',13,10,'$'
serial_text     db 'Mouse driver installed for a serial mouse',13,10,'$'
off_text        db 'Mouse driver removed',13,10,'$'
none_text       db 'No mouse found',13,10,'$'
already_text    db 'Mouse driver already installed',13,10,'$'
other_text      db 'Another mouse driver is already installed',13,10,'$'
absent_text     db 'Mouse driver not installed',13,10,'$'
not_last_text   db 'Another program uses the mouse driver; it stays installed',13,10,'$'
bad_text        db 'Invalid parameter. MOUSE /? shows the syntax.',13,10,'$'
help_text       db 'Installs the mouse driver.',13,10,13,10
                db 'MOUSE [/Z | /C1 to /C4]',13,10
                db '      [/S5-100 /H5-100 /V5-100 /P0-3 /L /RIGHT /Q]',13,10
                db 'MOUSE /STATUS | /TEST | /RESET | OFF',13,10
                db '  /S both axes, /H horizontal, /V vertical, /P acceleration',13,10
                db '  /HERC Hercules graphics, /VESA banked Bochs VBE',13,10
                db '  /WHEEL [/SCROLL:ARROWS|PAGE|OFF] [/LINES:1-9]',13,10
                db '  /E stay in conventional memory',13,10
                db '  /L left-handed, /RIGHT normal buttons, /Q quiet',13,10
                db '  /Z       Use only a PS/2 mouse.',13,10
                db '  /C1 to /C4  Serial port [/IRQ3-7] [/MS | /MSC | /LOGI]',13,10
                db '  OFF      Remove the driver from memory.',13,10,13,10
                db 'Without a switch, looks for a PS/2 mouse, then on COM1 and COM2.',13,10,'$'

        db      1024 dup (?)
local_stack label byte
; Only /TEST uses this workspace, before the installer's block shrink.
diag_state      equ local_stack
diag_cells      equ diag_state+STATE_SIZE
diag_end        equ diag_cells+8000
CODE ENDS
        END     start
