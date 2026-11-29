# screen-pilot — a low-latency vision bot for a real-time mobile mini-game

A Python project that plays a fast, order-fulfilment style mobile mini-game (2-minute rounds, several recipes, random customer orders)
by **looking at the screen and acting like a human with a mouse** — no game internals, no memory reading, no network traffic.
It is a computer-vision + real-time scheduling exercise: see the orders, start the right production steps immediately,
deliver the finished items to the right customer, and recover when something does not go as planned.

> Status: working prototype. A full round runs unattended, including starting the next round. Built as a personal engineering project.
> Not affiliated with any game publisher. See [Responsible use](#responsible-use).

## Highlights
- **~60 ms perception loop**: screen capture with `mss`, order icons found by OpenCV template matching.
- **Acts through the mirroring window** (real mouse clicks/drags via Win32 `SendInput`-style calls) instead of `adb input` — that single
  change removed seconds of latency per action and multiplied the score several times over.
- **Reactive scheduler, not a script**: order icons on screen are the single source of truth. A job is created when an icon appears,
  retried until the icon disappears, and dropped when it is served — no fragile fixed timers.
- **Idle-time pre-production** of slow, multi-step items so bursts of orders can be answered instantly.
- **Self-calibration**: finds the mirror window, strips letter-boxing and verifies the mapping against a known UI element.
- **Observability built in**: every round writes an action log, JSON event list, a screen recording, an annotated video
  (what the bot saw / clicked) and a `summary.json` — problems can be diagnosed from evidence instead of guesswork.
- **Safe to stop**: global ESC (polled inside every click/drag step), automatic detection of round end.

## Architecture
```mermaid
flowchart LR
  A[Phone] -- mirror --> B[scrcpy window]
  B -- mss capture 1280x576 --> C[Perception<br/>template matching]
  C -- orders: item + x --> D[Scheduler<br/>jobs, retry, debounce, pre-make]
  D -- click/drag --> E[Win32 mouse on the window]
  E --> B
  D --> F[(runs/ logs + videos)]
  C --> G[Screen state<br/>menu / countdown / playing / result]
  G --> D
```
| Part | What it does |
|---|---|
| Perception | multi-template matching on the order band, global best-score assignment (one icon = one item), 2-frame debounce |
| Screen state | clock template + **brightness check** (normalised template matching is brightness-invariant, so a dimmed result popup is detected separately) |
| Scheduler | per-item jobs, first attempt after an estimated production time, then retries (rotating over candidate locations), surplus-job removal when orders vanish |
| Actuation | cursor warp + mouse down/up, interpolated drags, ESC poll between steps |
| Round control | asks for N rounds, presses start, waits out the start countdown, dismisses the result screen, repeats |

More detail and the design lessons: [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md).

## Engineering lessons (short)
1. Measure latency before optimising logic: `adb screencap` + `adb input` made the bot 3–5× worse than a human regardless of how clever the logic was.
2. Prefer *state observed on screen* over *timers*: retries are cheap, wrong timers are expensive.
3. Coordinates recorded from human clicks are biased; read them from real frames and verify with an overlay.
4. Normalised correlation hides brightness changes — add an explicit check where dimming carries meaning.
5. Log so the user can say "run `20261129_204526` was wrong" and the cause is visible in the artefacts.

## Setup (Windows)
```bash
git clone https://github.com/borncode-app/screen-pilot.git
cd screen-pilot
pip install -r requirements.txt
```
1. Mirror your phone with [scrcpy](https://github.com/Genymobile/scrcpy) (or any GUI wrapper) and keep the window visible.
2. Tell the bot the window title: `SCREEN_PILOT_WINDOW=<title substring>` or `config.local.json` → `{"window_title": "..."}`.
3. Calibrate: `python bot.py calib` (auto) — or `python bot.py calib manual` and click the two corners of the picture.
4. **Create your own template images** (they are intentionally not in this repo because they are screenshots of someone else's artwork):
   `python bot.py shot` shows what the bot sees; then `python tools/make_template.py <name> <x> <y>` for
   `burger pizza cola chicken icecream fries hud start_btn`.
5. Adapt the station coordinates (`S` in `bot.py`) to your game layout, check them with `python bot.py shot`.
6. **Default backend = headless** (no window, no mouse, works with the PC screen off): the bot starts the scrcpy server itself, reads the H.264
   video socket (PyAV) and sends touch events on the control socket (`headless.py`). The scrcpy server version must match the bundled
   `scrcpy-server` file; set `SCREEN_PILOT_SCRCPY_DIR` if your scrcpy is elsewhere. Tip: set Windows "when I close the lid" to *do nothing*;
   the bot also asks Windows not to sleep while it plays. Steps 2-3 (window title, calibration) are only needed for the secondary
   **`--window` mode**, which plays with real mouse clicks on the scrcpy window.
7. `python bot.py test <item>` to test one recipe, `python bot.py run` to play (add `--window` for the window/mouse mode). **ESC stops.**

`tools/record_clicks.py` records your own mouse clicks/drags on the window — handy to learn where stations are and how a human plays.

## Responsible use
This repository documents a technique (screen-reading + input automation) and is shared for learning and portfolio purposes.
It contains no game assets, no reverse-engineered protocol and no anti-detection code. Automating a game may violate that game's
terms of service and can get an account restricted — check the rules of any service before using something like this, use it only
on your own device/account, and at your own risk. No warranty (see [LICENSE](LICENSE)).

## License
MIT — see [LICENSE](LICENSE).
