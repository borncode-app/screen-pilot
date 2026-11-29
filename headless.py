"""Headless backend: talk to the scrcpy server directly (no window, no mouse, no screen capture).

Frames: H.264 video socket decoded with PyAV in a background thread (latest frame kept).
Input : touch events on the control socket (32-byte inject-touch messages, see scrcpy app/tests/test_control_msg_serialize.c).
The scrcpy server version must match the bundled `scrcpy-server` file exactly (version is read from `scrcpy.exe --version`).
"""
import os, random, re, socket, struct, subprocess, threading, time
import cv2

DEFAULT_DIR = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Scrcpy GUI\resources\scrcpy")
REMOTE = "/data/local/tmp/scrcpy-server-screenpilot.jar"
FINGER = 2 ** 64 - 2                                   # "virtual finger" pointer id


def _recv_exact(s, n):
    buf = b""
    while len(buf) < n:
        chunk = s.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("scrcpy socket closed")
        buf += chunk
    return buf


class Headless:
    def __init__(self, serial=None, scrcpy_dir=None, max_size=1280):
        self.serial = serial
        self.dir = scrcpy_dir or os.environ.get("SCREEN_PILOT_SCRCPY_DIR") or DEFAULT_DIR
        self.max_size = max_size
        self.img = None
        self.W = self.H = None
        self.dead = None
        self.srv = self.vid = self.ctl = None
        self.port = None
        self.frames = 0
        self._lock = threading.Lock()

    # ---- adb helpers ----
    def _adb_cmd(self, *a):
        return ["adb"] + (["-s", self.serial] if self.serial else []) + list(a)

    def _adb(self, *a):
        return subprocess.run(self._adb_cmd(*a), capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)

    # ---- lifecycle ----
    def start(self, timeout=20):
        server = os.path.join(self.dir, "scrcpy-server")
        exe = os.path.join(self.dir, "scrcpy.exe")
        if not (os.path.exists(server) and os.path.exists(exe)):
            raise SystemExit(f"scrcpy not found in {self.dir} (set SCREEN_PILOT_SCRCPY_DIR to a folder with scrcpy.exe + scrcpy-server)")
        ver = re.search(r"scrcpy (\d+\.\d+(?:\.\d+)?)", subprocess.run([exe, "--version"], capture_output=True, text=True).stdout).group(1)
        with socket.socket() as probe:                      # pick a free local port
            probe.bind(("127.0.0.1", 0)); self.port = probe.getsockname()[1]
        scid = "%08x" % random.getrandbits(31)
        self._adb("push", server, REMOTE)
        self._adb("forward", f"tcp:{self.port}", f"localabstract:scrcpy_{scid}")
        self.srv = subprocess.Popen(
            self._adb_cmd("shell", f"CLASSPATH={REMOTE}", "app_process", "/", "com.genymobile.scrcpy.Server", ver,
                          f"scid={scid}", "log_level=info", "tunnel_forward=true", "audio=false", "control=true",
                          f"max_size={self.max_size}", "video_codec=h264", "send_device_meta=false", "cleanup=true"),
            stdin=subprocess.DEVNULL,                        # IMPORTANT: otherwise `adb shell` steals the console's keyboard input (input() never returns)
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.vid = self._connect(True)
        self.ctl = self._connect(False)
        self.vid.settimeout(30)
        threading.Thread(target=self._reader, daemon=True).start()
        t0 = time.time()
        while self.img is None:
            if self.dead:
                raise RuntimeError(f"video stream failed: {self.dead}")
            if time.time() - t0 > timeout:
                raise SystemExit("no video frame from the phone (is the screen on / unlocked?)")
            time.sleep(0.05)

    def _connect(self, first):
        for _ in range(80):
            try:
                s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
                if first:
                    _recv_exact(s, 1)                       # dummy byte: the server really is there
                return s
            except (OSError, ConnectionError):
                time.sleep(0.25)
        out = self.srv.stdout.read() if self.srv.poll() is not None else "(server still running)"
        raise SystemExit("could not connect to the scrcpy server on the phone:\n" + out)

    def stop(self):
        for s in (self.vid, self.ctl):
            try:
                if s: s.close()
            except Exception:
                pass
        try:
            if self.srv: self.srv.terminate()
            if self.port: self._adb("forward", "--remove", f"tcp:{self.port}")
            self._adb("shell", "rm", "-f", REMOTE)
        except Exception:
            pass

    # ---- video ----
    def _reader(self):
        import av
        codec = av.CodecContext.create("h264", "r")
        try:
            _recv_exact(self.vid, 4)                        # codec id
            config = b""
            while True:
                hdr = _recv_exact(self.vid, 12)
                if hdr[0] & 0x80:                           # session packet: new video size
                    self.W, self.H = struct.unpack(">II", hdr[4:12]); continue
                flags, size = struct.unpack(">QI", hdr)
                payload = _recv_exact(self.vid, size)
                if flags & (1 << 62):                       # config packet: merge into the next one (like scrcpy)
                    config = payload; continue
                if config:
                    payload, config = config + payload, b""
                try:
                    decoded = codec.decode(av.Packet(payload))
                except av.error.InvalidDataError:
                    continue
                for f in decoded:
                    img = f.to_ndarray(format="bgr24")
                    if img.shape[1] != 1280 or img.shape[0] != 576:
                        img = cv2.resize(img, (1280, 576))
                    with self._lock:
                        self.img = img; self.frames += 1
        except Exception as e:                              # socket closed / server died
            self.dead = e

    def frame(self):
        """latest decoded frame as 1280x576 BGR (the same picture the window backend produces)."""
        if self.dead:
            raise RuntimeError(f"scrcpy stream ended: {self.dead}")
        with self._lock:
            return self.img.copy()

    # ---- input ----
    def _touch(self, action, p, pressure):
        x = min(max(int(p[0] * self.W), 0), self.W - 1)
        y = min(max(int(p[1] * self.H), 0), self.H - 1)
        # type=2 inject touch | action 0 down 1 up 2 move | pointer id | x y | screen w h | pressure | action_button | buttons
        self.ctl.sendall(struct.pack(">BBQIIHHHII", 2, action, FINGER, x, y, self.W, self.H, pressure, 0, 0))

    def tap(self, p, hold=0.03):
        self._touch(0, p, 0xFFFF); time.sleep(hold); self._touch(1, p, 0)

    def drag(self, a, b, dur, check=lambda: None, steps=8):
        self._touch(0, a, 0xFFFF); time.sleep(0.03)
        try:
            for i in range(1, steps + 1):
                check()
                self._touch(2, (a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps), 0xFFFF)
                time.sleep(dur / steps)
            time.sleep(0.03)
        finally:
            self._touch(1, b, 0)                            # always lift the finger, even when stopped
