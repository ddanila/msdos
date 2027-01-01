; This file is included by command.asm and is used as the default command
; environment.

ENVARENA  SEGMENT PUBLIC PARA
	ORG 0
	DB  10h  DUP (?)		 ;Pad for memory allocation addr mark
ENVARENA   ENDS

FIRSTENV_INHERIT EQU 1024

ENVIRONMENT SEGMENT PUBLIC PARA        ; Default COMMAND environment

	PUBLIC	ECOMSPEC,ENVIREND,PATHSTRING
	PUBLIC	PROMPTSTRING,FIRSTENV

	ORG	0
PATHSTRING DB	"PATH="
USERPATH LABEL	BYTE

	DB	0		; Null path
	DB	"COMSPEC="
ECOMSPEC DB	"\COMMAND.COM"
	DB	134 DUP (0)

ENVIRONSIZ EQU	$-PATHSTRING
ENVIRONSIZ2 EQU $-ECOMSPEC

; The environment of a permanent shell is put together here, at a paragraph.
; FIRSTENV_INHERIT bytes are for the values that it inherits.
FIRSTENV DB	FIRSTENV_INHERIT + ENVIRONSIZ + 16 DUP (0)
PROMPTSTRING DB "PROMPT=$P$G",0

ENVIREND	LABEL	BYTE
ENVIRONMENT ENDS
