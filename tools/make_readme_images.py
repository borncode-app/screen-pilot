"""Generate the README figures (no game artwork: schematics + charts from the bot's own run logs).

  python tools/make_readme_images.py [runs/<timestamp>]     # default: the newest run that has a summary.json
Needs matplotlib. Writes docs/img/*.png. Run from the repository root.
"""
import json, os, re, sys, glob
os.environ["SCREEN_PILOT_BOOTSTRAP"] = "1"
sys.path.insert(0, os.getcwd())
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle, Circle, FancyArrowPatch
import bot

OUT = os.path.join("docs", "img"); os.makedirs(OUT, exist_ok=True)
BG, FG, MUTED = "#0f172a", "#e2e8f0", "#64748b"
COL = dict(burger="#f59e0b", pizza="#ef4444", cola="#38bdf8", icecream="#f472b6", fries="#fde047", chicken="#fb923c")

# ---------- 1. perception + stations schematic ----------
def schematic():
    fig, ax = plt.subplots(figsize=(12.8, 5.9), dpi=110)
    fig.patch.set_facecolor(BG); ax.set_facecolor(BG)
    ax.set_xlim(0, 1); ax.set_ylim(1, 0); ax.axis("off")
    ax.add_patch(Rectangle((0.01, 0.02), 0.98, 0.96, fill=False, ec=MUTED, lw=1.5))
    # order band
    ax.add_patch(Rectangle((0.078, 0.07), 0.782, 0.40, fill=False, ec="#22c55e", lw=1.4, ls="--"))
    ax.text(0.855, 0.462, "perception band: order icons found by template matching (~54 ms per loop)", color="#22c55e", fontsize=8, ha="right", va="bottom")
    bubbles = [(0.43, ["pizza"]), (0.60, ["burger", "cola"]), (0.78, ["chicken", "fries"])]
    for bx, items in bubbles:
        cx = bx - bot.CUSTOMER_DX
        ax.add_patch(Circle((cx, 0.27), 0.028, fc="#334155", ec=MUTED))
        ax.text(cx, 0.335, "customer", color=MUTED, fontsize=7, ha="center")
        ax.add_patch(FancyBboxPatch((bx - 0.022, 0.09), 0.044, 0.07 * (len(items) + 0.4), boxstyle="round,pad=0.004", fc="#1e293b", ec="#475569"))
        for k, it in enumerate(items):
            ax.add_patch(Rectangle((bx - 0.012, 0.105 + 0.065 * k), 0.024, 0.05, fc=COL[it], ec="none"))
            ax.text(bx + 0.028, 0.13 + 0.065 * k, it, color=FG, fontsize=8, va="center")
    # stations
    groups = dict(
        burger=["bun", "lettuce", "tomato", "meat", "grill", "burger_src"],
        pizza=["onion", "sausage", "tray", "pizza_src"],
        fries=["raw_potato", "fryer_fries", "fries_src"],
        chicken=["raw_chicken", "fryer_chicken", "chicken_src"],
        cola=["cola", "cola_src"], icecream=["ice", "ice_src"])
    label = dict(bun="bun", lettuce="veg", tomato="tomato", meat="meat", grill="grill", burger_src="plate", onion="onion", sausage="sausage",
                 tray="tray", pizza_src="oven", raw_potato="raw potato", fryer_fries="fryer", fries_src="fries box", raw_chicken="raw chicken", fryer_chicken="fryer",
                 chicken_src="plate", cola="machine", cola_src="cup", ice="machine", ice_src="cone")
    for g, keys in groups.items():
        for k in keys:
            pts = bot.S[k] if isinstance(bot.S[k], list) else [bot.S[k]]
            for (x, y) in pts:
                ax.add_patch(FancyBboxPatch((x - 0.022, y - 0.03), 0.044, 0.06, boxstyle="round,pad=0.003", fc=COL[g], alpha=0.85, ec="none"))
            x, y = pts[0]
            ax.text(x, y + 0.055, label[k], color=FG, fontsize=6.5, ha="center", va="top")
    # serving drags
    for (sx, sy), bx in [(bot.S["burger_src"][0], 0.60), (bot.S["pizza_src"][0], 0.43), (bot.S["cola_src"], 0.60), (bot.S["fries_src"], 0.78)]:
        ax.add_patch(FancyArrowPatch((sx, sy - 0.03), (bx - bot.CUSTOMER_DX, 0.30), arrowstyle="-|>", mutation_scale=12, color="#e2e8f0", lw=1.1, alpha=0.7,
                                     connectionstyle="arc3,rad=0.12"))
    ax.set_title("Perception and stations (schematic): serving = drag the finished item onto the customer (customer x = bubble x - 0.085)",
                 color=FG, fontsize=9.5, loc="left")
    ax.text(0.99, 0.985, "normalized game picture - no game artwork", color=MUTED, fontsize=7, ha="right", va="bottom")
    handles = [plt.Line2D([0], [0], marker="s", ls="", color=c, label=k) for k, c in COL.items()]
    ax.legend(handles=handles, loc="upper center", ncol=6, frameon=False, labelcolor=FG, fontsize=8, bbox_to_anchor=(0.5, 0.0))
    fig.savefig(os.path.join(OUT, "stations-schematic.png"), facecolor=BG, bbox_inches="tight"); plt.close(fig)

# ---------- 2. timeline + 3. counts from a real run ----------
def run_dir():
    if len(sys.argv) > 1: return sys.argv[1]
    runs = sorted(d for d in glob.glob("runs/*") if os.path.exists(os.path.join(d, "summary.json")))
    return runs[-1]

def timeline(rd):
    ev = {"start": [], "pre-make": [], "done": [], "give": []}
    for line in open(os.path.join(rd, "actions.log"), encoding="utf-8"):
        m = re.match(r"\[\s*([\d.]+)s\] (start|pre-make|done|give up) (\w+)", line)
        if m:
            t, kind, item = float(m[1]), m[2].replace(" up", ""), m[3]
            if item in COL: ev[kind].append((t, item))
    items = list(COL)
    fig, ax = plt.subplots(figsize=(12.8, 3.8), dpi=110)
    fig.patch.set_facecolor(BG); ax.set_facecolor(BG)
    style = {"start": ("|", "orders started", 1.0), "pre-make": ("_", "pre-made while idle", 0.9), "done": ("o", "order served", 1.0), "give": ("x", "gave up", 1.0)}
    for kind, pts in ev.items():
        mk, lab, a = style[kind]
        ax.scatter([t for t, _ in pts], [items.index(i) + (0.18 if kind == "done" else 0) for _, i in pts], marker=mk, s=38 if kind != "done" else 22,
                   c=[COL[i] for _, i in pts] if kind != "give" else "#f8fafc", alpha=a, label=lab, linewidths=1.3)
    ax.set_yticks(range(len(items))); ax.set_yticklabels(items, color=FG); ax.invert_yaxis()
    ax.tick_params(colors=FG); ax.set_xlabel("seconds into the round", color=FG)
    for s in ax.spines.values(): s.set_color(MUTED)
    ax.grid(axis="x", color="#1e293b"); ax.set_title("Example round: what the scheduler did, per recipe (from actions.log)", color=FG, fontsize=11, loc="left")
    leg = ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=4, frameon=False, fontsize=8)
    for t in leg.get_texts(): t.set_color(FG)
    fig.savefig(os.path.join(OUT, "round-timeline.png"), facecolor=BG, bbox_inches="tight"); plt.close(fig)

def counts(rd):
    c = json.load(open(os.path.join(rd, "summary.json")))
    secs, cc = c["seconds"], c["counts"]
    done = {k: cc.get(f"done {k}", 0) for k in COL}
    fig, ax = plt.subplots(figsize=(6.4, 3.4), dpi=110)
    fig.patch.set_facecolor(BG); ax.set_facecolor(BG)
    names = sorted(done, key=done.get)
    ax.barh(names, [done[n] for n in names], color=[COL[n] for n in names])
    for i, n in enumerate(names): ax.text(done[n] + 0.3, i, str(done[n]), color=FG, va="center", fontsize=9)
    ax.tick_params(colors=FG); [s.set_color(MUTED) for s in ax.spines.values()]
    ax.set_title(f"Orders served in one {secs:.0f} s round (unattended)", color=FG, fontsize=11, loc="left")
    ax.set_xlim(0, max(max(done.values()), 1) * 1.18)
    fig.savefig(os.path.join(OUT, "round-orders.png"), facecolor=BG, bbox_inches="tight"); plt.close(fig)

schematic(); rd = run_dir(); timeline(rd); counts(rd)
print("wrote", sorted(os.listdir(OUT)), "from", rd)
