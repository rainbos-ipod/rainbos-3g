#!/usr/bin/env python3
"""Builds the RainbOS 3G core into a patch file for the installer.

    python3 core/build.py [--stock Firmware-2.2.3] [--version 0.1] [--out build/core]

Compiles core.c, crash.c, hooks.S and crash.S for the ARM7TDMI in ARM state with Apple's clang, links them at
0x346370, right after RetailOS 2.3's image, with ld.lld against the symbol file sdk/apple.ld, refuses any
instruction the ARM7TDMI cannot run, and writes `rainbos-core.json`: the linked core appended to osos, and a `bl` or
`b` into it at each hook site. Each hook site's write carries the SHA-256 of the stock instruction it replaces,
which the installer checks before writing. With --stock, the build also checks those instructions against the
stock binary itself.

The About screen's Version row reads "RainbOS <version>" in place of Apple's 2.3, as on every model. rainbos-tools'
release.py passes the release's version with --version; a developer build without it reads "RainbOS dev". The version is
part of the core, so cores built with different versions differ.

The 4G core's fixes of Apple's bugs, its EQ work, lists, audio stages, unmount notice and Options are not in the
3G's core yet: ticket 0248 ports the fixes, and later tickets the rest.
"""

import argparse
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paths import MODEL, REPO, SDK  # noqa: E402, puts rainbos-tools on sys.path
from models import model  # noqa: E402
from toolchain import CFLAGS, check_instructions, run, symbols  # noqa: E402

BASE = 0x346370
# The end of the RAM the core may use: Apple's statics begin here (docs/research/3g-firmware-layout.md).
RAM_LIMIT = 0x360000
# Apple's Firmware-2.2.3, from the model table in rainbos-tools: its SHA-256, and where Apple's code image is in it.
# Format version 2 puts the image's data at its directory offset, so image offset 0 is file offset 0x4400.
STOCK_SHA256 = model(MODEL).stock_sha256
STOCK_IMAGE_AT = model(MODEL).image_at
STOCK_IMAGE_LEN = model(MODEL).image_len

# Each hook site: image offset, the stock instruction there, the stub, and how the site enters it. A `bl` stub
# runs the instruction it replaces and returns after the site; a `b` stub replaces the path from the site on. The
# sites are 2.3's matches for the 4G core's (docs/research/3g-core-address-map.md, all V).
HOOKS = [
    (0x0E4068, 0xE1A04000, "hook_boot", "bl"),    # mov r4, r0: the database parse driver, after its push
    (0x0C5754, 0xE1A00004, "hook_import", "bl"),  # mov r0, r4: the importer's normal exit
    (0x088E98, 0xE5954020, "hook_event", "bl"),   # ldr r4, [r5, #0x20]: the interface task's event loop
    (0x0A1288, 0xE3500006, "hook_lookup", "b"),   # cmp r0, #6: the global lookup's not-found exit
    (0x0808E8, 0xE59D0000, "hook_resource", "bl"),  # ldr r0, [sp]: the resource lookup's exit
    (0x081A80, 0xE28D5068, "hook_about_version", "bl"),  # add r5, sp, #0x68: About's version text is formatted
    # Apple's exception vectors, on both cores (crash.S): each `b` to Apple's handler becomes a `b` to the crash
    # screen's entry.
    (0x000004, 0xEA00004D, "crash_undef", "b"),     # b 0x140: undefined instruction
    (0x00000C, 0xEA000051, "crash_prefetch", "b"),  # b 0x158: prefetch abort
    (0x000010, 0xEA000056, "crash_data", "b"),      # b 0x170: data abort
]
# What the About screen calls a core built without a release's version.
DEV_VERSION = "dev"
VERSION_RE = re.compile(r"[0-9A-Za-z.\-]{1,4}")


def branch(site, target, link):
    off = (target - (site + 8)) >> 2
    if not -(1 << 23) <= off < (1 << 23):
        sys.exit(f"{target:#x} is out of branch range from {site:#x}")
    return (0xEB000000 if link else 0xEA000000) | (off & 0xFFFFFF)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--stock", type=Path, help="Apple's Firmware-2.2.3, to check the hook sites against")
    ap.add_argument("--version", default=DEV_VERSION,
                    help=f"the release's version, which About shows; {DEV_VERSION!r} when not a release")
    ap.add_argument("--out", type=Path, default=REPO / "build" / "core")
    a = ap.parse_args()
    if not VERSION_RE.fullmatch(a.version):
        sys.exit(f"--version {a.version!r}: up to 4 letters, digits, dots and hyphens, so the About row fits")
    out = a.out
    out.mkdir(parents=True, exist_ok=True)

    run(["clang", *CFLAGS, "-I", SDK, f'-DRAINBOS_VERSION="{a.version}"', "-c", HERE / "core.c", "-o", out / "core.o"])
    run(["clang", *CFLAGS, "-I", SDK, f'-DRAINBOS_VERSION="{a.version}"', "-c", HERE / "crash.c", "-o", out / "crash.o"])
    run(["clang", "--target=arm-none-eabi", "-mcpu=arm7tdmi", "-marm", "-c", HERE / "crash.S", "-o", out / "crash_s.o"])
    run(["clang", "--target=arm-none-eabi", "-mcpu=arm7tdmi", "-marm", "-c", HERE / "hooks.S", "-o", out / "hooks.o"])
    elf = out / "core.elf"
    run(["ld.lld", "-T", HERE / "core.ld", "-L", SDK, "--gc-sections", "-Map", out / "core.map",
         "-e", "hook_boot", *(f"--undefined={stub}" for _, _, stub, _ in HOOKS),
         "-o", elf, out / "hooks.o", out / "core.o", out / "crash.o", out / "crash_s.o"])
    syms = symbols(elf)
    check_instructions(elf, syms)

    blob_path = out / "core.bin"
    run(["arm-none-eabi-objcopy", "-O", "binary", "-j", ".text", "-j", ".rodata", "-j", ".data", elf, blob_path])
    # objcopy stops at the last loaded byte; the link's end includes the alignment after it.
    blob = blob_path.read_bytes()
    blob += bytes(syms["__image_end"] - BASE - len(blob))
    if syms["__image_start"] != BASE or len(blob) != syms["__image_end"] - BASE:
        sys.exit(f"the image is {len(blob):#x} bytes but the link says {syms['__image_end'] - BASE:#x}")

    stock = None
    if a.stock:
        raw = a.stock.read_bytes()
        if hashlib.sha256(raw).hexdigest() != STOCK_SHA256:
            sys.exit(f"{a.stock} is not Apple's Firmware-2.2.3")
        stock = raw[STOCK_IMAGE_AT:STOCK_IMAGE_AT + STOCK_IMAGE_LEN]

    writes = [{"image": "osos", "offset": f"{BASE:#x}", "data": blob.hex(), "expect": "new"}]
    for site, expected, stub, how in HOOKS:
        if f"{stub}_displaced" in syms:
            at = syms[f"{stub}_displaced"] - BASE
            (displaced,) = struct.unpack_from("<I", blob, at)
            if displaced != expected:
                sys.exit(f"{stub} runs {displaced:#010x} in place of the {expected:#010x} it replaces at {site:#x}")
        old = struct.pack("<I", expected)
        if stock is not None and stock[site:site + 4] != old:
            sys.exit(f"the stock binary does not hold {expected:#010x} at {site:#x}")
        writes.append({
            "image": "osos",
            "offset": f"{site:#x}",
            "data": struct.pack("<I", branch(site, syms[stub], how == "bl")).hex(),
            "expect_sha256": hashlib.sha256(old).hexdigest(),
        })

    patch = {
        "format": 1,
        "name": "RainbOS 3G core",
        "description": "Safe start on Menu and Select, heap report in RainbOS\\heap.txt, the extension loader, which "
                       "loads RainbOS\\ext\\*.rbx and logs to RainbOS\\load.txt, extension strings and menu items, "
                       "the crash screen, and About's Version row reading "
                       f"\"RainbOS {a.version}\" (ticket 0247).",
        "stock_sha256": STOCK_SHA256,
        "writes": writes,
    }
    (out / "rainbos-core.json").write_text(json.dumps(patch, indent=2) + "\n")
    end = syms["__noinit_end"]
    print(f"core: {len(blob)} bytes at {BASE:#x}..{BASE + len(blob):#x}, RAM to {end:#x} of {RAM_LIMIT:#x}")
    print(f"osos grows by {BASE + len(blob) - STOCK_IMAGE_LEN} bytes; hooks: "
          + ", ".join(f"{site:#x} -> {stub} {syms[stub]:#x}" for site, _, stub, _ in HOOKS))
    print(f"wrote {out / 'rainbos-core.json'}")


if __name__ == "__main__":
    main()
