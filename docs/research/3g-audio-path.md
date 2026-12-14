# The 3G's audio path and the PP5002's headroom (ticket 0250)

Measured on 2026-12-14 in rainbow-emu `--model 3g` (main `fb36df5`, release build) with the probe in
`research/0250-audio-path/`, and read from 2.3's image. Nothing ran on a player. Marks: V read in 2.3's image, E seen
in the emulator, R reported by Rockbox and not checked, I inferred.

## Answer

1. **2.3's DSP chain runs on the COP.** The chain `0x11d238`, which runs Apple's EQ stage (`0x12fc30`) first, is
   called from the output worker at `0x11d8d8`, and every hit of `0x11d278` during MP3, AAC and WAV playback was on
   the COP (E). On the 4G mono the chain runs on the CPU. The slot is in the uncached window, such as `0x04451d80`,
   r7, with its length in r6: `0x1200` bytes, 1,152 frames, for MP3 and WAV, `0x1000`, 1,024 frames, for AAC (E).
2. **The stage site is `0x11d278`**, `asr r0, r6, #31`, right after the EQ stage's call. After it 2.3 sums the
   slot's words into a checksum (`0x1201f4`, read only, V) and may run one of two fades (`0x11a4dc`, `0x11a2f8`,
   when `+0xd94` of the chain's object is set, I), then hands the slot on. A stage here changes what plays: Mono
   Audio's and Crossfeed's 3G suites record it sample for sample (E).
3. **2.3 runs the PP5002 at 24 MHz while a song plays.** Its clock routine (`0x12f1a0` to `0x12f2fc`, V) writes
   Rockbox's `PLL_DIV` and `PLL_MULT` (`0xcf005018`, `0xcf00501c`) for 64 and 80 MHz and `CLOCK_SOURCE = 0x55`, PLL
   off, for 24 MHz (V for the stores, R for the register names). In the emulator it went 24, 64, 80, then 64 MHz
   during boot; at Play it raised the clock to 80 MHz, dropped to 64 MHz 5 s later and to 24 MHz 7 s after Play, and
   stayed there to the end of the 20 s song, for MP3, AAC and WAV alike; Pause raised it to 80 MHz and 5 s later it
   was back at 24 (E). Whether 2.3 raises it again when the decoder falls behind cannot be seen in the emulator,
   which runs one instruction a cycle at 80 a microsecond whatever the PLL says, so the decoder never falls behind.
4. **At 24 MHz the PP5002 has little to spare.** Steady playback, 5 s from about 9 s after Play, stock 2.3, ticket
   0048's test music (pink noise and two tones at about -6 dBFS) on 20 s tracks (E):

   | Playing | CPU instructions/s | COP instructions/s | CPU at 24 MHz | COP at 24 MHz |
   |---|---|---|---|---|
   | WAV, 16-bit 44.1 kHz | 0.76 M | 2.45 M | 3% | 10% |
   | MP3 128 kb/s | 9.83 M | 10.87 M | 41% | 45% |
   | MP3 320 kb/s | 9.87 M | 15.92 M | 41% | 66% |
   | AAC 128 kb/s | 0.67 M | 17.60 M | 3% | 73% |
   | AAC 256 kb/s | 0.71 M | 19.75 M | 3% | 82% |

   The busy fractions count one cycle an instruction. MP3 splits between the cores, what looks like synthesis (I) on the CPU in fast
   RAM (`0x40001f00` to `0x40002300`, 64% of the CPU's instructions) and the rest on the COP; AAC runs wholly on the
   COP, in fast RAM from `0x40001b00` to `0x40007e00`; the DSP chain and the I2S feed are on the COP too (E). On the
   4G mono, at 80 MHz, the same songs took 6.35 to 10.52 M a second on the CPU and 6.80 to 11.38 M on the COP.
   The ARM7TDMI takes 3 cycles for a load, 2 for a store and up to 5 for a multiply, and SDRAM misses the cache, so
   a player needs 1.5 to 3 cycles an instruction (as `rainbos-4g`'s `audio-path-and-eq.md` reckons for the 4G, I):
   AAC at 256 kb/s on a 24 MHz COP does not fit by that reckoning, so 2.3 must run the COP faster than the emulator
   shows, or decode with fewer instructions than the emulator counts, on a player.
5. **What the stages cost, on the COP** (E, each suite's cost test, a 1 kHz stereo WAV tone):

   | Stage | COP instructions a frame | a second | at 24 MHz |
   |---|---|---|---|
   | Mono Audio | 9.8 | 0.43 M | 1.8% |
   | Crossfeed | 34.5 | 1.52 M | 6.3% |

   Both suites play every frame of 5 s with the stage on, and Crossfeed's plays MP3 at 320 kb/s and AAC at 256 kb/s
   without a gap (E). With AAC at 256 kb/s and Crossfeed the COP counts 21.3 M a second, 89% of 24 MHz at one cycle
   an instruction. Whether a player keeps up there is the first thing ticket 0257 should listen for; MP3 and WAV
   leave room on any reckoning.

## Settings items on 2.3

The core's Settings items needed no new hook (V, E). 2.3's Settings menu, Menu `0x278d`, has 3.1.1's ten-word items,
word 6 the value ID: About `0x2579`, Main Menu `0x278f`, Shuffle `0x27a9`, Repeat `0x27ad`, Backlight Timer `0x279f`,
EQ `0x27b1`, Sound Check `0x282e`, Contrast `0x27a7`, Clicker `0x282d`, Date & Time `0x2825`, Contacts `0x2826`,
Language `0x27b4`, Legal (none) and Reset All Settings `0x2828`. Each row looks up 'BMap' and then 'Str ' for its
value ID; a provider in the chain answers Shuffle's with "Off" by looking up 'Str ' `0x27aa`, Sound Check's with
'Str ' `0x279e` "Off" and Clicker's with `0x279d` "On"; About's 'BMap' is the arrow and its 'Str ' is nothing. So the
4G's design ports: an item copied from Sound Check with an extension's value ID shows the text the core answers.
Tests walk Settings one six-step turn of the touch wheel a row; the turn that first scrolls the list moves two rows
(E).

## The other audio extensions

- **Volume Limit (not ported).** It opens its list of limits with API 1.3's `open_list`, which the 3G's core does
  not have (ticket 0249 found 2.3's list screens unmapped). 2.3's codec path differs from 3.1.1's as well: the
  WM8731's register write is `0x140614(register, value)`, with no driver object, and sends `(register << 9) | value`
  to I2C address `0x34` through `0x12bc9c` and the controller's write `0x12564c` (V, E). A volume step on Now Playing
  writes register 2 alone, `0x1d9` to `0x1dc`, with bit 8 set to load both channels (E), where 3.1.1 writes registers
  2 and 3. So the hook site is `0x140618`, `mov r5, r0`, the cap applies to register 2 and 3 writes with or without
  bit 8, and 2.3's volume function, interface object, ceiling, codec cache and Reset All Settings native are still
  to be found.
- **Custom EQ (not ported).** Its band list needs API 1.3 too. 2.3's EQ is Apple's software EQ, as on the 4G (0179),
  but the core's EQ pre-cut, which Custom EQ's boosts rely on and its suite measures, is not in the 3G's core; 2.3
  keeps its presets in a list at `0x439c10` with no preset find (0179, I); and Apple's filter table, its count and
  the RAM word the loader reads it from are not mapped. Its Settings row needs `RAINBOS_VALUE_ARROW`, About's
  `0x2579` on 2.3.
- **Gapless (not started).** 0175 put it last. 15 of its 18 sites are not found in 2.3 (0179), whose playback
  engine's layout differs throughout; and with the COP at 82% for AAC at 256 kb/s at 24 MHz, decoding the next track
  ahead would need the clock raised.
