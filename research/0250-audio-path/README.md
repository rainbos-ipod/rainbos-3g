# 0250: the 3G's audio path and the PP5002's headroom

The probe behind [the 3G's audio path](../../docs/research/3g-audio-path.md), after rainbos-4g's
`research/0048-audio-path/probe`. Nothing here holds Apple's bytes: it reads `Firmware-2.2.3` or a firmware area at
run time. Mono Audio's and Crossfeed's 3G suites in rainbos-extensions use it for their cost tests, found here or by
`RAINBOW_AUDIO_PROBE_3G`.

`probe/` boots rainbow-emu's 3G (pinned to rainbow-emu `fb36df5`) and drives it with steps: `wait:<ms>`,
`press:<button>`, `down:` and `up:<button>`, `turn:<steps>`, `turnq:<steps>` (queued, for a trace to follow),
`shot:<name>`, `peek:<addr>:<words>`, `trace:<addr>[,<addr>...]:<hits>[:<ms>]` (registers, 16 stack words and 32
bytes at the first stack word at each hit), `watch:<addr>:<hits>:<ms>`, `record`, `record-stop:<name>` and
`measure:<ms>:<label>`, which writes `<label>.busy.txt` (instructions each core retired, the busy fraction at one
instruction a cycle, the I2S frames played) and `<label>.pcs.csv` (a PC histogram per core).

```sh
export PATH=~/.rustup/toolchains/stable-aarch64-apple-darwin/bin:$PATH
(cd probe && cargo build --release)
P=probe/target/release/audio-probe-3g
S=~/ipod-research/3g/stock/Firmware-2.2.3
I=~/code/rainbos-4g/research/0048-audio-path/img   # ticket 0048's libraries: mp3, mp3-320, m4a, m4a-256, wav
# steady playback: Shuffle Songs, then 5 s counted from about 9 s after Play, at 24 MHz
$P run --firmware $S --disk $I/m4a-256.img --out runs/m4a-256 --do wait:4000 --do press:select --do turn:18 \
    --do press:select --do wait:8400 --do measure:5000:play
# 2.3's clock changes: the PLL path's stores and the 24 MHz path, with r4 the new rate in kHz at the exit
$P run --firmware $S --disk $I/mp3.img --out runs/clk --do wait:4000 --do press:select --do turn:18 \
    --do press:select --do trace:0x12f2f4:100:16000
# the DSP chain's stage site: the core, the slot (r7) and its bytes (r6)
$P run --firmware $S --disk $I/wav.img --out runs/dsp --do wait:4000 --do press:select --do turn:18 \
    --do press:select --do wait:1000 --do trace:0x11d278:4:3000
```

On the 3G's touch wheel 2.3 moves a row for every six steps and keeps the rest for the next turn, so a long turn
can come out a row long; `turn:18` from the top of the main menu reaches Shuffle Songs.
