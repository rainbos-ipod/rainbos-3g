#!/usr/bin/env python3
"""Lists and Options from an extension, in rainbow-emu --model 3g (ticket 0261).

    python3 core/test_lists.py

Builds the core and research/0261-list-test, which adds "List Test" to Music after Audiobooks: a six-row list whose
last row opens a two-row list and whose other rows toggle a mark with redraw_row; and an option on every held row of
a music list, which opens the two-row list. The extension keeps what happens in RainbOS/listtest.txt. On testlib's
20-track disk:

- lists: opens List Test, marks row 0, goes to the last row and opens the inner list, whose choice closes it with
  close_list, back to the outer list with its last row still highlighted; opens the inner list again and goes back
  with Menu; Menu back to Music; then opens Artists, whose screen the outer list used, with Apple's own rows.
- options: holds Select on an album of Albums, where Apple passes the chosen album as row -1: Options opens with the
  option; it opens the inner list over Options; Menu goes back to Options and then to Albums with the album still
  highlighted. Then holds Select on the third song of Songs, row 2, chooses the option, and Menu goes back through
  Options to the song.
- hold, and stock-hold: with the core and no extension, and on stock 2.3, holding Select on a song adds it to
  On-The-Go as stock does, and the screens on the way to On-The-Go's song match. stock-artists opens Artists on
  stock, for lists' last screen.

Needs what test_e2e.py needs. Everything it writes goes under build/lists.
"""

import shutil
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paths import BUILD_EXT, EMU, REPO, STOCK, TESTLIB  # noqa: E402
from test_e2e import build_area, png_pixels, run, screen_rows  # noqa: E402

WORK = REPO / "build/lists"
EXTENSION = REPO / "research/0261-list-test"

OPEN = "press select\nwait 1500ms\n"
BACK = "press menu\nwait 1500ms\n"
HOLD = "hold select 1500ms\nwait 1500ms\n"


def rows(n):
    """Moves the highlight n rows, a turn of six positions a row, slowly enough that 2.3 does not speed the wheel up."""
    return f"turn {6 if n > 0 else -6} 1 30ms\nwait 700ms\n" * abs(n)


def rows_after_menu(n):
    """Moves the highlight n rows on the list Menu went back to. 2.3 does not move for the first turn after Menu and
    moves two rows for the second (E), so two or more turns move as many rows, and one row is two and one back."""
    return rows(n) if abs(n) > 1 else rows(2 * n) + rows(-n)


def shot(name):
    return f"screenshot {name}.png\n"


# Choose English, then Music, whose Playlists is highlighted.
BOOT = "wait 4s\npress select\nwait 1s\n" + OPEN
LISTS = (BOOT + rows(7) + shot("music") + OPEN + shot("outer") + OPEN + shot("marked") + rows(5) + shot("last")
         + OPEN + shot("inner") + OPEN + shot("closed") + OPEN + shot("inner2") + BACK + shot("back")
         + BACK + shot("music2") + rows_after_menu(-6) + OPEN + shot("artists"))
OPTIONS = (BOOT + rows(2) + OPEN + rows(1) + shot("albums") + HOLD + shot("options") + OPEN + shot("optinner")
           + BACK + shot("options2") + BACK + shot("albums2") + BACK + rows_after_menu(1) + OPEN + rows(2)
           + shot("songs") + HOLD + shot("options3") + OPEN + BACK + BACK + shot("songs2"))
# Songs, the third song; hold Select; then Playlists, On-The-Go and its song.
HOLD_RUN = (BOOT + rows(3) + OPEN + rows(2) + shot("songs") + HOLD + shot("held") + BACK + rows_after_menu(-3) + OPEN
            + shot("playlists") + rows(1) + OPEN + shot("otg"))
ARTISTS = BOOT + rows(1) + OPEN + shot("artists")
RUNS = {
    "lists": ("lists", LISTS),
    "options": ("lists", OPTIONS),
    "hold": ("plain", HOLD_RUN),
    "stock-hold": ("plain", HOLD_RUN),
    "stock-artists": ("plain", ARTISTS),
}
# What the extension writes, in order, in the lists and options runs.
LISTS_TRAIL = ("listtest: opened\nlisttest: marked 0\nlisttest: inner opened\nlisttest: inner chose 0\n"
               "listtest: inner closed\nlisttest: inner opened\nlisttest: inner closed\nlisttest: outer closed\n")
OPTIONS_TRAIL = ("listtest: option on row -1\nlisttest: inner closed\nlisttest: option on row 2\n"
                 "listtest: inner closed\n")
# A list row is 18 pixels high under a title of 20; the highlighted row is black at the left edge.
ROW_TOP, ROW_HEIGHT = 20, 18


def highlighted(png):
    """The highlighted row of a list screen, or None."""
    pixels = png_pixels(png.read_bytes())
    dark = [y for y in range(ROW_TOP, len(pixels)) if pixels[y][1] < 100]
    return (dark[0] - ROW_TOP) // ROW_HEIGHT if dark else None


class ListsInEmulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, TESTLIB):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see test_e2e.py's docstring")
        WORK.mkdir(parents=True, exist_ok=True)
        run(sys.executable, HERE / "build.py", "--stock", STOCK, "--out", WORK / "core")
        run(sys.executable, *BUILD_EXT, "--stock", STOCK, "--out", WORK, EXTENSION)
        area = build_area(WORK / "core/rainbos-core.json", WORK / "area.bin")
        run(TESTLIB, "--tracks", 20, "--add", f"RainbOS/ext/listtest.rbx={WORK / 'listtest.rbx'}",
            "--out", WORK / "disk-lists.img")
        run(TESTLIB, "--tracks", 20, "--out", WORK / "disk-plain.img")
        procs = {}
        for name, (disk, script) in RUNS.items():
            (WORK / f"{name}.txt").write_text(script)
            out = WORK / name
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir()
            (WORK / f"{name}.img").unlink(missing_ok=True)
            firmware = STOCK if name.startswith("stock") else area
            procs[name] = subprocess.Popen(
                [str(EMU), "--model", "3g", "--firmware", str(firmware), "--disk", str(WORK / f"disk-{disk}.img"),
                 "--quiet", "--script", str(WORK / f"{name}.txt"), "--out", str(out),
                 "--save-disk", str(WORK / f"{name}.img")],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        cls.logs, cls.trails = {}, {}
        for name, p in procs.items():
            output = p.communicate()[0]
            log = WORK / name / "run.log"
            cls.logs[name] = output + (log.read_text() if log.exists() else "")
            r = subprocess.run([str(TESTLIB), "cat", str(WORK / f"{name}.img"), "RainbOS/listtest.txt"],
                               capture_output=True, text=True)
            cls.trails[name] = r.stdout if r.returncode == 0 else None
            (WORK / f"{name}.img").unlink(missing_ok=True)

    def png(self, run_name, name):
        return WORK / run_name / f"{name}.png"

    def same(self, a, b):
        return screen_rows(a.read_bytes()) == screen_rows(b.read_bytes())

    def test_all_runs_finish_their_scripts(self):
        for name, log in self.logs.items():
            self.assertIn("end of script", log, name)

    def test_the_extension_does_everything_in_order(self):
        self.assertEqual(self.trails["lists"], LISTS_TRAIL)
        self.assertEqual(self.trails["options"], OPTIONS_TRAIL)

    def test_a_list_opens_from_its_menu_item_and_redraws_a_row(self):
        png = lambda name: self.png("lists", name)  # noqa: E731
        self.assertEqual(highlighted(png("music")), 5)
        self.assertFalse(self.same(png("music"), png("outer")))
        self.assertEqual(highlighted(png("outer")), 0)
        self.assertFalse(self.same(png("outer"), png("marked")))
        self.assertEqual(highlighted(png("marked")), 0)

    def test_a_list_over_a_list_goes_back_to_it_with_its_highlight(self):
        png = lambda name: self.png("lists", name)  # noqa: E731
        self.assertEqual(highlighted(png("last")), 5)
        self.assertEqual(highlighted(png("inner")), 0)
        self.assertFalse(self.same(png("last"), png("inner")))
        self.assertTrue(self.same(png("inner"), png("inner2")))
        # close_list and Menu both give the outer list back as it was.
        self.assertTrue(self.same(png("last"), png("closed")))
        self.assertTrue(self.same(png("last"), png("back")))
        self.assertTrue(self.same(png("music"), png("music2")))

    def test_apple_s_lists_keep_their_rows_after_an_extension_s(self):
        self.assertTrue(self.same(self.png("lists", "artists"), self.png("stock-artists", "artists")))

    def test_holding_select_opens_options_and_menu_comes_back_through_it(self):
        png = lambda name: self.png("options", name)  # noqa: E731
        self.assertEqual(highlighted(png("albums")), 1)
        self.assertEqual(highlighted(png("options")), 0)
        self.assertFalse(self.same(png("albums"), png("options")))
        self.assertTrue(self.same(png("optinner"), self.png("lists", "inner")))
        self.assertTrue(self.same(png("options"), png("options2")))
        self.assertTrue(self.same(png("albums"), png("albums2")))
        self.assertEqual(highlighted(png("songs")), 2)
        self.assertTrue(self.same(png("options3"), png("options")))
        self.assertTrue(self.same(png("songs"), png("songs2")))

    def test_with_no_option_holding_select_adds_to_on_the_go_as_on_stock(self):
        for name in ("songs", "held", "playlists", "otg"):
            with self.subTest(name):
                self.assertTrue(self.same(self.png("hold", name), self.png("stock-hold", name)))
        self.assertFalse(self.same(self.png("hold", "playlists"), self.png("hold", "otg")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
