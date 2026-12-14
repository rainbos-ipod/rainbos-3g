/* The output's audio stages on 2.3 (ticket 0250), as the 4G core's audio.c (ticket 0107). The core holds the DSP
 * chain 0x11d238 at 0x11d278, right after Apple's EQ stage, where every MP3, AAC and WAV slot is final 16-bit
 * interleaved stereo at the output rate. On the 3G the chain runs on the COP, not the CPU, and the slots are in the
 * uncached window at 0x04000000 (E). After the site 2.3 only sums the slot's words (0x1201f4) and may fade it
 * (0x11a4dc, 0x11a2f8), so the stages run on what plays. Extensions add stages with add_audio; the core runs them
 * on each slot in the order of their numbers. A stage that returns nonzero ends the chain for that slot: each
 * stage after it is called with no frames instead. With no stage the slot passes as Apple left it.
 *
 * The CPU writes the table, from rainbos_init, and the COP reads it, so both go through the uncached window, and
 * each fills whole 16-byte cache lines, so that no cached write to a neighbour writes back an old copy. */

#include "rainbos.h"

typedef unsigned int u32;

#define MAX_STAGES 8
#define UNCACHED(p) ((__typeof__(p))((u32)(p) | 0x04000000u))

/* Initialised data is reloaded at every start, so the count is 0 until a stage is added, however early a slot
 * comes; .bss is zeroed only at the parse driver. Each stage is in place before the count that publishes it. */
__attribute__((section(".data"), aligned(16))) static volatile u32 n_stages[4] = {0};
static struct stage {
    unsigned order;
    rainbos_audio stage;
} stages[MAX_STAGES] __attribute__((aligned(16)));

/* The API's add_audio: from rainbos_init, before any music plays. Interrupts stay off while the table moves. */
int core_add_audio(unsigned order, rainbos_audio stage)
{
    u32 cpsr, off;
    volatile struct stage *table = UNCACHED(&stages[0]);
    if (!stage)
        return -1;
    __asm__ volatile("mrs %0, cpsr\n\torr %1, %0, #0xc0\n\tmsr cpsr_c, %1" : "=r"(cpsr), "=r"(off)::"memory");
    u32 n = *UNCACHED(&n_stages[0]);
    int ok = n < MAX_STAGES;
    if (ok) {
        u32 at = n;
        while (at > 0 && table[at - 1].order > order) {
            table[at].order = table[at - 1].order;
            table[at].stage = table[at - 1].stage;
            at--;
        }
        table[at].order = order;
        table[at].stage = stage;
        *UNCACHED(&n_stages[0]) = n + 1;
    }
    __asm__ volatile("msr cpsr_c, %0" ::"r"(cpsr) : "memory");
    return ok ? 0 : -1;
}

/* From hook_dsp_out, on the COP: the slot and its length in bytes. */
void core_audio(u32 *slot, u32 bytes)
{
    volatile struct stage *table = UNCACHED(&stages[0]);
    u32 frames = bytes / 4, n = *UNCACHED(&n_stages[0]);
    if (!frames)
        return;
    for (u32 i = 0; i < n; i++)
        if (table[i].stage(slot, frames))
            frames = 0;
}
