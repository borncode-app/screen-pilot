"""Record mouse clicks/drags on the scrcpy window while you play.

Usage:  pip install pynput
        python record_clicks.py
1) Click the TOP-LEFT corner of the game picture, then the BOTTOM-RIGHT corner
   (the game area only, not the black bars / title bar).
2) Play. Press Esc when done.
Outputs:
  clicks.log.json                      raw events (time, normalized x/y)
  recorded.scrcpy-automation.json      ready to Open in Scrcpy GUI (max 200 steps)
"""
import json, time, ctypes
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # consistent pixel coords on multi-monitor / scaled displays
except Exception:
    pass
from pynput import mouse, keyboard

corners = []
events = []          # {"t","x","y","kind"}
press = None
state = {"calibrated": False}
t0 = None


def norm(x, y):
    (x0, y0), (x1, y1) = corners
    return (min(1, max(0, (x - x0) / (x1 - x0))), min(1, max(0, (y - y0) / (y1 - y0))))


def on_click(x, y, button, pressed):
    global press, t0
    if button != mouse.Button.left:
        return
    if not state["calibrated"]:
        if pressed:
            corners.append((x, y))
            print(f"corner {len(corners)} = {x},{y}")
            if len(corners) == 2:
                state["calibrated"] = True
                t0 = time.time()
                print("Recording... play now. Esc to stop.")
        return
    nx, ny = norm(x, y)
    now = time.time() - t0
    if pressed:
        print(f"  click at {now:6.1f}s  x={nx:.3f} y={ny:.3f}" + ("  (outside game area!)" if nx in (0, 1) or ny in (0, 1) else ""))
    if pressed:
        press = (now, nx, ny)
    elif press:
        pt, px, py = press
        press = None
        dist = ((nx - px) ** 2 + (ny - py) ** 2) ** 0.5
        events.append({"t": round(pt, 3), "kind": "swipe" if dist > 0.02 else "tap",
                       "x": round(px, 4), "y": round(py, 4),
                       "x2": round(nx, 4), "y2": round(ny, 4), "dur": round(now - pt, 3)})


def on_key(key):
    if key == keyboard.Key.esc:
        return False


print("Click TOP-LEFT then BOTTOM-RIGHT of the game picture.")
ml = mouse.Listener(on_click=on_click)
kl = keyboard.Listener(on_release=on_key)
ml.start(); kl.start(); kl.join(); ml.stop()

json.dump(events, open("clicks.log.json", "w"), indent=1)

steps, last = [], 0.0
for e in events:
    gap = int((e["t"] - last) * 1000)
    while gap > 0 and len(steps) < 199:
        d = min(gap, 60000); steps.append({"type": "delay", "durationMs": d}); gap -= d
    if e["kind"] == "tap":
        steps.append({"type": "tap", "x": e["x"], "y": e["y"], "coordinateSpace": "normalized"})
        last = e["t"]
    else:
        steps.append({"type": "swipe", "from": {"x": e["x"], "y": e["y"]}, "to": {"x": e["x2"], "y": e["y2"]},
                      "durationMs": max(1, min(10000, int(e["dur"] * 1000))), "coordinateSpace": "normalized"})
        last = e["t"] + e["dur"]
steps = steps[:200]
doc = {"schemaVersion": 1, "kind": "scrcpy-gui-automation", "appVersion": "2.5.0",
       "automation": {"id": "recorded-clicks", "name": "Recorded clicks", "description": "", "schemaVersion": 2,
                      "design": {"orientation": "landscape", "aspectRatio": 2.22}, "steps": steps}}
json.dump(doc, open("recorded.scrcpy-automation.json", "w"), indent=2)
print(f"{len(events)} events, {len(steps)} steps saved.")
