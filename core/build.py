#!/usr/bin/env python3
"""Builds the RainbOS 3G core into a patch file for the installer.

    python3 core/build.py [--stock Firmware-2.2.3] [--version 0.1] [--out build/core]

Compiles core.c, crash.c, the other C files in core/, hooks.S and crash.S for the ARM7TDMI in ARM state with
Apple's clang, links them at 0x346370, right after RetailOS 2.3's image, with ld.lld against the symbol file
sdk/apple.ld, refuses any instruction the ARM7TDMI cannot run, and writes `rainbos-core.json`: the linked core appended to osos, and a `bl` or
`b` into it at each hook site. Each hook site's write carries the SHA-256 of the stock instruction it replaces,
which the installer checks before writing. It also rewrites Apple's code in place for two shuffle bugs, the WAV
decoder's early stop and the refusal of a version 1 mdhd, each write carrying the SHA-256 of the stock bytes it
replaces. With --stock, the build also checks those instructions against the stock binary itself.

The About screen's Version row reads "RainbOS <version>" in place of Apple's 2.3, as on every model. rainbos-tools'
release.py passes the release's version with --version; a developer build without it reads "RainbOS dev". The version is
part of the core, so cores built with different versions differ.

The 4G core's EQ work, heap entries, resources and unmount notice are not in the 3G's core yet; later tickets port
them.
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
    (0x11D278, 0xE1A00FC6, "hook_dsp_out", "bl"),  # asr r0, r6, #31: the DSP chain, after Apple's EQ (ticket 0250)
    (0x0EFDF0, 0xE1A04000, "hook_artists_recount", "bl"),  # mov r4, r0: Artists' count, after its push (0261)
    (0x0C0B30, 0xE92D43F0, "hook_hold", "b"),  # push {r4-r9, lr}: Apple's hold-Select add, which opens Options (0261)
    # Apple's exception vectors, on both cores (crash.S): each `b` to Apple's handler becomes a `b` to the crash
    # screen's entry.
    (0x000004, 0xEA00004D, "crash_undef", "b"),     # b 0x140: undefined instruction
    (0x00000C, 0xEA000051, "crash_prefetch", "b"),  # b 0x158: prefetch abort
    (0x000010, 0xEA000056, "crash_data", "b"),      # b 0x170: data abort
]
# What the About screen calls a core built without a release's version.
DEV_VERSION = "dev"
VERSION_RE = re.compile(r"[0-9A-Za-z.\-]{1,4}")


# --- The 4G core's fixes of Apple's bugs, at 2.3's places (ticket 0248) ---
# Each is a bug ticket 0179 found in 2.3 (docs/research/3g-core-address-map.md) and rainbow-emu showed (core/
# test_fixes.py). Each entry: image offset, the SHA-256 of the stock bytes it replaces, and the new words. A branch
# is (mnemonic, target), where the target is an image offset or the name of a routine in hooks.S.
SHUFFLE_FIXES = [
    # Bug 3: the album shuffle 0x54240's inner loop, 0x54568 to 0x545d0, swaps work[k] (r4) with work[j], where j
    # counts from the album's start (r8), so songs move between albums and some play twice while others never
    # play. The loop's redundant reload of the seed state's address at 0x54584 goes, the words after it move up
    # one, and the freed word adds the start: work[k] swaps with work[start + j]. The seeding call it carries is
    # Bug 2's, below. Only the branch at 0x54580 enters the words moved.
    (0x54580, "af2d9d5aed969ec306a6a5595fd6a860ff161aa0996632d68838381fa082615b", [
        ("bne", 0x54598),        # the state is seeded: on to the index
        0xE3A00001,              # mov r0, #1
        0xE5810008,              # str r0, [r1, #8]: the seeded flag; r1 still holds 0x4205dc
        ("bl", "shuffle_seed"),  # was bl 0xa06cc
        0xE59F1170,              # ldr r1, [pc, #0x170]: 0x4205dc, from the literal at 0x54708
        0xE5810004,              # str r0, [r1, #4]: the state
        0xE59D0004,              # ldr r0, [sp, #4]: k - start + 1
        0xE1A01800,              # lsl r1, r0, #16
        0xE1A01841,              # asr r1, r1, #16
        0xE59F0160,              # ldr r0, [pc, #0x160]: the state 0x4205e0, from the literal at 0x5470c
        ("bl", 0xC31B4),         # j in 0 .. k - start
        0xE0800008,              # add r0, r0, r8: j += start
    ]),
    # Bug 2: the three other seeding calls, in Albums' album order (0x54470), Songs (0x54654) and the other shuffle
    # 0xe1308, which has its own state at 0x4429e0, call shuffle_seed in place of the seed.
    (0x54470, "f2890b895fb50be0cc8f8175811f78b264311f4b3fada7e858a86af93ad47ab3", [("bl", "shuffle_seed")]),
    (0x54654, "63e74c682f9d9472fb7e77ee381f63b2bbd9500df9b4729ac0047891c330f8e5", [("bl", "shuffle_seed")]),
    (0xE1328, "653844f7ecdbd385bc8ff527da3bbeee06f95c0502fb2ac49b358b104227b734", [("bl", "shuffle_seed")]),
]

# The WAV decoder 0x598c8 computes the bytes left as the data's end minus the position plus one slot (r5), so it
# stops a slot early and every WAV track loses its last slot. The add becomes `mov r0, r0`: the decoder reads the
# remainder into its last slot and zero-fills the rest, as it does for any short slot.
WAV_FIXES = [
    (0x59908, "5889f68424af12f42bc1285bcd6fc3725fcbb0380bd06adaac76133ab6a55b5f", [
        0xE1A00000,              # mov r0, r0, was add r0, r0, r5
    ]),
]

# The 4G's long audiobook fixes that 2.3 needs (the 4G's ticket 0071): only the version 1 mdhd. The chapter times
# and the 127-chapter caps are in 2.3's code, but 2.3 shows no MP4 book's chapters, so nothing they change can be
# seen; the AAC seek's two conversions are in a decoder overlay ticket 0179 did not find, and the cached read's
# end-of-file path was not found (docs/research/3g-core-address-map.md, "The core's fixes on 2.3").
AUDIOBOOK_FIXES = [
    # A version 1 mdhd: the MP4 parser's mdhd case refuses any version but 0, so the book does not open. Its branch
    # to the refusal at 0x12e634 now goes to ab_mdhd_version, which reads version 1 and refuses the rest.
    (0x12E5C8, "bdc142555128920a1210c16ea4c520cb1c3aa9b1bdea8c936777c90371ca4de1", [
        ("bne", "ab_mdhd_version"),
    ]),
]

BRANCH_OPCODES = {"b": 0xEA, "bl": 0xEB, "bne": 0x1A}


def fix_bytes(site, words, syms):
    out = b""
    for i, w in enumerate(words):
        if isinstance(w, tuple):
            mnemonic, target = w
            target = syms[target] if isinstance(target, str) else target
            w = (BRANCH_OPCODES[mnemonic] << 24) | (branch(site + 4 * i, target, False) & 0xFFFFFF)
        out += struct.pack("<I", w)
    return out
# --- end of the fixes ---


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

    # core.c and crash.c first, then every other C file in core/ in name order: each later API entry is a file.
    sources = [HERE / "core.c", HERE / "crash.c"]
    sources += sorted(p for p in HERE.glob("*.c") if p not in sources)
    objs = [out / f"{p.stem}.o" for p in sources]
    for src, obj in zip(sources, objs):
        run(["clang", *CFLAGS, "-I", SDK, f'-DRAINBOS_VERSION="{a.version}"', "-c", src, "-o", obj])
    run(["clang", "--target=arm-none-eabi", "-mcpu=arm7tdmi", "-marm", "-c", HERE / "crash.S", "-o", out / "crash_s.o"])
    run(["clang", "--target=arm-none-eabi", "-mcpu=arm7tdmi", "-marm", "-c", HERE / "hooks.S", "-o", out / "hooks.o"])
    elf = out / "core.elf"
    run(["ld.lld", "-T", HERE / "core.ld", "-L", SDK, "--gc-sections", "-Map", out / "core.map",
         "-e", "hook_boot", *(f"--undefined={stub}" for _, _, stub, _ in HOOKS),
         "-o", elf, out / "hooks.o", *objs, out / "crash_s.o"])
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
    for site, stock_sha256, words in SHUFFLE_FIXES + WAV_FIXES + AUDIOBOOK_FIXES:
        data = fix_bytes(site, words, syms)
        if stock is not None and hashlib.sha256(stock[site:site + len(data)]).hexdigest() != stock_sha256:
            sys.exit(f"the stock binary does not hold the code the fix at {site:#x} replaces")
        writes.append({"image": "osos", "offset": f"{site:#x}", "data": data.hex(), "expect_sha256": stock_sha256})

    patch = {
        "format": 1,
        "name": "RainbOS 3G core",
        "description": "Safe start on Menu and Select, heap report in RainbOS\\heap.txt, the extension loader, which "
                       "loads RainbOS\\ext\\*.rbx and logs to RainbOS\\load.txt, extension strings and menu items, "
                       "the crash screen, About's Version row reading "
                       f"\"RainbOS {a.version}\", two shuffle fixes, a WAV fix that plays each WAV track's last "
                       "slot, and books with a version 1 mdhd (tickets 0247 and 0248).",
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
