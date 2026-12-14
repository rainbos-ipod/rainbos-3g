# RainbOS 3G

RainbOS is firmware for the iPod 3rd generation (the 3G, with touch buttons above its wheel). It keeps Apple's own
software for that iPod, RetailOS 2.3, so the menus, syncing and playback you know stay the same, and adds a small
core that loads extensions: features you add or remove as files, without rewriting the iPod's software again.

RainbOS 3G is at its start. Its core boots in the rainbow-emu emulator, loads extensions and shows a crash screen;
no 3G has run it yet, and the installer does not offer it yet (ticket 0187). RainbOS 4G, for the 4th generation
mono, is the project's first model; its repository is
[rainbos-4g](https://github.com/rainbos-ipod/rainbos-4g).

## What the core does

- **Safe start.** Hold Menu and Select from the reset until the menu shows, and RainbOS loads no extensions. Menu and
  Play, the 4G's combination, resets a 3G.
- **Extensions.** It loads `.rbx` files from `RainbOS\ext\` on the iPod's disk and logs what it loaded to
  `RainbOS\load.txt`. Extensions use API 1.1: strings, menu items and functions a menu item calls.
- **About.** Settings > About's Version row reads RainbOS and the version, such as `RainbOS 0.1`, as on every model.
- **Crash screen.** If an extension crashes the iPod, the core says which, restarts at a button press, and leaves
  that extension out until its file changes; the report is `RainbOS\crash.txt`.
- **Heap report.** `RainbOS\heap.txt`, for developers.

[core/README.md](core/README.md) has the details and how the PP5002, the 3G's chip, differs from the 4G's.

## Building

You need macOS with Apple's command line tools (for `clang`), `ld.lld` and `arm-none-eabi-objcopy`
(`brew install lld arm-none-eabi-binutils`), Python 3, and these checkouts beside this one:

- [rainbos-tools](https://github.com/rainbos-ipod/rainbos-tools): the extension builder, the release script,
  `testlib` and the model table. `RAINBOS_TOOLS` names a checkout somewhere else.
- [rainbow-emu](https://github.com/rainbos-ipod/rainbow-emu), built with `cargo build --release`, for the tests.
  `RAINBOW_EMU` names the binary.

Apple's firmware is never in this repository. Download Apple's `iPod_2.2.3.ipsw` and take `Firmware-2.2.3` out of
it; its SHA-256 is `73817276159e53cbe3d988a76843c663706a621a19cccc6af4eb957d735f63c3`:

```sh
curl -O https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2687.20060912.IPwdC/iPod_2.2.3.ipsw
unzip iPod_2.2.3.ipsw Firmware-2.2.3
```

```sh
S=~/ipod-research/3g/stock/Firmware-2.2.3
python3 core/build.py --stock $S
python3 ../rainbos-tools/build_ext.py --model ipod-3g --firmware . --stock $S extensions/hello
```

## Contents

- `core/`: the core, its build, `area.py`, which builds a firmware area for the emulator, and its tests.
- `sdk/`: `rainbos.h`, the extension API 1.1, and `apple.ld`, the RetailOS 2.3 functions and hook sites extensions
  bind to, each with its 3.1.1 counterpart.
- `extensions/hello/`: the first extension: Hello at the end of Music, and Hello on About.
- `research/crash-test/`: an extension that crashes on purpose, for the crash screen's tests.
- `docs/research/`: what was measured from Apple's 2.3: the firmware layout (ticket 0174) and the core's address
  map (ticket 0179), with what the emulator showed (ticket 0247).

## Running the tests

```sh
python3 core/test_e2e.py
python3 core/test_crash.py
```

They need `Firmware-2.2.3` (`RAINBOW_STOCK`, default `~/ipod-research/3g/stock/Firmware-2.2.3`), rainbow-emu and
rainbos-tools' testlib (`cargo build --release` in its `testlib/`), and write under `build/`.

## Firmware releases

A tag `vX.Y.Z` pushed to GitHub runs [`.github/workflows/release.yml`](.github/workflows/release.yml), which fetches
Apple's firmware from a private location named by a repository secret, builds the core with rainbos-tools'
`release.py --model ipod-3g --core-only`, and attaches `rainbos-3g-manifest.json` and the core's patch to a draft
GitHub Release. The manifest's target is `ipod-3g` and About shows "RainbOS X.Y". To build one on a Mac:

```sh
python3 ../rainbos-tools/release.py --model ipod-3g --firmware . --tag v0.1.0 --stock $S --core-only \
    --assets build/release-assets
python3 ../rainbos-tools/release.py --model ipod-3g --check-assets build/release-assets
```

rainbos-4g's `docs/release-manifest.md` describes the manifest.

## Licence

GPL-3.0. See [LICENSE](LICENSE).
