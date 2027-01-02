; Gain is in eighths. Estimate speed over two BIOS clock buckets, so
; splitting one movement into several reports doesn't lower its speed.
gain            dw 8
last_tick       dw 0
distance        dw 0
prior_distance  dw 0

clear_motion:
        xor     ax,ax
        mov     fraction,ax
        mov     fraction+2,ax
        mov     rest_x,ax
        mov     rest_y,ax
        mov     distance,ax
        mov     prior_distance,ax
        ret

speed:
        mov     gain,8
        cmp     profile,0
        je      speed_done
        mov     ax,40h
        mov     es,ax
        mov     ax,es:[6Ch]
        mov     bx,ax
        sub     ax,last_tick
        jz      speed_tick
        mov     last_tick,bx
        xor     bx,bx
        xchg    bx,distance
        dec     ax
        jz      adjacent
        xor     bx,bx
adjacent:
        mov     prior_distance,bx
speed_tick:
        mov     ax,cx
        or      ax,ax
        jns     abs_x
        neg     ax
abs_x:  mov     bx,dx
        or      bx,bx
        jns     abs_y
        neg     bx
abs_y:  add     ax,bx
        add     ax,distance
        jnc     distance_ok
        mov     ax,0FFFFh
distance_ok:
        mov     distance,ax
        add     ax,prior_distance
        jc      max_gain
        push    dx
        mov     bx,9
        mul     bx
        or      dx,dx
        pop     dx
        jnz     max_gain
        sub     ax,threshold
        jbe     speed_done
        cmp     profile,1
        je      doubled
        ; Rise linearly from 1x at the threshold to 2x or 3x at twice it.
        cmp     ax,threshold
        jae     max_gain
        push    dx
        mov     bx,8
        mul     bx
        div     threshold
        pop     dx
        jmp     short progressive
max_gain:
        mov     ax,8
progressive:
        cmp     profile,3
        jne     add_gain
        shl     ax,1
add_gain:
        add     gain,ax
speed_done:
        ret
doubled:
        mov     gain,16
        ret

; AX = signed physical delta, SI = axis offset. Carry the remainder
; through both divisions; motion counters always keep unscaled deltas.
scale_axis:
        mov     bx,ax
        mov     ax,sensitivity[si]
        mul     gain
        imul    bx
        add     ax,fraction[si]
        adc     dx,0
        cmp     fraction[si],0
        jge     fraction_added
        dec     dx
fraction_added:
        mov     bx,50
        idiv    bx
        mov     fraction[si],dx
        cwd
        add     ax,rest_x[si]
        adc     dx,0
        cmp     rest_x[si],0
        jge     remainder_added
        dec     dx
remainder_added:
        idiv    ratio_x[si]
        mov     rest_x[si],dx
        add     ax,pos_x[si]
        call    saturate
        mov     pos_x[si],ax
        ret
