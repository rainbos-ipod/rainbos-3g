#!/usr/bin/env python3
"""End-to-end check of the RainbOS 3G core and its extension loader in rainbow-emu.

    python3 core/test_e2e.py

Builds the core twice, once as a developer build and once with a release's version, and the hello extension, builds
firmware areas with core/area.py, and boots them in rainbow-emu --model 3g on 20-track testlib disks that hold
RainbOS/hello.txt. The runs:

- plain: no extensions. About reads "RainbOS 3G dev"; heap.txt and load.txt are written.
- ext: hello and copies the loader must refuse: a second hello, one marked API major 2, one marked with a newer
  minor, one cut short, and one expecting another instruction at its site. About reads Hello.
- held: Menu and Select held from reset on the ext disk: safe start loads nothing and About reads "RainbOS 3G safe".
- music: hello alone; Music ends with Hello, and choosing it runs hello's function through the core's global lookup.
- release: a core built with --version 0.1; About reads "RainbOS 3G 0.1".
- stock: Apple's firmware; About reads 2.3.
- firewire: the plain disk on FireWire power, where the core writes nothing.

Needs Apple's Firmware-2.2.3, which is not in this repository, and built copies of rainbow-emu and testlib.
paths.py finds them, through these variables:

    RAINBOW_STOCK      Firmware-2.2.3 (default ~/ipod-research/3g/stock/Firmware-2.2.3)
    RAINBOW_EMU        rainbow-emu (default ../rainbow-emu/target/release/rainbow-emu beside this repository)
    RAINBOS_TOOLS      rainbos-tools, which holds testlib (default ../rainbos-tools beside this repository)

Everything it writes goes under build/e2e.
"""

import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import unittest
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paths import BUILD_EXT, EMU, HELLO, REPO, SDK, STOCK, TESTLIB  # noqa: E402
from build import HOOKS  # noqa: E402
from build_ext import api_version  # noqa: E402

WORK = REPO / "build/e2e"
HELLO_TEXT = b"hello, player\n"
# 2.3 shows its first-boot Language menu about 1 s after reset. Choose English, then Settings, the main menu's third
# row (the wheel's first row takes eight of its steps and each after six), then About, and keep running through
# the first tick, which writes the logs.
ABOUT = ("wait 4s\npress select\nwait 1s\nturn 12\nwait 500ms\npress select\nwait 1s\npress select\nwait 1s\n"
         "screenshot about.png\nwait 9s\n")
# Menu and Select held from reset, let go once the Language menu shows: letting go of Select chooses English.
HELD = ("down menu\ndown select\nwait 2s\nup menu\nup select\nwait 2s\nturn 12\nwait 500ms\npress select\nwait 1s\n"
        "press select\nwait 1s\nscreenshot about.png\nwait 11s\n")
# Choose English, then Music, go past its eight rows to the end and choose the last.
MUSIC = ("wait 4s\npress select\nwait 1s\npress select\nwait 1s\nturn 60\nwait 500ms\nscreenshot music-end.png\n"
         "press select\nwait 1s\nwait 9s\n")
# The end of Music with hello: Albums, Songs, Genres, Composers, Audiobooks and Hello, Hello highlighted. The
# SHA-256 of the screen's 128 rows, recorded from a run whose screenshot was checked by eye.
MUSIC_END_SCREEN = "cfbd55f8414ec67324912c53d88b5aa858fe3977d913c3c2ae71da6d06390fff"
# The container: API major at 4 and minor at 6, the ID at 0x1c, hooks of 36 bytes from 0x30, each with its site's
# name, its address at +24 and its expected instruction at +28.
API_MAJOR_AT = 4
API_MINOR_AT = 6
ID_AT = 0x1C
HEADER = 0x30
FIRST_HOOK_ADDRESS_AT = HEADER + 24
FIRST_HOOK_EXPECT_AT = HEADER + 28
API = "{}\\.{}".format(*api_version(SDK))
HELLO_VERSION = re.escape(json.loads((HELLO / "extension.json").read_text())["version"])
# About's Version row, rows 93 to 107 of the screen left of the scroll bar: the SHA-256 of the pixels, each recorded
# from a run whose screenshot was checked by eye. 2.3's row is narrower than 3.1.1's, so "RainbOS 3G" and a version
# cut Apple's label to "Ver..."; stock reads "Version 2.3" and hello "Version Hello".
VERSION_ROWS = range(93, 108)
VERSION_COLUMNS = 150
VERSION_ROW = {
    "stock": "b57c0378599b7c9ca1c4e65a0136563c8ffce7821c4597b4bb5aa960446f8dad",    # Version 2.3
    "plain": "be2d25df78b9a98c232e598e3d02b450129f020fb84039e5295970e654a660e0",    # Ver... RainbOS 3G dev
    "release": "dc386fed3a3eec528ffd2bde62086bed6dcd04f25a06d4b3c3b82be3fa1fe4ce",  # Ver... RainbOS 3G 0.1
    "held": "58d2c9f3f759551129a585cfcaf97c5c1999cf1292300a3b79cffe6f63d6e4a7",     # Ve... RainbOS 3G safe
    "ext": "836ef77a5981e00afed41b9234a1e3182b66a97c38cc254e7aeaefa3ec513dc8",      # Version Hello
}
RELEASE_VERSION = "0.1"


def run(*cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"{' '.join(map(str, cmd))} failed:\n{r.stdout}{r.stderr}")
    return r.stdout


def png_pixels(png):
    """The rows of one of rainbow-emu's greyscale PNGs, one byte a pixel, 0 black."""
    at, idat, width, height = 8, b"", 0, 0
    while at < len(png):
        (n,) = struct.unpack_from(">I", png, at)
        kind, body = png[at + 4:at + 8], png[at + 8:at + 8 + n]
        if kind == b"IHDR":
            width, height = struct.unpack_from(">II", body)
        elif kind == b"IDAT":
            idat += body
        at += 12 + n
    raw = zlib.decompress(idat)
    return [raw[y * (width + 1) + 1:(y + 1) * (width + 1)] for y in range(height)]


def screen_rows(png, rows=range(128), columns=160):
    """The SHA-256 of some rows of one of rainbow-emu's PNGs, from the left edge."""
    pixels = png_pixels(png)
    return hashlib.sha256(b"".join(pixels[y][:columns] for y in rows)).hexdigest()


def version_row(png):
    return screen_rows(png, VERSION_ROWS, VERSION_COLUMNS)


def build_area(patch, out):
    run(sys.executable, HERE / "area.py", "--stock", STOCK, "--patch", patch, "--out", out)
    return out


def emulate(name, area, disk, script, power="battery"):
    """Boots area on disk with script; returns rainbow-emu's output and run.log, and leaves the disk it ends with in
    WORK/<name>.img and the screenshots in WORK/<name>/."""
    (WORK / f"{name}.txt").write_text(script)
    out = WORK / name
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    (WORK / f"{name}.img").unlink(missing_ok=True)
    r = subprocess.run([str(EMU), "--model", "3g", "--firmware", str(area), "--disk", str(disk), "--quiet",
                        "--power", power, "--script", str(WORK / f"{name}.txt"), "--out", str(out),
                        "--save-disk", str(WORK / f"{name}.img")], capture_output=True, text=True)
    log = out / "run.log"
    return r.stdout + r.stderr + (log.read_text() if log.exists() else "")


def cat(name, path):
    """A file from the disk a run ended with, or None."""
    r = subprocess.run([str(TESTLIB), "cat", str(WORK / f"{name}.img"), path], capture_output=True)
    return r.stdout.decode() if r.returncode == 0 else None


def disk(name, *files):
    """A 20-track testlib disk holding RainbOS/hello.txt and the extensions named, from WORK."""
    out = WORK / f"disk-{name}.img"
    run(TESTLIB, "--tracks", 20, "--add", f"RainbOS/hello.txt={WORK / 'hello.txt'}",
        *(a for f in files for a in ("--add", f"RainbOS/ext/{f}={WORK / f}")), "--out", out)
    return out


class CoreInEmulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, TESTLIB):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see the docstring")
        WORK.mkdir(parents=True, exist_ok=True)
        cls.build = run(sys.executable, HERE / "build.py", "--stock", STOCK, "--out", WORK / "core")
        run(sys.executable, HERE / "build.py", "--stock", STOCK, "--out", WORK / "core-again")
        run(sys.executable, HERE / "build.py", "--stock", STOCK, "--version", RELEASE_VERSION, "--out",
            WORK / "release-core")
        run(sys.executable, *BUILD_EXT, "--stock", STOCK, "--out", WORK, HELLO)
        run(sys.executable, *BUILD_EXT, "--stock", STOCK, "--out", WORK / "again", HELLO)
        area = build_area(WORK / "core/rainbos-core.json", WORK / "area.bin")
        release = build_area(WORK / "release-core/rainbos-core.json", WORK / "release-area.bin")

        hello = (WORK / "hello.rbx").read_bytes()
        cls.stock_site = struct.unpack_from("<I", hello, FIRST_HOOK_EXPECT_AT)[0]
        cls.hello_site = "{} at {:#x}".format(hello[HEADER:HEADER + 24].rstrip(b"\0").decode(),
                                              struct.unpack_from("<I", hello, FIRST_HOOK_ADDRESS_AT)[0])
        api2 = bytearray(hello)
        struct.pack_into("<H", api2, API_MAJOR_AT, 2)
        newer = bytearray(hello)
        struct.pack_into("<H", newer, API_MINOR_AT, api_version(SDK)[1] + 1)
        badsite = bytearray(hello)
        badsite[ID_AT:ID_AT + 20] = b"badsite".ljust(20, b"\0")
        struct.pack_into("<I", badsite, FIRST_HOOK_EXPECT_AT, cls.stock_site ^ 1)
        for name, data in {"hello2.rbx": hello, "api2.rbx": api2, "newer.rbx": newer, "badsite.rbx": badsite,
                           "cut.rbx": hello[:len(hello) // 2]}.items():
            (WORK / name).write_bytes(data)
        (WORK / "hello.txt").write_bytes(HELLO_TEXT)

        plain = disk("plain")
        ext = disk("ext", "api2.rbx", "badsite.rbx", "cut.rbx", "hello.rbx", "hello2.rbx", "newer.rbx")
        music = disk("music", "hello.rbx")
        stock = WORK / "stock.bin"
        stock.write_bytes(STOCK.read_bytes())
        runs = {
            "plain": (area, plain, ABOUT), "ext": (area, ext, ABOUT), "held": (area, ext, HELD),
            "music": (area, music, MUSIC), "release": (release, plain, ABOUT), "stock": (stock, plain, ABOUT),
            "firewire": (area, plain, ABOUT, "firewire"),
        }
        with ThreadPoolExecutor(4) as pool:
            cls.logs = dict(zip(runs, pool.map(lambda r: emulate(r, *runs[r]), runs)))

    def file(self, name, path):
        text = cat(name, path)
        self.assertIsNotNone(text, f"no {path} on the {name} disk\n{self.logs[name]}")
        return text

    def about(self, name):
        return version_row((WORK / name / "about.png").read_bytes())

    def test_all_runs_finish_their_scripts(self):
        for name, log in self.logs.items():
            self.assertIn("end of script", log, name)

    def test_the_core_and_hello_build_byte_for_byte_alike(self):
        for a, b in (("core/rainbos-core.json", "core-again/rainbos-core.json"), ("hello.rbx", "again/hello.rbx")):
            self.assertEqual((WORK / a).read_bytes(), (WORK / b).read_bytes(), a)

    def test_the_core_fits_below_apples_statics_and_grows_osos(self):
        self.assertRegex(self.build, r"core: \d+ bytes at 0x346370\.\.0x[0-9a-f]+, RAM to 0x3[45][0-9a-f]{4} of 0x360000")
        area = (WORK / "area.bin").read_bytes()
        osos_len, aupd_at = struct.unpack_from("<I", area, 0x4210)[0], struct.unpack_from("<I", area, 0x4234)[0]
        self.assertGreater(osos_len, 0x346368)
        self.assertEqual(aupd_at, 0x364400)

    def test_the_heap_report_names_the_3g_and_reads_hello_txt(self):
        report = self.file("plain", "RainbOS/heap.txt")
        self.assertTrue(report.startswith("RainbOS 3G core heap report, format 3\n"), report)
        self.assertIn("safe boot: not held (buttons 0x0, gpio a 0x3f, Menu+Select, read at parse)", report)
        self.assertIn("power: battery", report)
        self.assertIn('read RainbOS\\hello.txt: 14 bytes "hello, player."', report)
        samples = [line for line in report.splitlines() if line.startswith("event=")]
        self.assertEqual([s.split()[0] for s in samples[:3]], ["event=boot", "event=import", "event=tick"])
        for s in samples:
            fields = dict(f.split("=", 1) for f in s.split() if "=" in f)
            # The allocator's free and used bytes, as 2.3 keeps them, add up to the same heap at every sample.
            self.assertAlmostEqual(int(fields["free"]) + int(fields["used"]), 28_069_648, delta=8192)

    def test_the_loader_runs_and_logs_without_an_ext_folder(self):
        self.assertEqual(self.file("plain", "RainbOS/load.txt"),
                         f"RainbOS 3G loader, API {API.replace(chr(92), '')}\nno RainbOS\\ext folder (error 17)\n")

    def test_hello_loads_and_its_hook_shows_hello_on_the_about_screen(self):
        load = self.file("ext", "RainbOS/load.txt")
        self.assertRegex(load, rf"(?im)^load hello\.rbx version {HELLO_VERSION}: API {API}, 1 hook, \d+ bytes at 0x[0-9a-f]+$")
        self.assertIn(f"hook {self.hello_site}", load)
        self.assertIn("hello: Music ends with Hello", load)
        self.assertIn("hello: the About screen's version reads Hello", load)
        self.assertEqual(self.about("ext"), VERSION_ROW["ext"])

    def test_the_loader_refuses_bad_copies_with_their_reasons(self):
        load = self.file("ext", "RainbOS/load.txt")
        self.assertRegex(load, r"(?im)^refuse hello2\.rbx: duplicate: hello is loaded from hello\.rbx$")
        self.assertRegex(load, rf"(?im)^refuse api2\.rbx: api: built for API 2\.\d+, the core has {API}$")
        self.assertRegex(load, rf"(?im)^refuse newer\.rbx: api: built for API 1\.\d+, the core has {API}$")
        self.assertRegex(load, r"(?im)^refuse cut\.rbx: damaged: the file is shorter than its header says")
        self.assertRegex(load, rf"(?im)^refuse badsite\.rbx: differs: {self.hello_site} holds "
                               rf"{self.stock_site:#x}, not {self.stock_site ^ 1:#x}$")

    def test_menu_and_select_held_from_reset_start_safe(self):
        self.assertIn("safe boot: held (buttons 0x12, gpio a 0x2d, Menu+Select, read at parse)",
                      self.file("held", "RainbOS/heap.txt"))
        load = self.file("held", "RainbOS/load.txt")
        self.assertIn("safe boot: held, no extensions loaded", load)
        self.assertNotIn("load ", load)
        self.assertEqual(self.about("held"), VERSION_ROW["held"])

    def test_music_ends_with_hello_and_choosing_it_runs_hellos_function(self):
        load = self.file("music", "RainbOS/load.txt")
        self.assertIn("menu 0x25b9: 1 of 1 item added, 8 items", load)
        self.assertIn("hello: Hello chosen", load)
        self.assertEqual(screen_rows((WORK / "music/music-end.png").read_bytes()), MUSIC_END_SCREEN)

    def test_the_about_screen_shows_rainbos_3g_and_the_cores_version(self):
        self.assertEqual(self.about("stock"), VERSION_ROW["stock"])
        self.assertEqual(self.about("plain"), VERSION_ROW["plain"])
        self.assertEqual(self.about("release"), VERSION_ROW["release"])

    def test_nothing_is_written_on_firewire_power(self):
        self.assertIn("end of script", self.logs["firewire"])
        self.assertIsNone(cat("firewire", "RainbOS/heap.txt"))
        self.assertIsNone(cat("firewire", "RainbOS/load.txt"))


if __name__ == "__main__":
    unittest.main()
