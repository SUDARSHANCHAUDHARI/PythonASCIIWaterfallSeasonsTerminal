# PythonASCIIWaterfallSeasonsTerminal Repository Instructions

## Scope

PythonASCIIWaterfallSeasonsTerminal is a single Python 3 script, `waterfall.py`, that draws a waterfall through the seasons in the terminal with 24-bit ANSI colour. It uses the standard library only and has no build step. Do not add third-party packages, a `requirements.txt`, a framework, a backend or analytics unless the project owner explicitly asks.

## Behavior contracts

- Standard library only. `termios` and `tty` are optional: without them (non-POSIX) the scene plays without keyboard or mouse controls.
- The simulation (from `TAU` down to `status_text`) is a line-for-line port of the `SIM-START` ... `SIM-END` block in the three.js page (`ThreeJSASCIIWaterfallSeasons/index.html`): same constants, same mulberry32 `Rng`, same `season_params`, `night_auto`, `layout`, spawn order and step order, so the same seed gives the same numbers in both (about 1e-13 apart). Keep the two in step.
- `season_params(t)` is a 48 s loop (`CYCLE`) through spring, summer, autumn and winter that wraps negative times. Names switch at 9, 21, 33 and 45 s; `N` jumps through `SEASON_MARKS` (9, 21, 33, 45, 57), the same marks as the page.
- Time modes are `auto`, `day` and `night` (`--time`, and `D` cycles them live). In `auto`, each 12 s season block starts by day, dusk from 6.5 s, night from 8 to 10.5 s, and dawn ends at the next mark.
- A left click is `poke`, a gust of wind: petals, leaves and snowflakes within `GUST_RADIUS` are blown sideways away from the click (the ones lying on the ground are lifted again), and butterflies and fireflies scatter for `SCARE_TIME`.
- The scene painting follows the page's fragment shader (same hash, noise, layout functions, layers and colours). `build()` works out everything static once per terminal size; `render()` only does the moving parts each frame, and `season_colours()` reuses the static colours while the season and light weights stay the same. Do not move static work back into the frame loop. The mist uses a 2-octave noise here instead of 4, and thin features (pines, trunk, limbs, bench posts) are widened to at least half a cell so they show on a coarse grid.
- The glyph comes from the brightest channel over the 17-glyph ramp ` .,:-~=+*vxo%#&W@`, and the colour is normalised the same way as the web ASCII pass.
- The scene is `WORLD_H` = 100 units tall and as wide as the terminal's shape allows; a terminal cell counts as twice as tall as it is wide.
- `--at T` builds the scene at T seconds (wrapped into the loop, with its warm-up) and prints one plain-text frame (no escape codes) plus the status line, sized to the terminal (`COLUMNS` and `LINES` win), and exits 0.
- The live view needs at least 40 × 16; below that it shows "Make the terminal at least 40x16." instead of drawing. A resize rebuilds the scene at the same time, so the season carries on; the rebuild time does not count as scene time.
- On every exit (`Q`, `Esc`, Ctrl+C or an error) the terminal is restored: input mode, mouse reporting off, cursor shown, alternate screen left.
- Change the look only when the project owner asks, one part at a time.

## Verification

Byte-compile the script and print snapshots before committing:

```sh
python3 -m py_compile waterfall.py
COLUMNS=100 LINES=34 python3 waterfall.py --at 1                 # exit 0: 33 scene rows of 100 characters, then "waterfall · spring · day · spray ..."
COLUMNS=100 LINES=34 python3 waterfall.py --at 42                # exit 0: winter night, "waterfall · winter · night · spray ... · snowflakes ..."
COLUMNS=100 LINES=34 python3 waterfall.py --at 37 --time night   # exit 0: winter, forced night
COLUMNS=30 LINES=10 python3 waterfall.py --at 1                  # exit 0: "Make the terminal at least 40x16."
```

`py_compile` writes `__pycache__/`, which Git ignores. If the simulation changes, make the same change in the three.js page and compare the two: build `make_sim(aspect, t0, mode)` here and `makeSim(aspect, t0, mode)` there at a few aspects, times and modes, step both 150 times at 1/30 s with pokes at steps 30, 60 and 90, and the season weights, layout, particles, flyers and emitted points must agree to about 1e-12.

A frame at 120 × 40 should render well under 100 ms. The live view, colours, keys and mouse only show in a real terminal, so ask the owner to run `python3 waterfall.py` and confirm. Do not use screenshots or recordings unless the project owner explicitly authorizes that exact action in the current request.

## Repository safety

- Use `SUDARSHANCHAUDHARI <sunny.sudarshan@gmail.com>` for Git operations.
- Stage files explicitly; do not use `git add .`.
- Never commit `.env*`, credentials, private keys, host-local state, or generated caches.
- This repository is **public**: the project owner approved public visibility on 2026-12-05. Everything committed here is world-readable, so never add anything that should not be.
- Do not add GitHub Actions workflows.
