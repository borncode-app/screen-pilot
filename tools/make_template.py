"""Save a template crop from the live scrcpy window.

  python tools/make_template.py burger 746 137      # name, x, y = CENTRE of the icon in the 1280x576 picture (see `python bot.py shot`)
  python tools/make_template.py hud 545 23 --size 38
Writes templates/<name>.png (default 44x44). Needed names: burger pizza cola chicken icecream fries hud start_btn.
Run from the repository root.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["SCREEN_PILOT_BOOTSTRAP"] = "1"
import cv2
import bot

name, x, y = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
size = int(sys.argv[sys.argv.index("--size") + 1]) if "--size" in sys.argv else 44
img = bot.grab() if bot.os.path.exists(bot.CALIB) else sys.exit("run `python bot.py calib` first")
h = size // 2
os.makedirs("templates", exist_ok=True)
cv2.imwrite(os.path.join("templates", name + ".png"), img[y - h:y + h, x - h:x + h])
print("saved templates/%s.png" % name)
