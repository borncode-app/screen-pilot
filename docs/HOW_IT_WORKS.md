# How it works

## 1. Capture and coordinates
The mirror window is located by title, black letter-box bars are removed by row/column standard deviation, and the remaining
rectangle is the *game picture*. Everything is normalised to 0..1 of that rectangle and processed at 1280×576.
Auto-calibration verifies the mapping with a template whose expected pixel position is known (start button on the menu page,
clock icon in-game) and shifts the rectangle if it is off by more than 3 px.

## 2. Perception
Orders are small icons in speech bubbles in a fixed band at the top. For every template the band is matched with
`TM_CCOEFF_NORMED`; candidates are sorted by score and a 25 px NMS assigns each location to the best item only.
The x position of an icon also tells which customer to serve (customer = bubble x minus a measured offset).
A job's demand is the 2-frame minimum of the icon counts, which removes flicker.

## 3. Scheduling
- `jobs`: one entry per order being worked on (`item`, `slot`, `ready` time, `tries`).
- New icon → start production immediately (or take a pre-made item) → first delivery attempt after an estimated production time.
- Delivery = drag from the item location to the customer. If it fails the icon is still there, so the job is retried
  (a few candidate source locations are rotated). If the icon count drops, surplus jobs are removed (they were served).
- Idle → pre-make a small stock of slow multi-step items; a pre-made item that does not deliver after 3 tries is re-started.
- One action per loop iteration, then re-read the screen: the world changes while the bot acts.

## 4. Round control
Screen state is derived from two templates: the clock icon (playing; also requires normal brightness, a result popup dims the scene)
and the start button (menu page). After the clock first appears the bot waits for the start countdown, because input is ignored during it.
After the round it dismisses the result page, presses start and repeats for the requested number of rounds.

## 5. Observability
`runs/<timestamp>/`: `actions.log`, `actions.json`, `summary.json` (counts per action, calibration, settings), `annotated.mp4`
(detections, click markers, job timers), `screen.mp4` (device recording via `adb screenrecord`, optional) and screenshots of the end screen.

## 6. Things that went wrong first (and the fix)
| Symptom | Cause | Fix |
|---|---|---|
| Score 3–5× below human | adb screencap/input latency | mouse on the mirror window + `mss` |
| A recipe step silently ignored | clicked during the start countdown | wait after first clock sighting |
| A recipe never completed | recorded click coordinates were off by 5% | take coordinates from real frames + overlay |
| Bot did not stop after the round | brightness-invariant matching ignored the dimmed result popup | explicit brightness check |
| ESC did nothing | key listener thread missed the event | poll `GetAsyncKeyState` in every action step |
