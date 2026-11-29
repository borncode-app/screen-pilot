"""Render the README figures as polished PNGs (HTML/CSS -> headless Chrome/Edge). No game artwork: icons are emoji + geometry.

  python tools/make_readme_images.py [runs/<timestamp>]     # data for the dashboard; default = newest run with summary.json
Needs Chrome or Edge installed (headless screenshot) and the bot's templates NOT required. Writes docs/img/*.png (2x). Run from the repo root.
"""
import glob, json, os, re, subprocess, sys, tempfile
os.environ["SCREEN_PILOT_BOOTSTRAP"] = "1"
sys.path.insert(0, os.getcwd())
import bot

OUT = os.path.join("docs", "img"); os.makedirs(OUT, exist_ok=True)
BROWSERS = [r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]
COL = dict(burger="#fbbf24", pizza="#fb7185", cola="#38bdf8", icecream="#f0abfc", fries="#fde047", chicken="#fb923c")
EMO = dict(burger="🍔", pizza="🍕", cola="🥤", icecream="🍦", fries="🍟", chicken="🍗")

CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Segoe UI Variable Display','Segoe UI',system-ui,sans-serif;color:#e8ecf8;
 background:radial-gradient(900px 520px at 8% -12%,#4338ca55,transparent 70%),radial-gradient(800px 480px at 100% 112%,#0891b244,transparent 70%),#080d1c;
 -webkit-font-smoothing:antialiased}
.title{font-size:54px;font-weight:700;letter-spacing:-1px;background:linear-gradient(90deg,#7dd3fc,#c4b5fd 55%,#f9a8d4);-webkit-background-clip:text;color:transparent}
.sub{font-size:21px;color:#94a3c4;margin-top:6px}
.h2{font-size:30px;font-weight:650;letter-spacing:-.4px}
.card{background:linear-gradient(160deg,#ffffff10,#ffffff05);border:1px solid #ffffff1c;border-radius:22px;box-shadow:0 18px 50px #0006,inset 0 1px 0 #ffffff14}
.mono{font-family:'Cascadia Code','Cascadia Mono',Consolas,monospace}
.chip{display:inline-block;font-size:14px;padding:6px 12px;border-radius:999px;background:#ffffff12;border:1px solid #ffffff1f;color:#cbd5f5}
"""

def page(w, h, body, extra_css=""):
    return f"<!doctype html><meta charset=utf-8><style>{CSS}{extra_css}body{{width:{w}px;height:{h}px;position:relative;overflow:hidden}}</style><body>{body}</body>"

def render(name, w, h, html):
    browser = next((b for b in BROWSERS if os.path.exists(b)), None)
    if not browser:
        sys.exit("Chrome or Edge not found")
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, name + ".html"); open(f, "w", encoding="utf-8").write(html)
        out = os.path.abspath(os.path.join(OUT, name + ".png"))
        subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                        f"--window-size={w},{h}", "--virtual-time-budget=3000", f"--screenshot={out}", "file:///" + f.replace("\\", "/")],
                       capture_output=True, timeout=90)
    print("wrote", out)

# ---------------------------------------------------------------- 1. pipeline hero
def hero(stats):
    steps = [("📱", "Phone", "scrcpy server runs on the device<br>(no window on the PC)", "no window · no mouse", "#60a5fa"),
             ("🎞️", "Video socket", "H.264 stream decoded by PyAV<br>into the latest frame", "75+ fps · ~1 ms grab", "#a78bfa"),
             ("👁️", "Perception", "template matching on the<br>order band, 2-frame debounce", "~54 ms per loop", "#34d399"),
             ("🧠", "Scheduler", "jobs · retries · pre-makes slow<br>recipes while idle", "reactive, no fixed timers", "#fbbf24"),
             ("👆", "Control socket", "32-byte touch events:<br>taps and interpolated drags", "ESC stops instantly", "#f472b6")]
    cards = ""
    for i, (e, t, d, c, color) in enumerate(steps):
        cards += f"""<div class=card style="width:262px;height:318px;padding:26px 22px;position:relative">
          <div style="width:64px;height:64px;border-radius:20px;display:grid;place-items:center;font-size:32px;background:linear-gradient(145deg,{color}55,{color}15);border:1px solid {color}66">{e}</div>
          <div style="font-size:15px;color:{color};margin-top:18px;font-weight:600;letter-spacing:.6px">STEP {i + 1}</div>
          <div style="font-size:26px;font-weight:650;margin-top:2px">{t}</div>
          <div style="font-size:16px;color:#9fb0d3;margin-top:10px;line-height:1.45">{d}</div>
          <div class=chip style="position:absolute;left:22px;bottom:22px;color:{color};border-color:{color}55">{c}</div></div>"""
        if i < 4:
            cards += """<div style="width:46px;display:grid;place-items:center"><svg width=46 height=24 viewBox="0 0 46 24"><defs><linearGradient id=g x1=0 x2=1><stop offset=0 stop-color="#64748b"/><stop offset=1 stop-color="#e2e8f0"/></linearGradient></defs><path d="M2 12h36M30 4l10 8-10 8" fill=none stroke=url(#g) stroke-width=2.6 stroke-linecap=round stroke-linejoin=round /></svg></div>"""
    tiles = "".join(f"""<div class=card style="padding:18px 26px;display:flex;align-items:baseline;gap:14px"><div class=mono style="font-size:40px;font-weight:700;color:{c}">{v}</div><div style="font-size:17px;color:#9fb0d3">{l}</div></div>"""
                    for v, l, c in stats)
    body = f"""<div style="position:absolute;left:64px;top:46px"><div class=title>screen-pilot</div>
      <div class=sub>Low-latency vision bot for a real-time mobile mini-game · reads the screen, acts like a person</div></div>
      <div style="position:absolute;left:64px;top:196px;display:flex;align-items:center">{cards}</div>
      <svg style="position:absolute;left:64px;top:520px" width=1472 height=70 viewBox="0 0 1472 70"><path d="M1340 4 C1340 62 1340 62 1280 62 L190 62 C132 62 132 62 132 14" fill=none stroke="#64748b" stroke-width=2 stroke-dasharray="7 7" stroke-linecap=round /><path d="M124 22l8-10 8 10" fill=none stroke="#64748b" stroke-width=2.4 stroke-linecap=round /></svg>
      <div style="position:absolute;left:470px;top:546px;font-size:16px;color:#94a3c4;background:#080d1c;padding:0 14px">every action changes the screen → the next frame is the feedback</div>
      <div style="position:absolute;left:64px;top:640px;display:flex;gap:22px">{tiles}</div>"""
    render("pipeline", 1600, 780, page(1600, 780, body))

# ---------------------------------------------------------------- 2. stations schematic
def stations():
    W, H = 1472, 660
    S = bot.S
    EM = dict(bun="🍞", lettuce="🥬", tomato="🍅", meat="🥩", grill="🔥", burger_src="🍽️", onion="🧅", sausage="🌭", tray="🫓", pizza_src="♨️",
              raw_potato="🥔", fryer_fries="🍳", fries_src="🍟", raw_chicken="🍗", fryer_chicken="🍳", chicken_src="🍗", cola="🥤", cola_src="🥤",
              ice="🍦", ice_src="🍦")
    LB = dict(bun="bun", lettuce="veg", tomato="tomato", meat="meat", grill="grill", burger_src="plates", onion="onion", sausage="sausage", tray="trays",
              pizza_src="oven", raw_potato="potato", fryer_fries="fryer", fries_src="box", raw_chicken="chicken", fryer_chicken="fryer",
              chicken_src="plate", cola="cola", cola_src="cup", ice="ice cream", ice_src="cone")
    G = dict(burger=["bun", "lettuce", "tomato", "meat", "grill", "burger_src"], pizza=["onion", "sausage", "tray", "pizza_src"],
             fries=["raw_potato", "fryer_fries", "fries_src"], chicken=["raw_chicken", "fryer_chicken", "chicken_src"], cola=["cola", "cola_src"], icecream=["ice", "ice_src"])
    chips = ""
    for g, keys in G.items():
        c = COL[g]
        for k in keys:
            pts = S[k] if isinstance(S[k], list) else [S[k]]
            for j, (x, y) in enumerate(pts):
                chips += f"""<div style="position:absolute;left:{x * W - 19:.0f}px;top:{y * H - 19:.0f}px;width:38px;height:38px;border-radius:13px;display:grid;place-items:center;font-size:19px;background:linear-gradient(145deg,{c}55,{c}1a);border:1px solid {c}99;box-shadow:0 6px 18px #0007">{EM[k]}</div>"""
            x, y = pts[-1]                                  # label under the last chip of a group
            chips += f"""<div style="position:absolute;left:{x * W - 40:.0f}px;top:{y * H + 21:.0f}px;width:80px;text-align:center;font-size:12px;color:#aebbdc">{LB[k]}</div>"""
    bubbles = [(0.43, ["pizza"]), (0.60, ["burger", "cola"]), (0.78, ["chicken", "fries"])]
    cust, arrows = "", ""
    srcs = [S["burger_src"][0], S["pizza_src"][0], S["cola_src"], S["fries_src"]]
    for (bx, items) in bubbles:
        cx = bx - bot.CUSTOMER_DX
        hh = 16 + 40 * len(items)
        cust += f"""<div style="position:absolute;left:{bx * W - 30:.0f}px;top:62px;width:60px;height:{hh}px;border-radius:18px;background:#f8fafc14;border:1px solid #ffffff33;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;font-size:25px">{"".join(f"<div>{EMO[i]}</div>" for i in items)}</div>
        <div style="position:absolute;left:{cx * W - 30:.0f}px;top:{0.27 * H - 30:.0f}px;width:60px;height:60px;border-radius:50%;display:grid;place-items:center;font-size:30px;background:linear-gradient(145deg,#475569,#1e293b);border:1px solid #94a3b8aa">🙂</div>
        <div style="position:absolute;left:{cx * W - 40:.0f}px;top:{0.27 * H + 34:.0f}px;width:80px;text-align:center;font-size:12px;color:#94a3c4">customer</div>"""
    for (sx, sy), (bx, _) in zip(srcs, [bubbles[1], bubbles[0], bubbles[1], bubbles[2]]):
        x0, y0, x1, y1 = sx * W, sy * H - 26, (bx - bot.CUSTOMER_DX) * W, 0.27 * H + 62
        arrows += f"""<path d="M{x0:.0f} {y0:.0f} C{x0:.0f} {(y0 + y1) / 2:.0f},{x1:.0f} {(y0 + y1) / 2 + 40:.0f},{x1:.0f} {y1:.0f}" fill=none stroke="url(#ar)" stroke-width=2.6 stroke-dasharray="3 7" stroke-linecap=round marker-end="url(#ah)" />"""
    legend = "".join(f"""<span class=chip style="border-color:{c}66;margin-right:10px">{EMO[k]} <span style="color:{c}">{k}</span></span>""" for k, c in COL.items())
    body = f"""<div style="position:absolute;left:64px;top:40px"><div class=h2>What the bot sees and does</div>
      <div class=sub style="font-size:18px">Orders are read from the band at the top · serving = <b style="color:#e2e8f0">drag the finished item onto the customer</b></div></div>
      <div style="position:absolute;left:64px;top:128px;width:{W}px;height:{H}px;border-radius:30px;border:1px solid #ffffff22;overflow:hidden;
        background:radial-gradient(circle at 20% 0%,#312e8144,transparent 60%),#0b1226;box-shadow:0 30px 80px #000a;
        background-image:radial-gradient(#ffffff0d 1px,transparent 1.5px),radial-gradient(circle at 20% 0%,#312e8144,transparent 60%);background-size:26px 26px,auto">
        <div style="position:absolute;left:{0.078 * W:.0f}px;top:{0.07 * H:.0f}px;width:{0.782 * W:.0f}px;height:{0.40 * H:.0f}px;border:2px dashed #4ade80aa;border-radius:20px;box-shadow:0 0 40px #4ade8022 inset"></div>
        <div class=chip style="position:absolute;left:{0.078 * W + 16:.0f}px;top:{0.07 * H + 12:.0f}px;color:#86efac;border-color:#4ade8066">👁️ perception band · template matching ~54 ms</div>
        <svg style="position:absolute;inset:0" width={W} height={H}><defs><linearGradient id=ar x1=0 x2=1><stop offset=0 stop-color="#e2e8f0"/><stop offset=1 stop-color="#67e8f9"/></linearGradient>
          <marker id=ah markerWidth=10 markerHeight=10 refX=6 refY=5 orient=auto><path d="M1 1L8 5L1 9" fill=none stroke="#67e8f9" stroke-width=2 stroke-linecap=round stroke-linejoin=round /></marker></defs>{arrows}</svg>
        {cust}{chips}</div>
      <div style="position:absolute;left:64px;top:{128 + H + 22}px">{legend}<span style="font-size:13px;color:#64748b;margin-left:8px">schematic of the normalized game picture · no game artwork</span></div>"""
    render("stations", 1600, 128 + H + 80, page(1600, 128 + H + 80, body))

# ---------------------------------------------------------------- 3. dashboard from a real run
def run_dir():
    if len(sys.argv) > 1: return sys.argv[1]
    return sorted(d for d in glob.glob("runs/*") if os.path.exists(os.path.join(d, "summary.json")))[-1]

def dashboard(rd):
    c = json.load(open(os.path.join(rd, "summary.json")))
    secs, cc = c["seconds"], c["counts"]
    served = {k: cc.get(f"done {k}", 0) for k in COL}
    total = sum(served.values()); pre = sum(v for k, v in cc.items() if k.startswith("pre-make")); gave = cc.get("give up", 0)
    ev = {"start": [], "pre-make": [], "done": [], "give": []}
    for line in open(os.path.join(rd, "actions.log"), encoding="utf-8"):
        m = re.match(r"\[\s*([\d.]+)s\] (start|pre-make|done|give up) (\w+)", line)
        if m and m[3] in COL:
            ev[m[2].replace(" up", "")].append((float(m[1]), m[3]))
    kp = "".join(f"""<div class=card style="padding:20px 28px;width:340px"><div class=mono style="font-size:48px;font-weight:700;color:{col}">{v}</div><div style="font-size:17px;color:#9fb0d3;margin-top:2px">{l}</div></div>"""
                 for v, l, col in [(f"{secs:.0f} s", "one unattended round", "#7dd3fc"), (total, "orders served", "#86efac"), (pre, "items pre-made while idle", "#fcd34d"), (gave, "orders given up", "#fda4af")])
    mx = max(served.values()) or 1
    bars = "".join(f"""<div style="display:flex;align-items:center;gap:14px;margin:11px 0"><div style="width:140px;font-size:19px">{EMO[k]} {k}</div>
        <div style="flex:1;height:22px;border-radius:12px;background:#ffffff0d"><div style="width:{100 * v / mx:.0f}%;height:100%;border-radius:12px;background:linear-gradient(90deg,{COL[k]}88,{COL[k]})"></div></div>
        <div class=mono style="width:40px;font-size:19px;text-align:right">{v}</div></div>""" for k, v in sorted(served.items(), key=lambda kv: -kv[1]))
    # timeline svg
    TW, TH, L, R = 1410, 360, 120, 20
    rows = list(COL); x = lambda t: L + (TW - L - R) * t / (secs + 2); y = lambda k: 30 + rows.index(k) * 52
    sv = f"<svg width={TW} height={TH} viewBox='0 0 {TW} {TH}'>"
    for t in range(0, int(secs) + 1, 20):
        sv += f"<line x1={x(t):.0f} y1=10 x2={x(t):.0f} y2={TH - 36} stroke='#ffffff14'/><text x={x(t):.0f} y={TH - 12} fill='#64748b' font-size=14 text-anchor=middle>{t}s</text>"
    for k in rows:
        sv += f"<rect x={L} y={y(k) - 20} width={TW - L - R} height=40 rx=14 fill='#ffffff08'/><text x=10 y={y(k) + 6} fill='#cbd5f5' font-size=17>{EMO[k]} {k}</text>"
    for t, k in ev["pre-make"]: sv += f"<rect x={x(t) - 5:.0f} y={y(k) - 11} width=10 height=4 rx=2 fill='{COL[k]}' opacity=.55 />"
    for t, k in ev["start"]:    sv += f"<rect x={x(t) - 1.5:.0f} y={y(k) - 17} width=3 height=14 rx=1.5 fill='{COL[k]}' />"
    for t, k in ev["done"]:     sv += f"<circle cx={x(t):.0f} cy={y(k) + 8} r=6 fill='{COL[k]}' stroke='#080d1c' stroke-width=1.5 />"
    for t, k in ev["give"]:     sv += f"<g transform='translate({x(t):.0f},{y(k) + 8})' stroke='#fda4af' stroke-width=3 stroke-linecap=round><path d='M-6 -6L6 6M6 -6L-6 6'/></g>"
    sv += "</svg>"
    key = "<span class=chip>▍ order started</span> <span class=chip>▬ pre-made while idle</span> <span class=chip>● order served</span> <span class=chip style='color:#fda4af'>✕ gave up</span>"
    body = f"""<div style="position:absolute;left:64px;top:40px"><div class=h2>One unattended round</div><div class=sub style="font-size:18px">Measured from the bot's own log · every dot is a real action</div></div>
      <div style="position:absolute;left:64px;top:130px;display:flex;gap:20px">{kp}</div>
      <div class=card style="position:absolute;left:64px;top:290px;width:1472px;height:290px;padding:22px 30px"><div style="font-size:18px;color:#9fb0d3;margin-bottom:8px">Orders served per recipe</div>{bars.replace('margin:11px 0', 'margin:9px 0')}</div>
      <div class=card style="position:absolute;left:64px;top:606px;width:1472px;height:430px;padding:20px 0 0 30px"><div style="font-size:18px;color:#9fb0d3;margin-bottom:12px">Timeline · {key}</div>{sv}</div>"""
    render("round-dashboard", 1600, 1080, page(1600, 1080, body))

# ---------------------------------------------------------------- 4. order lifecycle
def lifecycle():
    steps = [("1", "Order appears", "icon seen in 2 consecutive frames", "#60a5fa"), ("2", "Start", "taps the recipe steps, or takes an item pre-made while idle", "#a78bfa"),
             ("3", "Wait", "estimated production time (short)", "#fbbf24"), ("4", "Deliver", "drag the item onto the customer’s bubble position", "#34d399")]
    cards = ""
    for i, (n, t, d, col) in enumerate(steps):
        cards += f"""<div class=card style="width:270px;height:210px;padding:24px;position:relative"><div class=mono style="font-size:15px;color:{col};font-weight:700">{n}</div>
          <div style="font-size:27px;font-weight:650;margin-top:4px">{t}</div><div style="font-size:16px;color:#9fb0d3;margin-top:10px;line-height:1.45">{d}</div>
          <div style="position:absolute;left:0;bottom:0;right:0;height:5px;border-radius:0 0 22px 22px;background:linear-gradient(90deg,{col},{col}00)"></div></div>"""
        if i < 3: cards += '<div style="width:30px;display:grid;place-items:center;color:#94a3c4;font-size:24px">→</div>'
    body = f"""<div style="position:absolute;left:64px;top:40px"><div class=h2>Life of an order</div><div class=sub style="font-size:18px">The screen is the source of truth: retry until the icon disappears — no fragile fixed timers</div></div>
      <div style="position:absolute;left:64px;top:150px;display:flex;align-items:center">{cards}
        <div style="margin-left:26px;width:300px;display:flex;flex-direction:column;gap:18px">
          <div class=card style="padding:20px 26px;border-color:#4ade8077;background:linear-gradient(160deg,#4ade8026,#4ade8008)"><div style="font-size:21px;font-weight:650;color:#86efac;white-space:nowrap">✓ Icon gone = served</div><div style="font-size:15px;color:#9fb0d3;margin-top:4px">job removed</div></div>
          <div class=card style="padding:20px 26px;border-color:#fb718577;background:linear-gradient(160deg,#fb718526,#fb718508)"><div style="font-size:21px;font-weight:650;color:#fda4af;white-space:nowrap">✕ Too many tries</div><div style="font-size:15px;color:#9fb0d3;margin-top:4px">give up, free the slot</div></div></div></div>
      <svg style="position:absolute;left:{64 + 3 * 300 + 30}px;top:106px" width=230 height=56 viewBox="0 0 250 56"><path d="M20 52 C20 6 210 6 210 52" fill=none stroke="#34d399" stroke-width=2.4 stroke-dasharray="7 7" stroke-linecap=round /><path d="M202 44l8 10 8-10" fill=none stroke="#34d399" stroke-width=2.4 stroke-linecap=round stroke-linejoin=round /></svg>
      <div style="position:absolute;left:{64 + 3 * 300 + 52}px;top:98px;font-size:15px;color:#6ee7b7;background:#080d1c;padding:0 10px">retry · rotate source location</div>"""
    render("lifecycle", 1600, 440, page(1600, 440, body))

if __name__ == "__main__":
    rd = run_dir()
    c = json.load(open(os.path.join(rd, "summary.json")))
    done = sum(v for k, v in c["counts"].items() if k.startswith("done") and k.split()[-1] in COL)
    hero([("0.5 s", "to connect", "#7dd3fc"), (f"{c['seconds']:.0f} s", "unattended round", "#c4b5fd"), (done, "orders served in it", "#86efac")])
    stations(); dashboard(rd); lifecycle()
