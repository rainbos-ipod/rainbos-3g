"""Where the builds and tests find the shared tools, and where the tests find Apple's firmware, the emulator and
testlib. Each path can be overridden by its variable; Apple's firmware is never in this repository. rainbos-tools and
rainbow-emu are separate repositories, looked for beside this one.

Importing this puts rainbos-tools on sys.path, so core/build.py and the tests can import its modules: build_ext,
models and toolchain. RAINBOS_TOOLS names a checkout somewhere else."""

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SDK = REPO / "sdk"
# The shared tools, rainbos-tools, by default checked out beside this repository.
TOOLS = Path(os.environ.get("RAINBOS_TOOLS", REPO.parent / "rainbos-tools")).expanduser().resolve()
if not (TOOLS / "build_ext.py").is_file():
    sys.exit(f"{TOOLS} is not rainbos-tools: check out https://github.com/rainbos-ipod/rainbos-tools beside this "
             "repository, or name it with RAINBOS_TOOLS")
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
# This repository's model, by its id in rainbos-tools' models.py.
MODEL = "ipod-3g"
# The extension builder's command after the interpreter, building against this repository's sdk/:
# run(sys.executable, *BUILD_EXT, "--stock", STOCK, "--out", OUT, FOLDER).
BUILD_EXT = (TOOLS / "build_ext.py", "--model", MODEL, "--firmware", REPO)
HOME = Path.home()
STOCK = Path(os.environ.get("RAINBOW_STOCK", HOME / "ipod-research/3g/stock/Firmware-2.2.3"))
EMU = Path(os.environ.get("RAINBOW_EMU", REPO.parent / "rainbow-emu/target/release/rainbow-emu"))
TESTLIB = TOOLS / "testlib/target/release/testlib"
HELLO = REPO / "extensions/hello"
