# PythonASCIIWaterfallSeasonsTerminal

**Web version:** https://waterfall-three.sudarshantechlabs.com

![License: MIT](https://img.shields.io/badge/license-MIT-green) ![Python 3](https://img.shields.io/badge/python-3-blue) ![Terminal](https://img.shields.io/badge/platform-terminal-lightgrey)

> A waterfall between two rocky cliffs drawn in coloured ASCII letters, looping through spring, summer, autumn and winter, by day and by night, right in your terminal.

PythonASCIIWaterfallSeasonsTerminal is the terminal version of the ASCII waterfall. A tall waterfall pours between a warm, sunlit cliff and a shadowed purple-blue one into a misty plunge pool, and a stream winds down past a wooden bench. Pines stand on the cliff tops and a broad tree grows in the lower left. Petals and butterflies in spring, deep green in summer, falling leaves in autumn and snow and ice in winter; fireflies and a full moon at night. It is a single Python file with no dependencies, for anyone who wants a calm, changing landscape in a terminal window.

## Screenshots

![PythonASCIIWaterfallSeasonsTerminal screenshot 1](screenshots/screenshot-1.jpg)
![PythonASCIIWaterfallSeasonsTerminal screenshot 2](screenshots/screenshot-2.jpg)
![PythonASCIIWaterfallSeasonsTerminal screenshot 3](screenshots/screenshot-3.jpg)
![PythonASCIIWaterfallSeasonsTerminal screenshot 4](screenshots/screenshot-4.jpg)
![PythonASCIIWaterfallSeasonsTerminal screenshot 5](screenshots/screenshot-5.jpg)

## Overview

`waterfall.py` paints the same scene as its three.js twin, [ThreeJSASCIIWaterfallSeasons](https://github.com/SUDARSHANCHAUDHARI/ThreeJSASCIIWaterfallSeasons), one character per terminal cell, in 24-bit colour, with the glyph picked by brightness from the same 17-step ramp. The season timeline, day and night, the layout, the particles and the click gust are a line-for-line port of the page's simulation, so the same time gives the same numbers in both. Everything that does not move is worked out once per terminal size; each frame only mixes the season colours and adds the water, the mist, the sky and the particles.

## Features

- A 48-second loop (`CYCLE = 48`) through spring, summer, autumn and winter, with the same timeline as the three.js twin. Each season fades in over 2.5 s.
- Spring blossom, petals, flowers and six butterflies; a deep green summer; an orange and red autumn with falling leaves and leaves on the ground; a snow-covered winter with snowfall, snow heaps and ice creeping in from the water's edges.
- Day and night: in auto mode every season has a day and a night, with a full moon, twinkling stars, 40 fireflies in spring and summer nights and a waterfall that stays faintly lit.
- A waterfall that moves: streaks running down, foam at its foot, spray jumping out of the pool, a drifting mist cloud and rings across the pool.
- A mouse click blows a gust of wind: petals, leaves and snow nearby fly sideways away from it, and butterflies and fireflies scatter.
- A status line such as `waterfall · winter · night · spray 41 · snowflakes 320`.
- Follows the terminal size and rebuilds the scene on resize at the same moment in the loop, down to a 40 × 16 minimum.
- `N` jumps straight to the next season and `D` switches day, night and auto, so you do not have to wait out the loop.
- A snapshot mode (`--at`) that prints one plain-text frame and exits, with the size settable through `COLUMNS` and `LINES`.

## Usage

```sh
git clone https://github.com/SUDARSHANCHAUDHARI/PythonASCIIWaterfallSeasonsTerminal.git
cd PythonASCIIWaterfallSeasonsTerminal
python3 waterfall.py
```

The picture fills the terminal and follows it when you resize the window. Quit with `Q`, `Esc` or `Ctrl-C`; the terminal is restored on the way out. Tip: shrink the terminal font (`Cmd -`) for more detail.

## Keys

- Mouse click: a gust of wind at that spot
- `N` jump to the next season
- `D` day, night or auto
- `Space` pause and resume
- `R` restart the loop
- `Q` or `Esc` quit

## Options

- `--at T` prints one plain-text frame (no colour codes) at `T` seconds and exits. `T` wraps into the 48 s loop, so `--at -8` is the same as `--at 40`. Handy for a quick look or a test:

  ```sh
  python3 waterfall.py --at 42
  ```

- `--time {auto,day,night}` picks the light (default `auto`, where day and night alternate within every season).
- The frame size follows the terminal. Set `COLUMNS` and `LINES` to pick a size, for example `COLUMNS=100 LINES=34 python3 waterfall.py --at 42`. The smallest size is 40 × 16.

## Requirements

- Python 3, standard library only. Nothing to install.
- A terminal with truecolor (24-bit) support, such as iTerm2, Kitty, WezTerm or Windows Terminal.
- The keys and the mouse need a POSIX terminal (macOS or Linux). Elsewhere the animation runs without them.

## How It Works

- **Timeline.** `season_params(t)` turns the clock into four season weights that always add up to 1, plus slower weights for snow cover, ice and fallen leaves. Names switch at 9, 21, 33 and 45 s, and `N` jumps through the same marks as the three.js page's `seasonParams`.
- **Day and night.** In auto mode each 12 s season block starts by day, dusk begins at 6.5 s, night lasts from 8 to 10.5 s and dawn ends at the next mark. At night the colours turn dark blue; water and foam keep more light, snow a little, the land the least.
- **Static layers.** For each terminal size, `build()` works out once what every cell shows (sky, far ridge, cliffs, pines, banks, pool, stream or waterfall), the noise behind it, its four season colours, its snow and leaf thresholds, and the tree, crown and bench in front. The scene is 100 units tall and as wide as the terminal; terminal cells are about twice as tall as they are wide, and the scene is measured with that in mind, so it keeps its shape.
- **Each frame.** `render()` mixes the season colours (cached while the weights do not change), then adds the waterfall streaks, foam, pool rings, stream flow, sparkles, mist, clouds, stars and moon, and drops the particles into their cells. A frame at 120 × 40 takes about 7 to 13 ms.
- **Particles.** Spray, petals, leaves, snowflakes, butterflies and fireflies come from one seeded mulberry32 generator, ported bit for bit from the page, so a given time always gives the same frame.

## Tech Stack

- **Language**: Python 3, standard library only — no `pip install`, no `requirements.txt`
- **Rendering**: 24-bit ANSI escape codes, one character per terminal cell, chosen by brightness from ` .,:-~=+*vxo%#&W@`
- **Input**: `termios` and `tty` for cbreak-mode keys and SGR mouse reports, both optional — without them (Windows) the animation runs without keys
- **Maths**: hash, value noise and fbm ported from the three.js twin's shader; the simulation ported line for line
- **Build**: none

## License

MIT © 2026 Sudarshan Kishor Chaudhari (SudarshanTechLabs) — see [LICENSE](LICENSE).

---

## About

I'm Sudarshan Kishor Chaudhari, a Senior Quality Engineer, Test Automation specialist, and AI systems builder based in Bangkok, Thailand.

I have 13+ years of experience in software quality engineering, working across SaaS, fintech, gaming, web, mobile, cloud, and digital signage platforms. My background combines hands-on test automation with QA leadership, test strategy, CI/CD, release quality, production investigation, and cross-platform validation.

Alongside my professional QA career, I run [SudarshanTechLabs](https://sudarshantechlabs.com/), my independent engineering and product lab where I design, build, test, and ship software across Android, web, AI, cybersecurity, developer tooling, and cross-platform applications.

### What I work on

- ⚙️ **Quality Engineering & Test Automation** — Playwright, Selenium, Cypress, Appium, API testing, automation frameworks, end-to-end testing, CI/CD, release gates, GitHub Actions, risk-based testing, and production validation
- 🤖 **AI Systems & Automation** — AI agents, multi-agent orchestration, MCP servers, AI-assisted QA, prompt tooling, developer workflows, automation systems, and Claude Code plugins
- 📱 **Mobile & Cross-Platform Applications** — Android applications built with Kotlin and Jetpack Compose, Google Play releases, automated build and publishing pipelines, and cross-platform development spanning iOS, web, Windows, and macOS
- 🌐 **Web Applications & Platforms** — Full-stack applications using Next.js, TypeScript, Firebase, Cloudflare, REST APIs, and modern web infrastructure
- 🛠️ **Developer Tooling & CLI Engineering** — Rust, Python, TypeScript, CLI utilities, multi-repository tooling, build automation, release tooling, and engineering productivity systems
- 🛡️ **Cybersecurity & Observability** — Threat detection, log analysis, security auditing, vulnerability assessment, monitoring, and security-focused developer tools
- 📺 **Digital Signage & Device Platforms** — Content validation, playback testing, device compatibility, production investigation, monitoring, and QA across diverse hardware and operating-system environments

My work sits at the intersection of quality engineering, automation, AI, and software development. I approach products with a QA mindset from the beginning: understanding failure modes, designing for testability, automating repetitive work, and building release confidence into the engineering process.

Through SudarshanTechLabs, I also build products and tools from idea to production, covering architecture, development, testing, CI/CD, release automation, monitoring, and ongoing maintenance.

🌐 [sudarshantechlabs.com](https://sudarshantechlabs.com/) · 💼 [LinkedIn](https://linkedin.com/in/sudarshan-chaudhari) · 🐙 [GitHub](https://github.com/SUDARSHANCHAUDHARI) · ✉️ [sunny.sudarshan@gmail.com](mailto:sunny.sudarshan@gmail.com)
