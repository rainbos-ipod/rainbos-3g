# The RainbOS 3G core

The core is the part of RainbOS written into Apple's firmware image, RetailOS 2.3 for the iPod 3G. It is the RainbOS
4G core's design on a PP5002: it checks for safe start, loads extensions and gives them API 1.1, 1.2's Settings
items, 1.3's lists, 1.6's audio stages and 1.8's Options, answers Apple's lookups for extension strings, values and menu items, writes a heap report, shows About's version, fixes two shuffle bugs,
plays WAV tracks to their end, opens audiobooks with a version 1 `mdhd`, and shows a crash screen.
Every Apple address it uses is in [3g-core-address-map.md](../docs/research/3g-core-address-map.md) (ticket 0179);
what rainbow-emu showed about them is in that note's "Checked in rainbow-emu" section.

- **Safe start.** When the database parse driver starts, about 0.47 s after reset in the emulator, the core reads
  GPIO A's input, `0xcf000030`, which Apple's button tasks read too. Menu (`0x10`) and Select (`0x02`) both held,
  active low, with the hold switch (`0x20`) off, mean a safe start, and the loader loads nothing. On the 4G the
  combination is Menu and Play, but Menu and Play resets a 3G, and Previous and Next start disk mode, so the 3G's is
  Menu and Select, held from the reset until the menu shows. The pins are levels, so a button held since the reset
  reads as held; the 4G's click wheel needed a query for that (ticket 0169), the 3G needs none. Hold on pulls every
  pin low, so the core reads no buttons while it is on.
- **Extension loader.** As the 4G's: it loads every `.rbx` file in `RainbOS\ext\`, checks its header, API version,
  tables and hook sites, and logs what it loaded or refused to `RainbOS\load.txt`. 2.3's directory listing gives
  FAT's 8.3 names in capitals, so the log reads `load HELLO.RBX`.
- **Strings and menu items.** The resource lookup's exit, `0x808e8`, answers 'Str ' for the IDs extensions register,
  from `0x7a00` (2.3's resource files hold IDs from -0x13b to 0x4b8f), and gives Apple's menu builder a copy of each
  menu extensions add items to. 2.3's menus have 3.1.1's layout: a count and items of ten words. The global lookup's
  not-found exit, `0xa1288`, answers the global IDs extensions register, from `0x1000`, with a function object from
  Apple's constructor `0x129f70`, so a menu item can call an extension.
- **About.** The core hooks `0x81a80`, where About has formatted Apple's version as a C string, and makes the Version
  row read `RainbOS <version>`, as on every model: `RainbOS 0.1` from a release, `RainbOS dev` from a developer
  build, and `RainbOS safe` after a safe start. 2.3's row is narrower than 3.1.1's, but these leave Apple's label
  "Version" whole, as `RainbOS 0.10` does; the rows match the 4G's pixel for pixel.
- **Crash screen.** Apple's undefined-instruction, prefetch-abort and data-abort vectors, `0x4`, `0xc` and `0x10`,
  go to the core on both cores, as on the 4G. The screen draws on the same HD66753 through the PP5002's LCD bridge at
  `0xc0001000`, turns the backlight on with bit 1 of the bridge's control word, waits for a button on GPIO A and
  restarts through `DEV_RS` `0xcf005030`. The record is kept at `0x40015200` in fast RAM and in SDRAM past the
  core's `.bss`; the next start writes `RainbOS\crash.txt` and leaves the extension out until its file changes. The
  screen's advice names Menu and Select.
- **One file read and the heap report.** As the 4G's: it reads `RainbOS\hello.txt` and writes `RainbOS\heap.txt`.
  The samples give Apple's free bytes, used bytes and allocations from the control block at `0x380500`; 2.3's region
  table and free list are not found, so the report has no walk of the free list, and no disk type, since 2.3's ATA
  device object is not found either. The core writes nothing on FireWire power (GPIO C4 low) and, during playback,
  waits for the music to stop (I2S enable, `0xc0002500` bit 0), since the PP5002's disk power bit is not known.

- **Shuffle fixes.** The 4G's two, at 2.3's places, in `SHUFFLE_FIXES` in `build.py` (ticket 0248). 2.3 has no
  random index function: each of its four shuffles seeds a Park-Miller state once a boot from `0xa06cc`, a read of
  `0xcf005020`, and calls the generator `0xc31b4`. Bug 2: a seed of 0, `0x7fffffff` or `0x80000001` stops the
  generator, and every index is then one past the end; the four seeding calls (`0x54470`, `0x5458c`, `0x54654`,
  `0xe1328`) now go to `shuffle_seed` in `hooks.S`, which makes the seed 1 to `0x40000000`. rainbow-emu reads
  `0xcf005020` as 0, so in the emulator stock 2.3's Shuffle Songs never shuffles; what the word counts on a real
  PP5002 is not known. Bug 3: the album shuffle's inner loop, `0x54568` to `0x545d0`, swaps each song with one
  picked from the start of the whole list instead of from its album, so in the hidden mode that also shuffles each
  album's songs (settings + 0x93, which Settings cannot reach and Album Mix can) songs move between albums. Twelve
  words from `0x54580` drop a redundant reload, move up one word and add the album's start.
- **WAV fix.** The WAV decoder `0x598c8` computes the bytes left as the data's end minus the position plus one slot,
  so every WAV track loses its last slot, 1,152 frames. `WAV_FIXES` turns the add at `0x59908` into `mov r0, r0`, as
  on the 4G.
- **Version 1 `mdhd`.** The MP4 parser's `mdhd` case refuses any version but 0, so a book past 2^32 samples does not
  open and 2.3 goes back to the main menu. `AUDIOBOOK_FIXES` sends the branch at `0x12e5c8` to `ab_mdhd_version` in
  `hooks.S`, the 4G's routine at 2.3's addresses, which reads version 1.

Each fix's write carries the SHA-256 of the stock bytes it replaces. The 4G's other audiobook fixes are not here:
2.3 has the chapter-time division and the 127-chapter caps in its code, but shows no chapters of an MP4 book, so
nothing they change can be seen; the AAC seek's conversions and the cached read's end-of-file path were not found
([3g-core-address-map.md](../docs/research/3g-core-address-map.md), "The core's fixes on 2.3"). The 4G core's EQ
work, heap, resources and unmount notice are not here yet. API 1.1 is the 4G's API 1.1: `log`,
`register_function`, `patch_word`, `register_string` and `add_menu_item`.

- **Settings items (API 1.2, ticket 0250, `settings.c`).** 2.3's Settings rows are 3.1.1's: word 6 of an item is a
  value ID, and the row shows the text Apple's resource lookup answers for 'Str ' and that ID, or the arrow when
  'BMap' answers one (V, E: Shuffle's row looks up 'Str ' `0x27a9`, which a provider answers with "Off", 'Str '
  `0x27aa`). `register_value` hands out value IDs from `0x7900`; `add_setting` adds a copy of the Settings item
  (Menu `0x278d`) whose value ID is `after`; the lookup's exit answers a value ID with the text of the string its
  function names, and then commits the CPU's cache, since the row redraws after its action and an audio stage on
  the COP may read what the action changed (I: the PP5002's cache needs a player). 2.3's value IDs, On `0x279d`,
  Off `0x279e` and the arrow, About's `0x2579`, are in `sdk/rainbos.h`.
- **Audio stages (API 1.6, ticket 0250, `audio.c`).** `hook_dsp_out` replaces `asr r0, r6, #31` at `0x11d278` in the
  DSP chain `0x11d238`, right after Apple's EQ stage: r7 the slot, r6 its bytes, 1,152 frames for MP3 and WAV and
  1,024 for AAC (E). 2.3 runs the chain on the COP, not the CPU, from its output worker's call at `0x11d8d8`, with
  the slot in the uncached window at `0x04000000` (E). After the site 2.3 only sums the slot's words (`0x1201f4`) and
  may fade it (`0x11a4dc`, `0x11a2f8`). The stage table is written by the CPU and read by the COP, both through the
  uncached window, in whole cache lines. [docs/research/3g-audio-path.md](../docs/research/3g-audio-path.md) has the
  measurements.

- **Lists (API 1.3, ticket 0261, `list.c`).** The 4G's `list.c` with 2.3's IDs, addresses and offsets: an extension's
  list shows on one of Apple's browse list screens, Artists `0x25da`, Albums `0x25d9`, Genres `0x25dc` or Playlists
  `0x25d7`, each with its count field in the browse object (`+ 0x1304`, `+ 0x12fc`, `+ 0x1308`, `+ 0x130c`, 0x208
  below 3.1.1's) and its row string (`0x3364`, `0x3362`, `0x3365`, `0x3366`, 8 below 3.1.1's). At load the core
  points the browse object's row text word `0x2b894` at its own method, which answers the open lists' rows and
  passes the rest to Apple's `0x7998c`. Opening a list sets the next screen's title in element `0x25e7`, the count,
  and on-enter handler `0x1fb88`; the core's handler pushes the screen with script `0x6b0` and the header view
  `0x25e5`, and binds Select and Menu to the core's functions, global IDs `0x1040` to `0x1043`, which call the
  extension. Apple's script globals are 2.3's: the controller `0x8de`, the list `0x8df`, the browse object
  `0x8eb`, back `0x6aa` and the default keys `0x6f9`; the controller's current level is at `+ 0x104`, as on 3.1.1.
  Whether Select is still held when a hold opens a list is read from GPIO A, bit 1 low, as safe start reads it.
  Artists' count, `0xefdec`, closes the lists as Apple's Artists opens (`hook_artists_recount`).
- **Options (API 1.8, ticket 0261, `list.c`).** `hook_hold` replaces the push of `0xc0b30`, 2.3's add to On-The-Go,
  which every hold of Select in a browse list reaches through browse member `0xe9` and `0xc0ce8` (E: Artists,
  Albums, Composers and Songs rows). It opens Options as on the 4G, and cancels Apple's add with a stand-in manager
  whose On-The-Go at `+ 0x48` is 0, so `0xc0b30` returns -0x29 at once; with no option that applies, Apple's add runs
  as stock. `0xc0a60`, which ticket 0179 took for the add, is 3.1.1's `0xb1c0c`, member `0xea`, whose only script is
  2.3's `0x770`; neither core hooks it.

API 1.6 here does not hold every entry below it: 1.4's heap, 1.5's resources and 1.7's unmount notice are still the
weak stubs in `stubs.c`, so an extension that lists the 3G must not call them (sdk/rainbos.h). 1.8's `add_option`
works, although it is above 1.6; the map 0170 keeps the declared version at 1.6.

## What the PP5002 changes

| What | 4G mono (PP5020) | 3G (PP5002) | Mark |
| --- | --- | --- | --- |
| Uncached window the core writes code through | `0x10000000` | `0x04000000`, where 2.3 keeps its own uncached tables | V (2.3's literals, the emulator), R (Rockbox's cache mask) |
| Cache commit and discard | `0xf000f044` and `0xf0004000` | a store to each 16-byte line at `0xf000c000` and at `0xf0004000`, 8 KiB, while `0xcf004024` bit 0 is set | R |
| Processor ID | byte at `0x60000000` | byte at `0xc4000000`, `0x55` on the CPU | R, emulator |
| Sleep the other core | word `0x80000000` to `0x60007000` or `+4` | byte `0xca` to `0xcf004054` or `0xcf004058` | R |
| Interrupts off | `0x60004028`, `0x60004038` and their high banks | `0xcf001028`, `0xcf001038` | R |
| Restart | `DEV_RS` `0x60006004` bit 2 | `0xcf005030` bit 2 | R, emulator |
| Microsecond timer | `0x60005010` | `0xcf001110` | R |
| Buttons | click wheel at `0x7000c100` | GPIO A input `0xcf000030` | V (Apple reads it), R (bits) |
| External power | GPIO C2 low (FireWire), GPIO D3 high (USB) | GPIO C4 low (FireWire) | R; USB on the dock not known |
| LCD bridge, backlight | `0x70003000`; GPIO B3 and PWM `0x7000a010` | `0xc0001000`; bit 1 of `0xc0001000` | R |
| Music playing | I2S `0x70002800` bit 29 and disk power | I2S `0xc0002500` bit 0 | R |

## Build and test

```sh
S=~/ipod-research/3g/stock/Firmware-2.2.3
python3 core/build.py --stock $S [--version 0.1]
python3 core/area.py --stock $S --patch build/core/rainbos-core.json --out build/area.bin
python3 ../rainbos-tools/build_ext.py --model ipod-3g --firmware . --stock $S extensions/hello
python3 core/test_e2e.py
python3 core/test_crash.py
python3 core/test_fixes.py
python3 core/test_lists.py
```

`build.py` compiles `core.c`, `crash.c`, `hooks.S` and `crash.S` with the flags and the ARMv4T check in
rainbos-tools' `toolchain.py`, links them with `ld.lld` at `0x346370`, right after Apple's image, against
`sdk/apple.ld`, and writes `build/core/rainbos-core.json`, a patch for the installer's `build` command. Each hook
write carries the SHA-256 of the stock instruction it replaces, and each fix the SHA-256 of the stock bytes it
rewrites, so the patch holds no Apple bytes. The core is 33,924 bytes, and with its `.bss` and `.noinit` it reaches
`0x35d540`, below Apple's statics at `0x360000`.

`area.py` builds a firmware area from Apple's file and patches, as the installer's `build` does for the 4G mono. The
installer has no 3G model entry yet and its firmware-format crate reads only format version 3 (ticket 0187), so the
tests build their areas here. 2.3's file is format version 2: an image's data starts at its directory offset with no
leading block. `osos` grows past the 152 bytes before `aupd`, so `aupd` moves to `0x364400`, the first sector after an
`osos` of `0x360000` bytes; whether a real 3G's firmware partition reaches that far needs a player.

`test_lists.py` builds [`research/0261-list-test`](../research/0261-list-test/) and checks lists and Options in 5
emulator runs at once: a list opened from a Music item, a row redrawn, a list over it closed by its choice and by
Menu, each giving the list under it back with its highlight, Apple's Artists rows after a list used their screen,
Options from an album row (row -1) and a song row (row 2) and Menu back through it, and, with no option, a hold of
Select that adds the song to On-The-Go with the same screens as stock 2.3. After Menu, 2.3 does not move for the
first turn of the wheel and moves two rows for the second (E), so the scripts turn slowly and account for it.

Settings items and audio stages are tested by the extensions that use them: Mono Audio's and Crossfeed's 3G suites
in rainbos-extensions (`test_mono_audio_3g.py`, `test_crossfeed_3g.py`) build against this repository.

`test_e2e.py` boots areas in `rainbow-emu --model 3g` on 20-track testlib disks: with no extensions, with hello and
five copies the loader must refuse, with Menu and Select held from reset, with hello chosen from the end of Music,
with a release's version, with stock firmware, and on FireWire power. It checks the logs and About's Version row
against hashes recorded from screenshots checked by eye. `test_crash.py` crashes the player four ways with
[`research/crash-test`](../research/crash-test/), reads the screen and the records, restarts, and boots the next
start with the record put back over GDB. All three suites need Apple's firmware, which is not in this repository,
rainbow-emu and testlib; `paths.py` finds them.

`test_fixes.py` shows each fix failing on stock 2.3 and working with the core, in 9 emulator runs at once, in
about 80 s. Shuffle Songs on 40 songs with the seed forced to 0 plays every album whole on stock and shuffles with
the core (Bug 2). Shuffle set to Albums with the hidden mode on moves songs between albums on stock and keeps every
album whole, its songs shuffled, with the core (Bug 3). Both read the play order off Now Playing: paused, Next steps
through the list, and each screen's title and album rows are compared by hash. Three 1-second WAV tones recorded at
the I2S output lose 1,152 frames each on stock and play whole, sample for sample, with the core. The 4 h book with a
version 1 `mdhd` sends stock back to the main menu and plays with the core, whose Now Playing shows its 4 h length,
read glyph by glyph. Two test patches, applied to stock and to the core alike, switch on what 2.3's menus cannot
reach: one fixes the value `0xa06cc` returns, and one makes the start of a shuffled play list read the Albums byte
where it reads the hidden mode's, as Album Mix would.
