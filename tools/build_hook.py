"""Developer tool: assembles the .igift section code that instant_gifts.py embeds.
Needs keystone-engine and capstone. Run it and paste its output into instant_gifts.py.

Three entry points (exe RVAs are GT7 v1.71 under RyGT; eboot = exe - 0x10000). The code is the
same for v1.73: only the game addresses differ, and instant_gifts.py (GAMES) fills them in.

QUEUE: entry of the stage queue function 0x2189500, queue(rdi queue, esi opcode, rdx text,
  rcx callback, r8d id). Opcode 2 = command file path (SceneFace.loadCommandFile), opcode 0 =
  command text (SceneFace.execCommand, which RouletteEvent's stageSeek also uses per command).
  - opcode 2, path ends in /Roulette2/Roulette_itemN.txt (any case): queue it, then the commands
    at CMDS (resetSceneFrame past the end of the spin), and arm the black-screen flag.
  - opcode 0 "setScreenColorScaleTarget 1 0.5" while armed (the wheel's fade-in): dropped, so
    the wheel scene stays black behind the prize card. The same text is used by other screens,
    which is why it is only dropped right after a wheel file.
  - after a drop, the first of: opcode 0 "clearStage" (queued, then RESTORE), any other opcode 0
    "setScreenColorScaleTarget ..." (the game sets it itself), any other opcode 2 file (RESTORE
    first) ends the black screen.
  - everything else: the original function, untouched.
  A wheel file also sets IN_WHEEL; any other opcode 2 file or "clearStage" clears it.
SFX: replaces "call 0x281b730" at 0x21753b6 in the timeline's SFXP (sound effect) event, and
BGM: replaces "call 0x2817d30" at 0x21756e8 in the BGMP (music) event. While IN_WHEEL is set
  both skip to the event's handled exit 0x217551d, so the wheel timeline starts no sound. Cue
  names are aliases (the wheel's music cue is "roulette2"), so a flag is used, not names.
SNDE: replaces "cmp dl,1 / je 0x20e63e5" at 0x20e63bc in the generic entity event handler
  0x20e6360, where SNDE (entity sound) events are played; the wheel's effects (roulette2_blink,
  _stop, _rare_item, _star1-6) are SNDE events. While IN_WHEEL is set it goes to the handler's
  exit 0x20e63c1 (al is already 1, "handled"); otherwise it does what the original bytes did.
SNDE2: replaces "jmp 0x34f3720" at 0x34f2b58, the SNDE path of a second handler (vtable
  function 0x34f2150); while IN_WHEEL is set it returns instead (stack already restored there).
"""
from keystone import Ks, KS_ARCH_X86, KS_MODE_64
from capstone import Cs, CS_ARCH_X86, CS_MODE_64

RESUME, SFX_EXIT, SFX_FN, BGM_FN = 0x2189506, 0x217551D, 0x281B730, 0x2817D30
SNDE_EXIT, SNDE_PLAY, SNDE2_PLAY = 0x20E63C1, 0x20E63E5, 0x34F3720
EXTERNAL = {0x10000000: RESUME, 0x10000100: SFX_EXIT, 0x10000200: SFX_FN, 0x10000300: BGM_FN,
            0x10000400: SNDE_EXIT, 0x10000500: SNDE_PLAY, 0x10000600: SNDE2_PLAY}

DATA = {  # offset: bytes (strings are compared case-insensitively, stored OR 0x20)
    0x300: b"/Roulette2/Roulette_item?.txt",
    0x320: b"setScreenColorScaleTarget 1 0.5",
    0x340: b"setScreenColorScaleTarget ",
    0x360: b"clearStage",
}
RESTORE, CMDS, ARMED, DROPPED, INROUL, SIZE = 0x3A0, 0x3C0, 0x3F0, 0x3F1, 0x3F2, 0x400
TAIL = DATA[0x300]
DIGIT = TAIL.index(b"?")

ASM = f"""
queue:
    push rbp
    mov rbp, rsp
    push rbx
    push r12
    push r13
    push r14
    push r15
    sub rsp, 8
    mov rbx, rdi
    mov r12, rdx
    mov r13, rcx
    mov r14d, r8d
    mov r15d, esi
    test r12, r12
    jz pass
    cmp r15b, 2
    je op2
    test r15b, r15b
    jne pass
    mov rdi, r12
    lea rsi, [rip + D_CLEAR]
    call streq
    test eax, eax
    jz op0_fade
    mov byte ptr [rip + D_INROUL], 0
    cmp byte ptr [rip + D_DROPPED], 0
    je pass
    call orig_args
    call restore
    jmp done
op0_fade:
    cmp byte ptr [rip + D_ARMED], 0
    je op0_dropped
    mov rdi, r12
    lea rsi, [rip + D_FADE]
    call streq
    test eax, eax
    jz op0_dropped
    mov byte ptr [rip + D_ARMED], 0
    mov byte ptr [rip + D_DROPPED], 1
    jmp done
op0_dropped:
    cmp byte ptr [rip + D_DROPPED], 0
    je pass
op0_scale:
    mov rdi, r12
    lea rsi, [rip + D_SCALE]
    call prefix
    test eax, eax
    jz pass
    mov byte ptr [rip + D_DROPPED], 0
    jmp pass
op2:
    mov rdi, r12
    call is_wheel
    test eax, eax
    jnz wheel
    mov byte ptr [rip + D_ARMED], 0
    mov byte ptr [rip + D_INROUL], 0
    cmp byte ptr [rip + D_DROPPED], 0
    je pass
    call restore
    jmp pass
wheel:
    mov byte ptr [rip + D_INROUL], 1
    call orig_args
    lea r12, [rip + D_CMDS]
cmd_loop:
    cmp byte ptr [r12], 0
    je armed
    mov rdi, rbx
    xor esi, esi
    mov rdx, r12
    xor ecx, ecx
    mov r8d, 0xffffffff
    call orig
cmd_skip:
    inc r12
    cmp byte ptr [r12 - 1], 0
    jne cmd_skip
    jmp cmd_loop
armed:
    mov byte ptr [rip + D_ARMED], 1
    jmp done
pass:
    call orig_args
done:
    add rsp, 8
    pop r15
    pop r14
    pop r13
    pop r12
    pop rbx
    pop rbp
    ret

restore:
    mov byte ptr [rip + D_DROPPED], 0
    mov rdi, rbx
    xor esi, esi
    lea rdx, [rip + D_RESTORE]
    xor ecx, ecx
    mov r8d, 0xffffffff
    sub rsp, 8
    call orig
    add rsp, 8
    ret

orig_args:
    mov rdi, rbx
    mov esi, r15d
    mov rdx, r12
    mov rcx, r13
    mov r8d, r14d
    sub rsp, 8
    call orig
    add rsp, 8
    ret

orig:
    push rbp
    mov rbp, rsp
    push r15
    jmp 0x10000000

is_wheel:
    xor eax, eax
wl_len:
    cmp byte ptr [rdi + rax], 0
    je wl_got
    inc rax
    jmp wl_len
wl_got:
    cmp rax, {len(TAIL)}
    jb wl_no
    lea rdi, [rdi + rax - {len(TAIL)}]
    lea rsi, [rip + D_TAIL]
    xor eax, eax
wl_cmp:
    cmp eax, {len(TAIL)}
    je wl_digit
    cmp eax, {DIGIT}
    je wl_next
    mov cl, byte ptr [rdi + rax]
    or cl, 0x20
    cmp cl, byte ptr [rsi + rax]
    jne wl_no
wl_next:
    inc eax
    jmp wl_cmp
wl_digit:
    movzx eax, byte ptr [rdi + {DIGIT}]
    sub eax, 0x30
    cmp eax, 9
    ja wl_no
    mov eax, 1
    ret
wl_no:
    xor eax, eax
    ret

prefix:
    xor eax, eax
pf_loop:
    mov cl, byte ptr [rsi + rax]
    test cl, cl
    jz pf_yes
    mov ch, byte ptr [rdi + rax]
    or ch, 0x20
    cmp ch, cl
    jne pf_no
    inc rax
    jmp pf_loop
pf_yes:
    mov eax, 1
    ret
pf_no:
    xor eax, eax
    ret

streq:
    xor eax, eax
se_loop:
    mov cl, byte ptr [rsi + rax]
    mov ch, byte ptr [rdi + rax]
    test cl, cl
    jz se_end
    or ch, 0x20
    cmp ch, cl
    jne se_no
    inc rax
    jmp se_loop
se_end:
    test ch, ch
    jnz se_no
    mov eax, 1
    ret
se_no:
    xor eax, eax
    ret

sfx:
    cmp byte ptr [rip + D_INROUL], 0
    je sfx_go
    add rsp, 8
    jmp 0x10000100
sfx_go:
    jmp 0x10000200

bgm:
    cmp byte ptr [rip + D_INROUL], 0
    je bgm_go
    add rsp, 8
    jmp 0x10000100
bgm_go:
    jmp 0x10000300

snde:
    cmp dl, 1
    jne 0x10000400
    cmp byte ptr [rip + D_INROUL], 0
    jne 0x10000400
    jmp 0x10000500

snde2:
    cmp byte ptr [rip + D_INROUL], 0
    jne snde2_skip
    jmp 0x10000600
snde2_skip:
    ret
"""

NAMES = {"D_TAIL": 0x300, "D_FADE": 0x320, "D_SCALE": 0x340, "D_CLEAR": 0x360, "D_RESTORE": RESTORE, "D_CMDS": CMDS, "D_ARMED": ARMED, "D_DROPPED": DROPPED,
         "D_INROUL": INROUL}


def _labels(start):
    out, pos = "", start
    for name, off in sorted(NAMES.items(), key=lambda kv: kv[1]):
        out += "\n.byte 0" * (off - pos) + f"\n{name}:"
        pos = off
    return out + "\n.byte 0"


def build():
    """Returns (code, entry offsets, fixups); fixups are (offset of a rel32, target exe RVA)."""
    ks = Ks(KS_ARCH_X86, KS_MODE_64)
    first, _ = ks.asm(ASM + _labels(0x2000), 0)  # data far away: measures the code
    n = len(bytes(first))
    n -= 0x2000 * 0  # code length is everything before the padding
    code_len = len(bytes(ks.asm(ASM + "\nD_END:" + "".join(f"\n{k}:" for k in NAMES), 0)[0]))
    assert code_len <= 0x300, code_len
    enc, _ = ks.asm(ASM + "\n.byte 0" * (0x300 - code_len) + _labels(0x300), 0)
    code = bytes(enc)[:code_len]
    syms = {"queue": 0}
    for label in ("sfx", "bgm", "snde", "snde2"):
        syms[label] = len(bytes(ks.asm(ASM.split(f"\n{label}:")[0] + "\nD_END:" + "".join(f"\n{k}:" for k in NAMES), 0)[0]))
    fixups = []
    for i in Cs(CS_ARCH_X86, CS_MODE_64).disasm(code, 0):
        if i.mnemonic.startswith("j") and i.op_str.startswith("0x1000"):
            if i.mnemonic == "jmp":
                assert i.size == 5 and code[i.address] == 0xE9, i
            else:
                assert i.size == 6 and code[i.address] == 0x0F, i
            fixups.append((i.address + i.size - 4, EXTERNAL[int(i.op_str, 16)]))
    assert len(fixups) == 9, fixups
    return code, syms, fixups


if __name__ == "__main__":
    code, syms, fixups = build()
    print("len", len(code), syms)
    print("FIXUPS", [(hex(a), hex(b)) for a, b in fixups])
    print(code.hex())
