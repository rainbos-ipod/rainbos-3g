@ The hook stubs, at RetailOS 2.3's sites (docs/research/3g-core-address-map.md). Each Apple site holds `bl <stub>`
@ in place of one instruction. A stub saves what C may change, calls the core, restores, runs the instruction the
@ bl replaced, and returns after the site. Each site is chosen so that lr is free there and the replaced
@ instruction does not depend on where it runs.
@
@ The words after each `_displaced` label must equal the stock instruction at the site; build.py checks them.

    .syntax unified
    .arm
    .section .text.hooks, "ax"

.macro HOOK name, func, displaced:vararg
    .global \name
\name:
    stmfd   sp!, {r0-r4, r12, lr}
    mrs     r4, cpsr
    stmfd   sp!, {r4}
    bl      \func
    ldmfd   sp!, {r4}
    msr     cpsr_f, r4
    ldmfd   sp!, {r0-r4, r12, lr}
    .global \name\()_displaced
\name\()_displaced:
    \displaced
    mov     pc, lr
.endm

@ The database parse driver 0xe4064, after its push: the data volume is mounted, and this task's stack is large.
HOOK hook_boot, core_boot, mov r4, r0

@ The importer's normal exit, after its last two calls, which spent lr.
HOOK hook_import, core_import, mov r0, r4

@ The interface task's event loop 0x88e60, after it receives an event and the call before spent lr: several times
@ a second, in the task that runs the parse driver and most of Apple's file access.
HOOK hook_event, core_event, ldr r4, [r5, #0x20]

@ Apple's Artists count 0xefdec (3.1.1's 0xe0498), after its push, as Artists opens: the extension list (list.c)
@ has gone (ticket 0261).
HOOK hook_artists_recount, core_artists_recount, mov r4, r0

@ Apple's hold-Select add to On-The-Go, 0xc0b30 (3.1.1's 0xb1cd4), at its first instruction, from every browse list
@ that holds Select through member 0xe9: r0 the manager, r1 the row, or -1 for the chosen album or artist (ticket
@ 0261, list.c). A `b` replaces the push, since lr still holds the caller's return there. core_hold(&r0) may open
@ Options and point r0 at a stand-in that makes the add return at once. Then this runs the push and goes on after it.
    .global hook_hold
hook_hold:
    stmfd   sp!, {r0-r4, r12, lr}
    mrs     r4, cpsr
    stmfd   sp!, {r4}
    add     r0, sp, #4
    bl      core_hold
    ldmfd   sp!, {r4}
    msr     cpsr_f, r4
    ldmfd   sp!, {r0-r4, r12, lr}
    .global hook_hold_displaced
hook_hold_displaced:
    push    {r4, r5, r6, r7, r8, r9, lr}
    ldr     pc, =0xc0b34
    .ltorg

@ The resource lookup 0x80890 at its exit, before it loads the result: r5 the type, r6 the ID, and the result at
@ sp + 0, 0 if nothing in the chain answered. core_resource(type, id, &result) may replace the result. The
@ function pushed lr on entry and pops pc, so lr is free here.
    .global hook_resource
hook_resource:
    stmfd   sp!, {r0-r4, r12, lr}
    mrs     r4, cpsr
    stmfd   sp!, {r4}
    mov     r0, r5
    mov     r1, r6
    add     r2, sp, #(8 * 4)
    bl      core_resource
    ldmfd   sp!, {r4}
    msr     cpsr_f, r4
    ldmfd   sp!, {r0-r4, r12, lr}
    .global hook_resource_displaced
hook_resource_displaced:
    ldr     r0, [sp]
    mov     pc, lr

@ The About screen's version, 0x81a58, after 0x125b08 has formatted Apple's version as a C string at sp + 4, in a
@ buffer of 100 bytes, and before 0x4e980 copies it to a counted string at sp + 0x68. core_about_version(text)
@ rewrites it. The call to 0x125b08 spent lr, so it is free here.
    .global hook_about_version
hook_about_version:
    stmfd   sp!, {r0-r4, r12, lr}
    mrs     r4, cpsr
    stmfd   sp!, {r4}
    add     r0, sp, #(8 * 4 + 4)
    bl      core_about_version
    ldmfd   sp!, {r4}
    msr     cpsr_f, r4
    ldmfd   sp!, {r0-r4, r12, lr}
    .global hook_about_version_displaced
hook_about_version_displaced:
    add     r5, sp, #0x68
    mov     pc, lr

@ The script engine's global lookup 0xa10ac, where its last search has missed: a `b` replaces `cmp r0, #6`, the
@ first instruction of the not-found exit, so this runs the whole exit. Registers as the lookup leaves them: r0 the
@ untagged ID, r4 the caller's slot, r5 the found flag, which the lookup has set to 1, and r6 0. ID 6 goes on to
@ stock's own exit for it; any other ID asks the core for a function object, and stores it in the slot with the
@ flag left at 1, or goes on to stock's nil exit, which clears the flag. lr was spent by the search's loop.
    .global hook_lookup
hook_lookup:
    cmp     r0, #6
    ldreq   pc, =0xa1290            @ stock's exit for ID 6
    bl      core_function_object
    movs    r1, r0
    ldreq   pc, =0xa12a4            @ stock's nil exit
    mov     r0, r4
    bl      apple_store_ref
    mov     r0, #1
    ldmfd   sp!, {r4-r8, pc}
    .ltorg

@ void core_sync_code(void)
@ Commits the PP5002's cache to memory and then discards it, so that the next fetch of code the core wrote through
@ the window at 0x04000000 reads what it wrote. A store to each line's word at 0xf000c000 commits it, and one at
@ 0xf0004000 discards it, 8 KiB of 16-byte lines (R, Rockbox's commit_discard_idcache for the PP5002). Nothing is
@ done while the cache is off, CACHE_CTL 0xcf004024 bit 0 clear. Interrupts stay off throughout, and nothing here
@ writes to memory, so no dirty line is lost.
    .global core_sync_code
core_sync_code:
    mrs     r12, cpsr
    orr     r3, r12, #0xc0
    msr     cpsr_c, r3
    ldr     r0, =0xcf004024
    ldr     r1, [r0]
    tst     r1, #1
    beq     2f
    ldr     r0, =0xf000c000
    ldr     r2, =0xf0004000
    add     r1, r0, #0x2000
    mov     r3, #0
1:  str     r3, [r0], #16
    str     r3, [r2], #16
    cmp     r0, r1
    bne     1b
2:  msr     cpsr_c, r12
    mov     pc, lr
    .ltorg

@ The trampoline the loader copies for each extension hook. The site holds `b` to the copy. It saves the
@ registers and the flags, calls the handler with a pointer to r0-r12 and lr, restores them, runs the
@ instruction the site held and returns after the site. The loader fills the three words marked.
    .section .rodata.trampoline, "a"
    .global ext_trampoline, ext_trampoline_end
    .global ext_trampoline_displaced, ext_trampoline_return, ext_trampoline_handler
ext_trampoline:
    stmfd   sp!, {r0-r12, lr}
    mrs     r4, cpsr
    stmfd   sp!, {r4}
    add     r0, sp, #4
    mov     lr, pc
    ldr     pc, ext_trampoline_handler
    ldmfd   sp!, {r4}
    msr     cpsr_f, r4
    ldmfd   sp!, {r0-r12, lr}
ext_trampoline_displaced:
    .word   0                       @ the site's instruction
    ldr     pc, ext_trampoline_return
ext_trampoline_return:
    .word   0                       @ the site's address plus 4
ext_trampoline_handler:
    .word   0                       @ the handler
ext_trampoline_end:

@ --- Shuffle fixes (ticket 0248) ---
@ 2.3 has no random index function: each of its four shuffles seeds a Park-Miller state once a boot from the seed
@ 0xa06cc, a read of the word at 0xcf005020, and calls the generator 0xc31b4 (docs/research/3g-core-address-map.md).
@ A seed of 0, 0x7fffffff or 0x80000001 stops the generator at 0x7fffffff, and every index is then n, one past the
@ end (Bug 2). build.py's SHUFFLE_FIXES point the four seeding calls here, which makes the seed 1 to 0x40000000.
@ Changes r0 only, as 0xa06cc does. 0xa06cc's other two callers keep the timer's value.
    .section .text.hooks, "ax"
    .global shuffle_seed
shuffle_seed:
    str     lr, [sp, #-4]!
    adr     lr, 1f
    ldr     pc, =0xa06cc            @ Apple's seed
1:  bic     r0, r0, #0xc0000000
    add     r0, r0, #1
    ldr     pc, [sp], #4
    .ltorg
@ --- end of shuffle fixes ---

@ --- Long audiobook fix (ticket 0248, the 4G's ticket 0071) ---
@ The routine build.py's AUDIOBOOK_FIXES branches to from Apple's code, as on the 4G mono, at 2.3's addresses. It
@ stays in .text.hooks, which the link keeps with hook_boot, because nothing in the link refers to it. It reaches
@ Apple's code through absolute addresses, which the core's link does not relocate. 2.3's MP4 parser is 3.1.1's
@ instruction for instruction, with other addresses.
    .section .text.hooks, "ax"

@ The MP4 parser's mdhd case, 0x12e5c0, has read the box's first 0x18 bytes into r5 and found a version other than
@ 0 in r0, which stock refuses. For version 1 this reads the last 12 bytes, stores the timescale, at r5 + 0x14 in
@ version 1, at track + 0x40 and the 64-bit duration, saturated to 32 bits, at track + 0x44, counts the box's 0x24
@ bytes in r9 and goes on where the version 0 path does. Registers as the parser holds them: r7 the track, r8 the
@ file and sp its frame, so the extra bytes go below sp.
    .global ab_mdhd_version
ab_mdhd_version:
    cmp     r0, #1
    ldrne   pc, =0x12e634           @ any other version: stock's refusal, -4
    sub     sp, sp, #12
    mov     r0, r8
    mov     r1, sp
    mov     r2, #12
    adr     lr, 1f
    ldr     pc, =0x1314f8           @ the parser's read: (file, buffer, bytes) -> bytes read
1:  cmp     r0, #12
    addne   sp, sp, #12
    mvnne   r0, #0
    ldrne   pc, =0x12e638           @ a short read fails the parse, as a short box header does
    add     r0, r5, #0x14
    bl      ab_be32
    str     r0, [r7, #0x40]
    mov     r0, sp
    bl      ab_be32
    mov     r3, r0                  @ the duration's high word
    add     r0, sp, #4
    bl      ab_be32
    cmp     r3, #0
    mvnne   r0, #0
    str     r0, [r7, #0x44]
    add     sp, sp, #12
    add     r9, r9, #0x24
    ldr     pc, =0x12e69c           @ the parser's loop, after the version 0 path
    .ltorg

@ r0 points at a big-endian word; returns it. Changes r1 and r2 only.
ab_be32:
    ldrb    r1, [r0]
    ldrb    r2, [r0, #1]
    orr     r1, r2, r1, lsl #8
    ldrb    r2, [r0, #2]
    orr     r1, r2, r1, lsl #8
    ldrb    r2, [r0, #3]
    orr     r0, r2, r1, lsl #8
    mov     pc, lr

@ --- end of long audiobook fix ---

@ The output's audio stages (ticket 0250, audio.c). The DSP chain 0x11d238, on the COP's output worker, has run the
@ EQ stage on the slot, or skipped it: r7 the slot, r6 its length in bytes. core_audio(slot, bytes) runs the stages
@ on it in place. The chain pushed lr on entry and pops pc, so lr is free here whether or not the EQ ran.
    .section .text.hooks, "ax"
    .global hook_dsp_out
hook_dsp_out:
    stmfd   sp!, {r0-r4, r12, lr}
    mrs     r4, cpsr
    stmfd   sp!, {r4}
    mov     r0, r7
    mov     r1, r6
    bl      core_audio
    ldmfd   sp!, {r4}
    msr     cpsr_f, r4
    ldmfd   sp!, {r0-r4, r12, lr}
    .global hook_dsp_out_displaced
hook_dsp_out_displaced:
    mov     r0, r6, asr #31
    mov     pc, lr
