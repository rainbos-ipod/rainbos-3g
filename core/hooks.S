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
