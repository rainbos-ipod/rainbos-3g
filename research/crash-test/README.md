# Crash test

An extension that crashes the player on purpose, for the core's [crash screen](../../core/README.md) on the 3G. It
is the 4G's `research/0098-crash-test` with 2.3's addresses. It is not part of a release; `core/test_crash.py`
loads it. `RainbOS\crash-test.txt` says how it crashes, in its first word:

| Word | What it does |
|---|---|
| `undef` | an undefined instruction in the extension, on the CPU, at the first event 12 s after reset |
| `data` | a data abort there, the same way. rainbow-emu has no aborts, so the extension enters the vector at `0x10` as the ARM7TDMI does: abort mode, IRQ and FIQ off, `spsr` the faulting `cpsr`, `lr` the faulting instruction + 8 |
| `init` | an undefined instruction in `rainbos_init`, as the extension loads |
| `core` | an undefined instruction in Apple's code: as it loads it rewrites Apple's event loop at `0x88eac` through `patch_word`, so the next event faults there, with no extension's code at the fault, in `lr` or on the stack |

With no file, or another word, it loads and does nothing. The 4G's copy also crashes the COP from the audio engine's
command site; 2.3's match for that site is not checked (the address map marks it I), so this copy leaves it out.

On a player, put `crash-test.rbx` from
`python3 ../rainbos-tools/build_ext.py --model ipod-3g --firmware . --stock <Firmware-2.2.3> research/crash-test` in
`RainbOS\ext\` and one of the words in `RainbOS\crash-test.txt`. Remove both afterwards, and `RainbOS\skip.txt` with
them.
