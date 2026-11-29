"""Headless probe: talk to the scrcpy 4.x server directly (no window, no mouse).

  python tools/headless_probe.py                    # connect, decode ~60 frames, print timings, save probe_frame.png
  python tools/headless_probe.py --tap 0.5 0.5      # also send ONE tap (normalized x y) after the first frame
  python tools/headless_probe.py --serial <adb serial> --frames 120 --max-size 1280

Uses the scrcpy-server bundled with Scrcpy GUI and the documented socket protocol (video socket, then control socket).
Needs: pip install av opencv-python-headless numpy.  Writes tools/_probe/ (ignored by git).
"""
import argparse, os, random, re, socket, struct, subprocess, sys, time
import cv2, numpy as np

GUI = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Scrcpy GUI\resources\scrcpy")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_probe")
ap = argparse.ArgumentParser()
ap.add_argument("--serial"); ap.add_argument("--port", type=int, default=27199)
ap.add_argument("--frames", type=int, default=60); ap.add_argument("--max-size", type=int, default=1280)
ap.add_argument("--tap", nargs=2, type=float, metavar=("X", "Y"))
ap.add_argument("--server", default=os.path.join(GUI, "scrcpy-server"))
args = ap.parse_args()
os.makedirs(OUT, exist_ok=True)

def adb(*a, **kw):
    cmd = ["adb"] + (["-s", args.serial] if args.serial else []) + list(a)
    return subprocess.run(cmd, capture_output=True, text=True, **kw)

ver = re.search(r"scrcpy (\d+\.\d+(?:\.\d+)?)", subprocess.run([os.path.join(GUI, "scrcpy.exe"), "--version"], capture_output=True, text=True).stdout).group(1)
print("server/client version:", ver)
scid = "%08x" % random.getrandbits(31)
REMOTE = "/data/local/tmp/scrcpy-server-probe.jar"
print(adb("push", args.server, REMOTE).stdout.strip()[-80:])
adb("forward", f"tcp:{args.port}", f"localabstract:scrcpy_{scid}")
srv = subprocess.Popen(
    ["adb"] + (["-s", args.serial] if args.serial else []) +
    ["shell", f"CLASSPATH={REMOTE}", "app_process", "/", "com.genymobile.scrcpy.Server", ver, f"scid={scid}",
     "log_level=info", "tunnel_forward=true", "audio=false", "control=true", f"max_size={args.max_size}",
     "video_codec=h264", "send_device_meta=false", "cleanup=true"],
    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

def recv_exact(s, n):
    buf = b""
    while len(buf) < n:
        chunk = s.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("socket closed")
        buf += chunk
    return buf

def connect(first):
    for _ in range(60):
        try:
            s = socket.create_connection(("127.0.0.1", args.port), timeout=5)
            if first:
                recv_exact(s, 1)               # dummy byte: proves the server is really there
            return s
        except (OSError, ConnectionError):
            time.sleep(0.25)
    raise SystemExit("could not connect to the server. server output:\n" + (srv.stdout.read() if srv.poll() is not None else "(still running)"))

t0 = time.time()
vid = connect(True)
ctl = connect(False)
print(f"connected in {time.time() - t0:.2f}s")
vid.settimeout(10)

import av
codec = av.CodecContext.create("h264", "r")
codec_id = recv_exact(vid, 4)
print("codec id:", codec_id)
W = H = None
frames, last, t_first, tap_sent, config = [], None, None, False, b""

def touch(action, x, y, pressure):
    # type=2 inject touch | action 0 down 1 up 2 move | pointer id | x y | screen w h | pressure | action_button | buttons
    ctl.sendall(struct.pack(">BBQIIHHHII", 2, action, 2 ** 64 - 2, x, y, W, H, pressure, 0, 0))

try:
    while len(frames) < args.frames:
        hdr = recv_exact(vid, 12)
        if hdr[0] & 0x80:                                # session packet: new video size
            W, H = struct.unpack(">II", hdr[4:12]); print("video size:", W, "x", H); continue
        pts_flags, size = struct.unpack(">QI", hdr)
        payload = recv_exact(vid, size)
        if pts_flags & (1 << 62):                         # config packet (SPS/PPS): merge into the next packet like scrcpy does
            config = payload; continue
        if config:
            payload, config = config + payload, b""
        try:
            decoded = codec.decode(av.Packet(payload))
        except av.error.InvalidDataError:
            continue
        for f in decoded:
            img = f.to_ndarray(format="bgr24")
            now = time.time(); t_first = t_first or now; frames.append(now); last = img
            if len(frames) == 1:
                print(f"first frame after {now - t0:.2f}s, shape {img.shape}")
                if args.tap and W:
                    x, y = int(args.tap[0] * W), int(args.tap[1] * H)
                    t_tap = time.time(); touch(0, x, y, 0xFFFF); time.sleep(0.05); touch(1, x, y, 0)
                    print(f"tap sent at ({x},{y}) in {1000 * (time.time() - t_tap):.1f} ms (incl. 50 ms hold)")
    span = frames[-1] - frames[0]
    print(f"{len(frames)} frames, {len(frames) / span:.1f} fps over {span:.2f}s (server only sends frames when the screen changes)")
    cv2.imwrite(os.path.join(OUT, "probe_frame.png"), last); print("saved", os.path.join(OUT, "probe_frame.png"))
finally:
    for s in (vid, ctl):
        try: s.close()
        except Exception: pass
    srv.terminate(); adb("forward", "--remove", f"tcp:{args.port}"); adb("shell", "rm", "-f", REMOTE)
    print("cleaned up")
