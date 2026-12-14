# The RainbOS 3G core

The core is the part of RainbOS written into Apple's firmware image, RetailOS 2.3 for the iPod 3G. It is the RainbOS
4G core's design on a PP5002: it checks for safe start, loads extensions and gives them API 1.1, answers Apple's
lookups for extension strings and menu items, writes a heap report, shows About's version, and shows a crash screen.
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
  row read `RainbOS 3G <version>`: `RainbOS 3G 0.1` from a release, `RainbOS 3G dev` from a developer build, and
  `RainbOS 3G safe` after a safe start. 2.3's row is narrower than 3.1.1's, so each of these cuts Apple's label to
  "Ver..."; `RainbOS 3G` alone or `RainbOS 0.10` leave it whole. The label is not looked up through the resource
  lookup the core hooks, so the core can't rename it. Whether to keep the model's name or the whole label is for the
  product owner.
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

The 4G core's fixes of Apple's bugs (ticket 0248 ports them), its EQ work, lists, audio stages, unmount notice and
Options are not here yet. API 1.1 is the 4G's API 1.1: `log`, `register_function`, `patch_word`, `register_string` and
`add_menu_item`.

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
```

`build.py` compiles `core.c`, `crash.c`, `hooks.S` and `crash.S` with the flags and the ARMv4T check in
rainbos-tools' `toolchain.py`, links them with `ld.lld` at `0x346370`, right after Apple's image, against
`sdk/apple.ld`, and writes `build/core/rainbos-core.json`, a patch for the installer's `build` command. Each hook
write carries the SHA-256 of the stock instruction it replaces, so the patch holds no Apple bytes. The core is
29,056 bytes, and with its `.bss` and `.noinit` it reaches `0x35bf10`, below Apple's statics at `0x360000`.

`area.py` builds a firmware area from Apple's file and patches, as the installer's `build` does for the 4G mono. The
installer has no 3G model entry yet and its firmware-format crate reads only format version 3 (ticket 0187), so the
tests build their areas here. 2.3's file is format version 2: an image's data starts at its directory offset with no
leading block. `osos` grows past the 152 bytes before `aupd`, so `aupd` moves to `0x364400`, the first sector after an
`osos` of `0x360000` bytes; whether a real 3G's firmware partition reaches that far needs a player.

`test_e2e.py` boots areas in `rainbow-emu --model 3g` on 20-track testlib disks: with no extensions, with hello and
five copies the loader must refuse, with Menu and Select held from reset, with hello chosen from the end of Music,
with a release's version, with stock firmware, and on FireWire power. It checks the logs and About's Version row
against hashes recorded from screenshots checked by eye. `test_crash.py` crashes the player four ways with
[`research/crash-test`](../research/crash-test/), reads the screen and the records, restarts, and boots the next
start with the record put back over GDB. Both need Apple's firmware, which is not in this repository, rainbow-emu
and testlib; `paths.py` finds them.
