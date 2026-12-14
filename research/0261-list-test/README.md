# 0261 list test

The extension behind `core/test_lists.py` (ticket 0261): "List Test" in Music after Audiobooks, a six-row list whose
last row opens a two-row list and whose other rows toggle a mark with `redraw_row`, and an option on every held row
of a music list, which opens the two-row list and logs the row it was held on. It keeps what happens in
`RainbOS\listtest.txt`, written whole after each event.

```sh
python3 ../rainbos-tools/build_ext.py --model ipod-3g --firmware . --stock <Firmware-2.2.3> --out build research/0261-list-test
```
