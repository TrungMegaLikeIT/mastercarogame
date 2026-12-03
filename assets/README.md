# Caro / X-O — Free Texture Pack

A ready-to-use set of 2D textures for a Caro (five-in-a-row / tic-tac-toe) game.
Every source is **Creative Commons Zero (CC0)** — free for personal and commercial use,
no attribution required. **No paid assets were used.**

- `preview.png` — contact sheet of every texture
- `mockup.png` — example game screen built with this pack
- Full source / license / derivation details: `../report.md`

---

## Quick start

| Folder | Contents |
|---|---|
| `board/` | cells (empty / hover / win / last), board tile, 1920×1080 background, board panel |
| `pieces/` | X and O marks in red, blue and white (512×512, transparent) |
| `ui/` | labelled buttons (start, pause, settings, …), round icon buttons, sound / close icons |
| `panels/` | dialog, sidebar and banner panels |
| `fonts/` | Kenney Future + Kenney Future Narrow (CC0, can be shipped with the game) |

All PNGs have an alpha channel where relevant. Nothing is pre-multiplied or trimmed —
place them directly in your engine at their native size or scale down.

### Suggested sizes

| Asset | Native | Suggested display |
|---|---|---|
| `board/cell_*.png` | 256×256 | 96–160 px per cell |
| `pieces/x_*.png`, `pieces/o_*.png` | 512×512 | ~70 % of the cell |
| `ui/btn_*.png` | 340×96 | 240–340 px wide |
| `ui/btn_icon_*.png` | 128×128 | 64–96 px |
| `panels/dialog.png` | 720×520 | 9-slice or scale to fit |
| `board/board_bg.png` | 1920×1080 | full screen (cover) |

### Overlaying pieces

Pieces are drawn with padding, so you can simply centre a 512×512 piece on a 256×256
cell after scaling it to the cell size — no manual offset needed.

### Buttons

Buttons are flat images with the label already baked in. If you need runtime text,
use `ui/btn_settings.png` as a blank frame or slice the original Kenney
`button_rectangle_depth_gradient.png` (see `report.md`).

---

## Naming

```
board/cell_empty.png     board/cell_hover.png    board/cell_win.png    board/cell_last.png
board/board_tile.png     board/board_panel.png   board/board_bg.png
pieces/{x,o}_{red,blue,white}.png
ui/btn_{start,pause,resume,settings,restart,home,undo,hint,quit,cancel,ok}.png
ui/btn_icon_{play,pause}.png   ui/icon_{sound_on,sound_off,close}.png
ui/small_icon_{cross,circle,checkmark,square}.png
panels/{dialog,sidebar,banner}.png
```

---

## Credits

- **Kenney** — [Board Game Pack v2](https://kenney.nl/assets/boardgame-pack) and
  [UI Pack 2.0](https://kenney.nl/assets/ui-pack), both CC0 1.0.
  Credit is optional but appreciated: <https://www.kenney.nl>
- Everything else (cells, X/O marks, panels, background, sound/close icons) was drawn
  procedurally for this pack and is released as **CC0 / public domain**.

License texts are included next to this file:
`LICENSE-Kenney-BoardGame-Pack.txt`, `LICENSE-Kenney-UI-Pack.txt`.
