#!/usr/bin/env python3
"""The 4G core's fixes of Apple's bugs on the 3G, in rainbow-emu (ticket 0248).

    python3 core/test_fixes.py

Builds the core and firmware areas with core/area.py, and boots stock 2.3 and 2.3 with the core in rainbow-emu
--model 3g on testlib disks. Each fix is shown failing on stock and working with the core:

- Shuffle Bug 2, a seed that stops the generator: Shuffle Songs on 40 songs, the seed forced to 0. Stock plays the
  songs with every album whole, unshuffled; the core shuffles them.
- Shuffle Bug 3, the inner album shuffle's index: Shuffle set to Albums on 40 songs in four albums, with the hidden
  mode that also shuffles each album's songs switched on and a good seed. Stock moves songs between albums; the core
  keeps every album whole and shuffles its songs, which Albums alone plays in order.
- The WAV early stop: the first of three 1-second WAV tones from Songs, recorded at the I2S output. Stock stops each
  track 1,152 frames short; the core plays those frames too.
- A version 1 mdhd: the 4 h 44.1 kHz stereo book whose mdhd is version 1. Stock refuses it and goes back to the main
  menu; the core plays it and shows its length.

Two test patches switch on what stock 2.3 cannot reach from its menus. Both are applied to stock and to the core
alike, and neither touches a byte the core writes: `seed` makes the seed 0xa06cc return a fixed value in place of
the word it reads at 0xcf005020 (rainbow-emu reads it as 0, a real PP5002 is not known), and `mix` makes the start of
a shuffled play list read the Albums byte, settings + 0x92, where it reads the hidden mode's + 0x93, as Album Mix
would. The shuffle runs read the play order off Now Playing: paused, Next steps through the list, and each screen's
title and album rows are compared by hash.

Needs what test_e2e.py needs. Everything it writes goes under build/fixes.
"""

import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paths import EMU, REPO, STOCK, TESTLIB  # noqa: E402
from build import STOCK_IMAGE_AT, STOCK_IMAGE_LEN  # noqa: E402
from test_e2e import png_pixels, run  # noqa: E402

WORK = REPO / "build/fixes"
TRACKS = 40
# The four albums testlib makes of 40 songs hold 8, 10, 10 and 12.
ALBUMS = 4
# Now Playing's rows, from the top: the title and the album, each 16 pixels high with a margin.
TITLE_ROWS = range(34, 53)
ALBUM_ROWS = range(70, 88)

# Choose English on the first-boot Language menu.
ENGLISH = "wait 4s\npress select\nwait 1s\n"
# The main menu's fourth row, Shuffle Songs.
SHUFFLE_SONGS = ENGLISH + "turn 16\nwait 500ms\n"
# Settings > Shuffle to Albums (Off, Songs, Albums), back to the main menu, and down one row to Shuffle Songs.
ALBUMS_THEN_SHUFFLE = (ENGLISH + "turn 12\nwait 500ms\npress select\nwait 1s\nturn 14\nwait 500ms\n"
                       "press select\nwait 500ms\npress select\nwait 500ms\npress menu\nwait 1s\nturn 8\nwait 500ms\n")
# Start the list, pause at once, and step through it with Next, a screen at each track.
STEP_THROUGH = ("press select\nwait 300ms\npress play\nwait 1s\nscreenshot n00.png\n"
                + "".join(f"press next\nwait 700ms\nscreenshot n{i:02}.png\n" for i in range(1, TRACKS)))
# Music > Songs, the fourth row, and play the first song; the three 1-second tones play in 6 s.
WAV = (ENGLISH + "press select\nwait 1s\nturn 16\nwait 500ms\npress select\nwait 1s\nrecord tone.wav\n"
       "press select\nwait 6s\nrecord-stop\n")
TONE_FRAMES = 44_100
SLOT_FRAMES = 1_152
# Music > Audiobooks, the seventh and last row, then the last book, "4 h 44.1 kHz stereo, mdhd v1", and its screen
# 6 s after Select.
V1_BOOK = (ENGLISH + "press select\nwait 1s\nturn 60\nwait 500ms\npress select\nwait 1s\nturn 200\nwait 500ms\n"
           "press select\nwait 6s\nscreenshot a.png\n")
V1_BOOK_SECONDS = 4 * 3600

# Now Playing's time row: the elapsed time left of TIME_SPLIT_X, the remaining time right of it. Each glyph is told
# by the SHA-256 of its columns, recorded from screens of 2.3 checked by eye.
TIME_ROWS = range(108, 122)
TIME_SPLIT_X = 84
GLYPHS = {
    "e1dd9bd0c563": "0", "27fa184e4e9d": "1", "9c1a6b30e5dc": "2", "988811cee54e": "3", "5050c309f620": "4",
    "0288bc776cf7": "5", "e17e2017f770": "6", "c364562c9855": "7", "9b03bf4d7a53": "8", "ddb64a45dce7": "9",
    "4f53eae2b34d": ":", "568aca716154": "-",
}

# The test patches: image offset, the stock word there and the word written. 0xa06d4 is the seed's
# `ldr r0, [r0, #0x20]`; 0xe121c is `ldrb r3, [r0, #0x93]` where 2.3 starts a shuffled play list.
SEED_AT, SEED_STOCK = 0xA06D4, 0xE5900020
MIX_AT, MIX_STOCK, MIX = 0xE121C, 0xE5D03093, 0xE5D03092
MOV_R0_0 = 0xE3A00000
MOV_R0_0X5A000000 = 0xE3A0045A


def test_patch(name, words):
    """A patch file for core/area.py with each (offset, stock word, new word), checked against the stock image."""
    stock = STOCK.read_bytes()
    image = stock[STOCK_IMAGE_AT:STOCK_IMAGE_AT + STOCK_IMAGE_LEN]
    writes = []
    for offset, old, new in words:
        if struct.unpack_from("<I", image, offset)[0] != old:
            raise AssertionError(f"the stock image does not hold {old:#010x} at {offset:#x}")
        writes.append({"image": "osos", "offset": f"{offset:#x}", "data": struct.pack("<I", new).hex(),
                       "expect_sha256": hashlib.sha256(struct.pack("<I", old)).hexdigest()})
    path = WORK / f"{name}.json"
    path.write_text(json.dumps({"format": 1, "name": f"test patch: {name}",
                                "stock_sha256": hashlib.sha256(stock).hexdigest(), "writes": writes}))
    return path


def area(name, *patches):
    out = WORK / f"{name}.bin"
    run(sys.executable, HERE / "area.py", "--stock", STOCK, *(a for p in patches for a in ("--patch", p)),
        "--out", out)
    return out


def emulate(name, firmware, disk, script):
    out = WORK / name
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    (out / "script.txt").write_text(script)
    r = subprocess.run([str(EMU), "--model", "3g", "--firmware", str(firmware), "--disk", str(disk), "--quiet",
                        "--script", str(out / "script.txt"), "--out", str(out)], capture_output=True, text=True)
    log = (out / "run.log").read_text() if (out / "run.log").exists() else ""
    if "end of script" not in log:
        raise AssertionError(f"{name} did not finish its script:\n{r.stdout}{r.stderr}{log[-2000:]}")
    return out


def rows_hash(pixels, rows):
    return hashlib.sha256(b"".join(pixels[y][:160] for y in rows)).hexdigest()


def play_order(out):
    """The (title, album) row hashes of each Now Playing screen a STEP_THROUGH run saved, in order."""
    order = []
    for i in range(TRACKS):
        pixels = png_pixels((out / f"n{i:02}.png").read_bytes())
        order.append((rows_hash(pixels, TITLE_ROWS), rows_hash(pixels, ALBUM_ROWS)))
    return order


def album_runs(order):
    """How many runs of the same album the play order makes: 4 when every album plays whole."""
    albums = [album for _, album in order]
    return 1 + sum(1 for a, b in zip(albums, albums[1:]) if a != b)


def tone_runs(wav):
    """The lengths in frames of the stretches of sound in a 16-bit stereo recording, split at 64 silent frames, and
    their frames."""
    data = wav.read_bytes()
    at = 12
    while data[at:at + 4] != b"data":
        at += 8 + struct.unpack_from("<I", data, at + 4)[0]
    n = struct.unpack_from("<I", data, at + 4)[0] // 4
    frames = struct.unpack_from(f"<{n}I", data, at + 8)
    runs, start, gap = [], None, 0
    for i, f in enumerate(frames + (0,) * 64):
        if f:
            if start is None:
                start = i
            gap = 0
        elif start is not None:
            gap += 1
            if gap == 64:
                runs.append(frames[start:i - 63])
                start = None
    return runs


def seconds(text):
    if not text or not all(part.isdigit() for part in text.lstrip("-").split(":")):
        return None
    total = 0
    for part in text.lstrip("-").split(":"):
        total = total * 60 + int(part)
    return -total if text.startswith("-") else total


def now_playing_times(png):
    """Now Playing's elapsed and remaining time in seconds, read off a screenshot, or None where the screen shows no
    time there."""
    pixels = png_pixels(png.read_bytes())
    cols = ["".join("1" if pixels[y][x] < 128 else "0" for y in TIME_ROWS) for x in range(160)]
    left, right, cur, start = "", "", [], 0
    for x, col in enumerate(cols + ["0" * len(TIME_ROWS)]):
        if "1" in col:
            if not cur:
                start = x
            cur.append(col)
        elif cur:
            ch = GLYPHS.get(hashlib.sha256("/".join(cur).encode()).hexdigest()[:12], "?")
            if start < TIME_SPLIT_X:
                left += ch
            else:
                right += ch
            cur = []
    return seconds(left), seconds(right)


class FixesInEmulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for p in (STOCK, EMU, TESTLIB):
            if not p.exists():
                raise unittest.SkipTest(f"{p} is missing; see test_e2e.py's docstring")
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True)
        run(sys.executable, HERE / "build.py", "--stock", STOCK, "--out", WORK / "core")
        core = WORK / "core/rainbos-core.json"
        seed = test_patch("seed", [(SEED_AT, SEED_STOCK, MOV_R0_0)])
        good_seed = test_patch("good-seed", [(SEED_AT, SEED_STOCK, MOV_R0_0X5A000000)])
        mix = test_patch("mix", [(SEED_AT, SEED_STOCK, MOV_R0_0X5A000000), (MIX_AT, MIX_STOCK, MIX)])
        firmware = {
            "stock": area("stock"), "core": area("core", core),
            "stock-seed": area("stock-seed", seed), "core-seed": area("core-seed", core, seed),
            "stock-mix": area("stock-mix", mix), "core-mix": area("core-mix", core, mix),
            "core-albums": area("core-albums", core, good_seed),
        }
        disks = {"songs": WORK / "songs.img", "tones": WORK / "tones.img", "books": WORK / "books.img"}
        run(TESTLIB, "--tracks", TRACKS, "--audio", "--out", disks["songs"])
        run(TESTLIB, "--tracks", 3, "--tone", 441, "--out", disks["tones"])
        run(TESTLIB, "--tracks", 10, "--audio", "--audiobooks", "--out", disks["books"])

        jobs = {}
        for fw in ("stock", "core"):
            jobs[f"{fw}-seed"] = (f"{fw}-seed", "songs", SHUFFLE_SONGS + STEP_THROUGH)
            jobs[f"{fw}-mix"] = (f"{fw}-mix", "songs", ALBUMS_THEN_SHUFFLE + STEP_THROUGH)
            jobs[f"{fw}-wav"] = (fw, "tones", WAV)
            jobs[f"{fw}-v1"] = (fw, "books", V1_BOOK)
        jobs["core-albums"] = ("core-albums", "songs", ALBUMS_THEN_SHUFFLE + STEP_THROUGH)
        with ThreadPoolExecutor(min(len(jobs), os.cpu_count() or 1)) as pool:
            outs = pool.map(lambda item: (item[0], emulate(item[0], firmware[item[1][0]], disks[item[1][1]],
                                                           item[1][2])), jobs.items())
            cls.out = dict(outs)

    def test_stock_shuffle_songs_with_a_seed_of_0_plays_every_album_whole(self):
        # Bug 2: every index is one past the end, so the swaps only rotate the list.
        self.assertLessEqual(album_runs(play_order(self.out["stock-seed"])), ALBUMS)

    def test_the_core_shuffles_songs_with_a_seed_of_0(self):
        order = play_order(self.out["core-seed"])
        self.assertEqual(len({title for title, _ in order}), TRACKS)
        self.assertGreater(album_runs(order), 3 * ALBUMS)

    def test_stock_album_shuffle_moves_songs_between_albums(self):
        # Bug 3: each song's swap partner is picked from the start of the whole list.
        self.assertGreater(album_runs(play_order(self.out["stock-mix"])), ALBUMS)

    def test_the_core_keeps_every_album_whole_and_plays_every_song(self):
        order = play_order(self.out["core-mix"])
        self.assertEqual(len({title for title, _ in order}), TRACKS)
        self.assertEqual(album_runs(order), ALBUMS)
        # The hidden mode still shuffles each album's songs: the albums hold the same songs as with Shuffle set to
        # Albums alone, in another order.
        albums = play_order(self.out["core-albums"])
        self.assertEqual(album_runs(albums), ALBUMS)
        self.assertEqual(sorted(order), sorted(albums))
        self.assertNotEqual(order, albums)

    def test_the_core_plays_each_wav_track_to_its_end(self):
        stock = tone_runs(self.out["stock-wav"] / "tone.wav")
        core = tone_runs(self.out["core-wav"] / "tone.wav")
        self.assertEqual(len(stock), 3)
        self.assertEqual(len(core), 3)
        for s, c in zip(stock, core):
            # The sine starts at 0, so the first of the track's 44,100 frames is silent.
            self.assertEqual(len(s), TONE_FRAMES - 1 - SLOT_FRAMES)
            self.assertEqual(len(c), TONE_FRAMES - 1)
            self.assertEqual(c[:len(s)], s)

    def test_stock_refuses_a_book_with_a_version_1_mdhd(self):
        self.assertEqual(now_playing_times(self.out["stock-v1"] / "a.png"), (None, None))

    def test_the_core_plays_a_book_with_a_version_1_mdhd_and_shows_its_length(self):
        elapsed, remaining = now_playing_times(self.out["core-v1"] / "a.png")
        self.assertIn(elapsed, range(1, 7))
        self.assertAlmostEqual(elapsed - remaining, V1_BOOK_SECONDS, delta=1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
