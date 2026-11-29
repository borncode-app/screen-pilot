"""Fast vision autoplay for a mobile arcade-style mini game (research / portfolio project).
DEFAULT (headless): talks to the scrcpy server directly (video socket in, touch events out) - no window, no mouse,
works with the PC screen off. Secondary mode `--window`: plays through the scrcpy WINDOW with real mouse clicks/drags
and reads it with mss (needs `calib`, takes over the mouse). Add `--window` to any command below to use it.

  python bot.py calib           once: click TOP-LEFT then BOTTOM-RIGHT corner of the game picture in the scrcpy window
  python bot.py shot            save shot_debug.png (what the bot sees + station points) -> verify coordinates
  python bot.py test burger     3 s countdown, then run ONE recipe (burger|pizza|cola|icecream|fries|chicken)
  python bot.py run             play. Press ESC (anywhere) to stop. Don't touch the mouse while it runs.
  python bot.py detect img.png  print detected orders in an image
Keep the scrcpy window visible and not covered. Writes runs/<time>/ (actions.log, annotated.mp4, screen.mp4).
"""
import ctypes, json, os, subprocess, sys, time
from collections import deque
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8", errors="replace")     # Thai text on any console
    except Exception: pass
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass
import cv2, numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CALIB = os.path.join(HERE, "calib.json")
SERIAL = None

# ---------- station map: normalized 0..1 of the game picture, read off a real device frame ----------
S = dict(
    cola=(0.16, 0.33),          cola_src=(0.17, 0.52),
    ice=(0.14, 0.66),           ice_src=(0.15, 0.86),
    raw_chicken=(0.235, 0.92),  raw_potato=(0.30, 0.92),
    fryer_chicken=(0.25, 0.77), fryer_fries=(0.31, 0.77),
    chicken_src=(0.26, 0.535),  fries_src=(0.33, 0.48),
    bun=(0.672, 0.75), lettuce=(0.697, 0.52), tomato=(0.697, 0.60), meat=(0.836, 0.827),
    grill=[(0.766, 0.574), (0.834, 0.569), (0.769, 0.637), (0.831, 0.63)],
    burger_src=[(0.574, 0.527), (0.638, 0.527), (0.578, 0.625), (0.64, 0.625)],     # plates
    onion=(0.423, 0.51), sausage=(0.425, 0.60),                                      # pizza ingredients
    tray=[(0.497, 0.632), (0.497, 0.535)],                                           # bottom, top pizza tray
    pizza_src=[(0.47, 0.78), (0.47, 0.85), (0.47, 0.92)],                            # oven shelves
)
# seconds until the first delivery attempt; failed attempts just retry every RETRY_S ("food not ready" is harmless)
PROD_S = dict(cola=1.5, icecream=1.5, burger=2.5, pizza=4.0, fries=4.0, chicken=2.0)
MAX_PER_ITEM = dict(burger=3, pizza=2, cola=3, icecream=3, fries=1, chicken=1)
RETRY_S = 0.7
MAX_TRIES = 8
RETRY_ITEM = dict(burger=0.4)            # faster retry for burger (4 plates to try)
MAX_TRIES_ITEM = dict(burger=12)
THRESH = 0.80
CUSTOMER_DX = 0.085      # customer stands this far LEFT of its order bubble
CUSTOMER_Y = 0.27
TAP_GAP = 0.05
DRAG_S = 0.22

# ---------- screen capture + mouse (scrcpy window) ----------
CAL = None
_sct = None
def load_cal():
    global CAL
    if CAL is None:
        if not os.path.exists(CALIB):
            sys.exit("run `python bot.py calib` first")
        CAL = json.load(open(CALIB))
    return CAL

HL = None                                   # headless backend (headless.py) when active, else None = scrcpy window + mouse

def grab():
    global _sct
    if HL is not None:
        return HL.frame()
    import mss
    if _sct is None:
        _sct = (mss.MSS if hasattr(mss, "MSS") else mss.mss)()
    x0, y0, x1, y1 = load_cal()
    im = np.array(_sct.grab({"left": x0, "top": y0, "width": x1 - x0, "height": y1 - y0}))[:, :, :3]
    return cv2.resize(np.ascontiguousarray(im), (1280, 576))

u32 = ctypes.windll.user32
def to_px(p):
    x0, y0, x1, y1 = load_cal()
    return int(x0 + p[0] * (x1 - x0)), int(y0 + p[1] * (y1 - y0))

def mdown(): u32.mouse_event(0x0002, 0, 0, 0, 0)
def mup():   u32.mouse_event(0x0004, 0, 0, 0, 0)

class StopRun(Exception):
    pass

def check_stop():
    if STOP or (u32.GetAsyncKeyState(0x1B) & 0x8000):
        raise StopRun

def taps(points, gap=TAP_GAP):
    note("tap", points)
    for p in points:
        check_stop()
        if HL is not None:
            HL.tap(p); time.sleep(gap); continue
        x, y = to_px(p); u32.SetCursorPos(x, y); time.sleep(0.012)
        mdown(); time.sleep(0.02); mup(); time.sleep(gap)

def drag(src, dst, dur=DRAG_S):
    note("drag", [src, dst])
    if HL is not None:
        return HL.drag(src, dst, dur, check=check_stop)
    (x0, y0), (x1, y1) = to_px(src), to_px(dst)
    u32.SetCursorPos(x0, y0); time.sleep(0.015); mdown(); time.sleep(0.03)
    n = 8
    for i in range(1, n + 1):
        check_stop()
        u32.SetCursorPos(int(x0 + (x1 - x0) * i / n), int(y0 + (y1 - y0) * i / n)); time.sleep(dur / n)
    time.sleep(0.03); mup()

# ---------- run log ----------
RUN = dict(dir=None, t0=time.time(), log=None, events=[], marks=[], writer=None, rec=None, counts={}, result="")
def log(msg):
    w = msg.split()
    if w and w[0] in ("start", "done", "serve", "pre-make", "use", "give", "re-start", "game"):
        k = " ".join(w[:2]); RUN["counts"][k] = RUN["counts"].get(k, 0) + 1
    line = f"[{time.time() - RUN['t0']:7.2f}s] {msg}"
    print(line)
    if RUN["log"]:
        RUN["log"].write(line + "\n"); RUN["log"].flush()

def note(kind, pts):
    RUN["events"].append(dict(t=round(time.time() - RUN["t0"], 2), kind=kind, pts=[[round(x, 3), round(y, 3)] for x, y in pts]))
    RUN["marks"].append((time.time(), kind, pts))
    log(f"{kind} " + " ".join(f"({x:.2f},{y:.2f})" for x, y in pts))

def adb(*a):
    cmd = ["adb"] + (["-s", SERIAL] if SERIAL else []) + list(a)
    try:
        return subprocess.run(cmd, capture_output=True, timeout=25, stdin=subprocess.DEVNULL).stdout
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return b""

def overlay(img, det, jobs):
    img = img.copy(); now = time.time()
    cv2.putText(img, f"t={now - RUN['t0']:.1f}s", (10, 24), 0, 0.7, (255, 255, 255), 2)
    for item, x in det:
        cv2.putText(img, item, (x - 25, 56), 0, 0.6, (0, 255, 0), 2)
    for i, j in enumerate(jobs):
        cv2.putText(img, f"{j['item']} try{j['tries']} {max(0, j['ready'] - now):.1f}s", (10, 52 + 20 * i), 0, 0.55, (0, 255, 255), 1)
    for t, kind, pts in RUN["marks"]:
        if now - t > 1.2: continue
        P = [(int(x * 1280), int(y * 576)) for x, y in pts]
        if kind == "tap":
            for p in P: cv2.circle(img, p, 14, (0, 0, 255), 3)
        else:
            cv2.arrowedLine(img, P[0], P[1], (0, 255, 255), 4)
    RUN["marks"] = [m for m in RUN["marks"] if now - m[0] <= 1.2]
    return img

def start_logging():
    RUN["dir"] = os.path.join(HERE, "runs", time.strftime("%Y%m%d_%H%M%S"))
    os.makedirs(RUN["dir"], exist_ok=True)
    RUN["t0"] = time.time(); RUN["events"] = []; RUN["marks"] = []; RUN["counts"] = {}; RUN["result"] = ""
    RUN["log"] = open(os.path.join(RUN["dir"], "actions.log"), "w", encoding="utf-8")
    RUN["writer"] = cv2.VideoWriter(os.path.join(RUN["dir"], "annotated.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 15, (1280, 576))
    try:
        cmd = ["adb"] + (["-s", SERIAL] if SERIAL else []) + ["shell", "screenrecord", "--time-limit", "170", "/sdcard/bot_run.mp4"]
        RUN["rec"] = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        RUN["rec"] = None

def stop_logging():
    if RUN["writer"]: RUN["writer"].release()
    if RUN["rec"]:
        adb("shell", "pkill", "-2", "screenrecord"); time.sleep(2)
        adb("pull", "/sdcard/bot_run.mp4", os.path.join(RUN["dir"], "screen.mp4"))
    json.dump(RUN["events"], open(os.path.join(RUN["dir"], "actions.json"), "w"), indent=1)
    json.dump(dict(seconds=round(time.time() - RUN["t0"], 1), result=RUN["result"], counts=RUN["counts"], calib=CAL,
                   settings=dict(PROD_S=PROD_S, MAX_PER_ITEM=MAX_PER_ITEM, STOCK_TARGET=STOCK_TARGET)),
              open(os.path.join(RUN["dir"], "summary.json"), "w"), indent=1)
    log(f"saved to {RUN['dir']}")

# ---------- vision ----------
def load_template(name):
    t = cv2.imread(os.path.join(HERE, "templates", name + ".png"))
    if t is None and os.environ.get("SCREEN_PILOT_BOOTSTRAP"):
        return np.zeros((44, 44, 3), np.uint8)          # lets tools/make_template.py import bot before templates exist
    if t is None:
        sys.exit(f"missing templates/{name}.png - create it with: python tools/make_template.py {name} <x> <y>  (see README)")
    return t

TPL = {n: load_template(n)[5:-5, 5:-5] for n in ("burger", "pizza", "cola", "chicken", "icecream", "fries")}

def detect(img):
    """[(item, bubble_x_in_1280px)] for every order icon still shown (a green tick = served = no icon)."""
    img = cv2.resize(img, (1280, 576))
    band = img[40:270, 100:1100]
    cand = []
    for item, t in TPL.items():
        r = cv2.matchTemplate(band, t, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(r >= THRESH)
        cand += [(float(r[y, x]), item, int(x), int(y)) for x, y in zip(xs, ys)]
    found = []
    for sc, item, x, y in sorted(cand, reverse=True):
        if all(abs(x - fx) > 25 or abs(y - fy) > 25 for _, fx, fy, _ in found):
            found.append((item, x, y, x + 100 + 17))
    return sorted([(i, cx) for i, _, _, cx in found], key=lambda f: f[1])

def customer_pos(bubble_x):
    return (max(0.1, min(0.9, bubble_x / 1280 - CUSTOMER_DX)), CUSTOMER_Y)

# ---------- recipes ----------
def start(item, slot):
    if item == "burger":
        taps([S["meat"], S["bun"], S["lettuce"], S["tomato"]])
    elif item == "pizza":
        taps([S["onion"], S["sausage"], S["tray"][slot % 2]])       # 2 ingredients first, then the tray -> oven
    elif item == "cola":
        taps([S["cola"]])
    elif item == "icecream":
        taps([S["ice"]])
    elif item == "fries":
        taps([S["raw_potato"]])
    elif item == "chicken":
        taps([S["raw_chicken"]])

def finish(item, slot, target, tries):
    if item == "burger":
        k = (slot + tries) % 4                       # rotate over all 4 plates/grill slots on every retry
        taps([S["grill"][k]])
        drag(S["burger_src"][k], target)
    elif item == "pizza":
        drag(S["pizza_src"][(slot + tries) % 3], target)             # unknown shelf -> rotate on retries
    elif item == "cola":
        drag(S["cola_src"], target)
    elif item == "icecream":
        drag(S["ice_src"], target)
    elif item == "fries":
        taps([S["fryer_fries"]]); drag(S["fries_src"], target)
    elif item == "chicken":
        taps([S["fryer_chicken"]]); drag(S["chicken_src"], target)

# ---------- reactive scheduler ----------
STOCK_TARGET = dict(pizza=2, fries=1, chicken=1)     # multi-step items pre-made while idle, so a burst of orders is fast
S_START = (0.88, 0.90)                               # "start" button on the activity page
DISMISS = [(0.5, 0.842), (0.5, 0.80)]                # "ยืนยัน" button on the bill screen, then a fallback
TPL_HUD = load_template("hud")
TPL_START = load_template("start_btn")

def has_hud(img):
    r = cv2.matchTemplate(img[0:60], TPL_HUD, cv2.TM_CCOEFF_NORMED)
    _, mx, _, (x, y) = cv2.minMaxLoc(r)
    if mx <= 0.8:
        return False
    h, w = TPL_HUD.shape[:2]
    return float(img[y:y + h, x:x + w].mean()) / float(TPL_HUD.mean()) > 0.8     # bill/pause popups dim the whole screen

def has_start(img):
    return float(cv2.matchTemplate(img, TPL_START, cv2.TM_CCOEFF_NORMED).max()) > 0.8

STOP = False
def esc_listener():
    from pynput import keyboard
    def on(key):
        global STOP
        if key == keyboard.Key.esc:
            STOP = True; return False
    l = keyboard.Listener(on_release=on); l.start(); return l

def play_round():
    """returns 'ended' (game over seen), 'stopped' (ESC) or 'nohud' (not in a game)."""
    global STOP
    STOP = False
    jobs, hist = [], deque(maxlen=2)
    start_logging(); esc_listener()
    t_begin, hud_seen, hud_lost, warm = time.time(), False, None, 0
    print("running - press ESC to stop")
    try:
        while not STOP:
            frame = grab()
            now = time.time()
            if has_hud(frame):
                if not hud_seen:
                    warm = now + 3.5; log("game screen found - waiting for the start countdown")
                hud_seen, hud_lost = True, None
                if now < warm:                        # taps during the 3-2-1 countdown are ignored by the game
                    time.sleep(0.1); continue
            elif hud_seen:
                hud_lost = hud_lost or now
                if now - hud_lost > 1.5:
                    cv2.imwrite(os.path.join(RUN["dir"], "end_screen.png"), frame); log("game over"); RUN["result"] = "ended"
                    return "ended"
                continue
            elif now - t_begin > 60:
                log("no game screen found"); return "nohud"
            else:
                if int(now - t_begin) % 4 == 0 and now - t_begin > 1 and int(now * 5) % 5 == 0:
                    print("ยังไม่เห็นหน้าเกม - เปิดเกมให้อยู่หน้าเล่น (เห็นนาฬิกาด้านบน) แล้วบอทจะเริ่มเอง" +
                          (" [เห็นหน้าเมนู: กดเริ่มเกมก่อน]" if has_start(frame) else ""))
                time.sleep(0.2); continue
            det = detect(frame)
            if RUN["writer"]: RUN["writer"].write(overlay(frame, det, jobs))
            xs = {}
            for item, x in det:
                xs.setdefault(item, []).append(x)
            hist.append({k: len(v) for k, v in xs.items()})
            stable = {k: min(h.get(k, 0) for h in hist) for k in set().union(*hist)} if len(hist) == 2 else {k: len(v) for k, v in xs.items()}
            acted = False
            # 1) orders that disappeared (served) -> drop their jobs
            for item in set(j["item"] for j in jobs if not j["stock"]):
                mine = [j for j in jobs if j["item"] == item and not j["stock"]]
                for j in sorted(mine, key=lambda j: -j["tries"])[:max(0, len(mine) - stable.get(item, 0))]:
                    jobs.remove(j); log(f"done {item}")
            # 2) new demand -> use a pre-made item if there is one, otherwise start now
            for item, n in stable.items():
                for _ in range(max(0, n - sum(j["item"] == item and not j["stock"] for j in jobs))):
                    spare = [j for j in jobs if j["item"] == item and j["stock"]]
                    if spare:
                        spare[0]["stock"] = False; log(f"use pre-made {item}"); continue
                    if sum(j["item"] == item for j in jobs) >= MAX_PER_ITEM[item]:
                        break
                    slot = next(s for s in range(10) if s not in {j["slot"] for j in jobs if j["item"] == item})
                    start(item, slot); acted = True
                    jobs.append(dict(item=item, slot=slot, ready=time.time() + PROD_S[item], tries=0, stock=False))
                    log(f"start {item} slot{slot}")
            # 3) deliver whatever is ready to a customer who still wants it
            if not acted:
                taken = set()
                for j in sorted(jobs, key=lambda j: j["ready"]):
                    if j["stock"] or j["ready"] > time.time(): continue
                    free = [x for x in xs.get(j["item"], []) if x not in taken]
                    if not free: continue
                    taken.add(free[0])
                    finish(j["item"], j["slot"], customer_pos(free[0]), j["tries"])
                    j["tries"] += 1; j["ready"] = time.time() + RETRY_ITEM.get(j["item"], RETRY_S); acted = True
                    if j["tries"] == 3 and j["item"] in ("fries", "chicken"):     # nothing there after 3 tries -> it was never cooking
                        start(j["item"], j["slot"]); j["ready"] = time.time() + PROD_S[j["item"]]; log(f"re-start {j['item']}")
                    if j["tries"] > MAX_TRIES_ITEM.get(j["item"], MAX_TRIES):
                        jobs.remove(j); log(f"give up {j['item']}")
                    break
            # 4) idle -> pre-make multi-step items and keep them waiting
            if not acted:
                for item, target in STOCK_TARGET.items():
                    total = [j for j in jobs if j["item"] == item]
                    if sum(j["stock"] for j in total) < target and len(total) < MAX_PER_ITEM[item]:
                        slot = next(s for s in range(10) if s not in {j["slot"] for j in total})
                        start(item, slot)
                        jobs.append(dict(item=item, slot=slot, ready=time.time() + PROD_S[item], tries=0, stock=True))
                        log(f"pre-make {item} slot{slot}")
                        break
        return "stopped"
    except StopRun:
        RUN["result"] = "stopped by Esc"; return "stopped"
    except Exception:
        import traceback
        RUN["result"] = "CRASH"; log("CRASH " + traceback.format_exc()); raise
    finally:
        stop_logging()

def restart_game(first=False):
    """(bill popup ->) activity page -> press start -> wait for the game screen."""
    if not first:
        time.sleep(2.0)
        try: cv2.imwrite(os.path.join(RUN["dir"], "bill.png"), grab())      # the result page, for your records
        except Exception: pass
    for i in range(14):
        img = grab()
        if has_hud(img):
            return True
        if has_start(img):
            taps([S_START]); log("pressed start")
            for _ in range(60):
                time.sleep(0.25)
                check_stop()
                if has_hud(grab()):
                    return True
            return False
        taps([DISMISS[i % len(DISMISS)]], gap=0.9)
    return False

def ask_count():
    try:
        return max(0, int(input("\nจะเล่นกี่รอบ? (0 = หยุด): ").strip()))
    except (ValueError, EOFError):
        return 0

def start_backend(headless):
    """headless: scrcpy server sockets (no window/mouse). Otherwise: scrcpy window + real mouse (auto-calibrated)."""
    global HL
    if headless:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        from headless import Headless
        HL = Headless(serial=SERIAL); HL.start()
        print(f"headless: {HL.W}x{HL.H} video from the phone, no window or mouse needed")
    else:
        try:
            auto_calibrate()
        except Exception as e:
            print("auto calibrate ข้าม:", e)

def stop_backend():
    global HL
    if HL is not None:
        HL.stop(); HL = None

def run(headless=False):
    k32 = ctypes.windll.kernel32
    k32.SetThreadExecutionState(0x80000001)                  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED: PC must not sleep while playing
    try:
        start_backend(headless)
        run_loop(headless)
    finally:
        stop_backend(); k32.SetThreadExecutionState(0x80000000)

def run_loop(headless):
    while True:
        n = ask_count()
        if n == 0:
            break
        print("เริ่มใน 3 วินาที - " + ("ใช้เมาส์/พับจอได้ตามสบาย" if headless else "ปล่อยเมาส์ไว้") + " กด Esc เพื่อหยุด"); time.sleep(3)
        stop = False
        for i in range(n):
            print(f"--- รอบที่ {i + 1}/{n} ---")
            try:
                ok = restart_game(first=(i == 0))
            except StopRun:
                stop = True; break
            if not ok:
                print("เริ่มเกมไม่สำเร็จ (ดู end_screen.png ใน runs/...)"); stop = True; break
            if play_round() != "ended":
                stop = True; break
        if stop:
            break
    print("หยุดแล้ว")

# ---------- auto calibration (scrcpy window -> game picture, verified with a known on-screen element) ----------
EXPECT = dict(start_btn=(1075, 490), hud=(531, 4))        # where these templates sit in the 1280x576 picture

def window_title():
    """title (substring) of the scrcpy window: env SCREEN_PILOT_WINDOW, else config.local.json {"window_title": ...}, else "scrcpy"."""
    p = os.path.join(HERE, "config.local.json")
    if os.environ.get("SCREEN_PILOT_WINDOW"):
        return os.environ["SCREEN_PILOT_WINDOW"]
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8")).get("window_title", "scrcpy")
    return "scrcpy"

def find_window(sub=None):
    sub = sub or window_title()
    found = []
    cb = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def each(hwnd, _):
        if u32.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(256); u32.GetWindowTextW(hwnd, buf, 256)
            if sub.lower() in buf.value.lower(): found.append(hwnd)
        return True
    u32.EnumWindows(cb(each), 0)
    return found[0] if found else None

def auto_calibrate(verbose=True):
    """find the scrcpy window, crop away the black bars, then check/shift using the start button (menu) or clock (in game)."""
    global CAL, _sct
    import mss
    hwnd = find_window()
    if not hwnd:
        if verbose: print(f"หาหน้าต่าง scrcpy (ชื่อ {window_title()}) ไม่เจอ - ตั้ง SCREEN_PILOT_WINDOW หรือ config.local.json")
        return False
    class RECT(ctypes.Structure): _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]
    class PT(ctypes.Structure): _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
    rc = RECT(); u32.GetClientRect(hwnd, ctypes.byref(rc)); pt = PT(0, 0); u32.ClientToScreen(hwnd, ctypes.byref(pt))
    with (mss.MSS() if hasattr(mss, "MSS") else mss.mss()) as sct:
        im = cv2.cvtColor(np.array(sct.grab({"left": pt.x, "top": pt.y, "width": rc.r, "height": rc.b}))[:, :, :3], cv2.COLOR_BGR2GRAY)
    rows = np.where(im.std(axis=1) > 8)[0]; cols = np.where(im.std(axis=0) > 8)[0]
    if len(rows) < 100 or len(cols) < 100:
        if verbose: print("หาขอบภาพเกมไม่เจอ (หน้าต่างถูกบัง/ย่อ?)")
        return False
    x0, x1, y0, y1 = pt.x + int(cols[0]), pt.x + int(cols[-1]) + 1, pt.y + int(rows[0]), pt.y + int(rows[-1]) + 1
    CAL = [x0, y0, x1, y1]
    msg = f"ภาพเกม {x1 - x0}x{y1 - y0} (อัตราส่วน {(x1 - x0) / (y1 - y0):.3f}, ปกติ 2.222)"
    img = grab()
    for name, tpl in (("start_btn", TPL_START), ("hud", TPL_HUD)):
        r = cv2.matchTemplate(img, tpl, cv2.TM_CCOEFF_NORMED); _, mx, _, loc = cv2.minMaxLoc(r)
        if mx > 0.8:
            dx, dy = loc[0] - EXPECT[name][0], loc[1] - EXPECT[name][1]
            k = (x1 - x0) / 1280
            msg += f" | ตรวจด้วย {name}: คลาด ({dx:+d},{dy:+d}) px"
            if abs(dx) > 3 or abs(dy) > 3:
                CAL = [round(x0 + dx * k), round(y0 + dy * k), round(x1 + dx * k), round(y1 + dy * k)]; msg += " -> ปรับให้แล้ว"
            else:
                msg += " -> ตรง"
            break
    else:
        msg += " | (ยังไม่เห็นปุ่มเริ่ม/นาฬิกา จึงยังไม่ได้ตรวจซ้ำ ให้เปิดหน้าเมนูแล้วสั่ง calib อีกครั้ง)"
    json.dump(CAL, open(CALIB, "w"))
    if verbose: print(msg)
    return True

# ---------- cli ----------
def calib():
    from pynput import mouse
    pts = []
    print("Click TOP-LEFT then BOTTOM-RIGHT corner of the game picture (scrcpy window).")
    def on(x, y, b, pressed):
        if pressed and b == mouse.Button.left:
            pts.append((x, y)); print("corner", len(pts), x, y)
            if len(pts) == 2: return False
    with mouse.Listener(on_click=on) as l: l.join()
    json.dump([pts[0][0], pts[0][1], pts[1][0], pts[1][1]], open(CALIB, "w")); print("saved calib.json")

def main():
    global SERIAL
    a = sys.argv[1:]
    if "--serial" in a:
        i = a.index("--serial"); SERIAL = a[i + 1]; del a[i:i + 2]
    # default = headless (scrcpy server sockets: no window, no mouse). `--window` (or SCREEN_PILOT_BACKEND=window) = old window+mouse mode.
    headless = not ("--window" in a or os.environ.get("SCREEN_PILOT_BACKEND") == "window")
    a = [x for x in a if x not in ("--headless", "--window")]
    cmd = a[0] if a else "run"
    if headless and cmd in ("shot", "test"):
        start_backend(True)
        try:
            return main_cmd(cmd, a, headless)
        finally:
            stop_backend()
    return main_cmd(cmd, a, headless)

def main_cmd(cmd, a, headless):
    if cmd == "calib":
        if len(a) > 1 and a[1] == "manual" or not auto_calibrate():
            calib()
    elif cmd == "shot":
        img = grab()
        for k, v in S.items():
            for p in (v if isinstance(v, list) else [v]):
                x, y = int(p[0] * 1280), int(p[1] * 576)
                cv2.circle(img, (x, y), 7, (0, 0, 255), 2); cv2.putText(img, k, (x + 8, y), 0, 0.4, (255, 255, 255), 1)
        for item, x in detect(img):
            cv2.putText(img, "ORDER " + item, (x - 30, 40), 0, 0.5, (0, 255, 0), 2)
        cv2.imwrite(os.path.join(HERE, "shot_debug.png"), img); print("saved shot_debug.png")
    elif cmd == "detect":
        print(detect(cv2.imread(a[1])))
    elif cmd == "test":
        item = a[1]; print("click the scrcpy window now... starting in 3s"); time.sleep(3)
        start(item, 0); time.sleep(PROD_S[item])
        for t in range(MAX_TRIES):
            finish(item, 0, (0.5, CUSTOMER_Y), t); time.sleep(RETRY_S)
    else:
        run(headless)

if __name__ == "__main__":
    main()
