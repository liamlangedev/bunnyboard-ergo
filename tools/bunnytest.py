#!/usr/bin/env python3
"""Direct keyboard-event tester for bunnyboard: shows S1-S28 pressed in real time."""
import fcntl, os, struct, sys, tkinter as tk, glob

EV_KEY, EV_SYN = 1, 0
INPUT_EVENT = struct.Struct("@llHHi")

# matrix_test keymap sends: row0=A-K, row1=L-V, row2=W-Z/1-2
# KEY_A=30, KEY_B=48, ...; see linux/input-event-codes.h
KEYMAP = {
    30: 1,  48: 2,  46: 3,  32: 4,  18: 5,  33: 6,  34: 7,  35: 8,  23: 9,  36: 10, 37: 11,  # A-K
    38: 12, 50: 13, 49: 14, 24: 15, 25: 16, 16: 17, 19: 18, 31: 19, 20: 20, 22: 21, 47: 22,  # L-V
    17: 23, 45: 24, 21: 25, 44: 26, 2: 27, 3: 28  # W-Z, 1-2
}

POSITIONS = {
    1: (-98.0, -9.2), 2: (-79.0, -19.1), 3: (-60.0, -18.0), 4: (-41.0, -9.2), 5: (-22.0, -9.2),
    6: (22.0, -9.2), 7: (41.0, -9.2), 8: (60.0, -18.0), 9: (79.0, -19.1), 10: (98.0, -9.2),
    11: (115.5, -9.2), 12: (-98.0, 8.8), 13: (-79.0, -1.1), 14: (-60.0, 0.0), 15: (-41.0, 8.8),
    16: (-22.0, 8.8), 17: (22.0, 8.8), 18: (41.0, 8.8), 19: (60.0, 0.0), 20: (79.0, -1.1),
    21: (98.0, 8.8), 22: (115.5, 8.8), 23: (-60.0, 44.7), 24: (-41.0, 41.0), 25: (-22.0, 45.0),
    26: (22.0, 45.0), 27: (41.0, 41.0), 28: (60.0, 44.7)
}

def _ioc(d, t, n, s): return (d << 30) | (s << 16) | (ord(t) << 8) | n
def _bit(buf, code): return bool(buf[code >> 3] & (1 << (code & 7)))

EVIOCGID = _ioc(2, "E", 0x02, 8)
EVIOCGBIT = lambda ev, sz: _ioc(2, "E", 0x20 + ev, sz)

def find_keyboard():
    for path in sorted(glob.glob("/dev/input/event*"), key=lambda p: int(p.rsplit("event", 1)[1])):
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            v, p = struct.unpack("HHHH", fcntl.ioctl(fd, EVIOCGID, b"\0" * 8))[1:3]
            keys = fcntl.ioctl(fd, EVIOCGBIT(EV_KEY, 128), b"\0" * 128)
            os.close(fd)
            if (v, p) == (0xFEED, 0x0000) and _bit(keys, 30):  # KEY_A
                return path
        except OSError:
            continue
    return None

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("bunnyboard keyboard tester")
        self.geometry("950x520")
        self.canvas = tk.Canvas(self, bg="#0a0d12")
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.status = tk.Label(self, text="held: -", font=("monospace", 13), anchor="w", bg="#161d2b", fg="#e0e4e9")
        self.status.pack(side=tk.BOTTOM, fill=tk.X, ipady=6)

        self.dev = find_keyboard()
        if not self.dev:
            self.status.config(text="ERROR: no bunnyboard keyboard found (feed:0000)", fg="#e9a568")
            self.fd = None
        else:
            self.fd = os.open(self.dev, os.O_RDONLY | os.O_NONBLOCK)
            self.status.config(text=f"listening on {self.dev} — press switches now")

        self.held = set()
        self.rects = {}
        self.bind("<Configure>", self.redraw)
        self.after(10, self.poll)

    def redraw(self, event=None):
        self.canvas.delete("all")
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if w < 10 or h < 10:
            return
        xs = [p[0] for p in POSITIONS.values()]
        ys = [p[1] for p in POSITIONS.values()]
        x_min, x_max = min(xs) - 10, max(xs) + 10
        y_min, y_max = min(ys) - 10, max(ys) + 10
        scale = min((w - 40) / (x_max - x_min), (h - 80) / (y_max - y_min))
        x_off, y_off = w / 2, (h - 40) / 2

        for s, (x_mm, y_mm) in POSITIONS.items():
            x = x_off + x_mm * scale
            y = y_off + y_mm * scale
            sz = 17 * scale
            col = "#38bdf8" if s in self.held else "#1e2636"
            outline = "#38bdf8" if s in self.held else "#525f70"
            r = self.canvas.create_rectangle(x - sz / 2, y - sz / 2, x + sz / 2, y + sz / 2,
                                             fill=col, outline=outline, width=2, tags=f"s{s}")
            txt_col = "#0a0d12" if s in self.held else "#9ca3af"
            self.canvas.create_text(x, y, text=f"S{s}", fill=txt_col, font=("sans-serif", int(max(9, sz / 2.8))), tags=f"s{s}")
            self.rects[s] = r

    def poll(self):
        if self.fd is not None:
            try:
                data = os.read(self.fd, INPUT_EVENT.size * 64)
                for off in range(0, len(data) - INPUT_EVENT.size + 1, INPUT_EVENT.size):
                    _, _, typ, code, val = INPUT_EVENT.unpack_from(data, off)
                    if typ != EV_KEY:
                        continue
                    s = KEYMAP.get(code)
                    if s is None:
                        continue
                    if val == 1 and s not in self.held:
                        self.held.add(s)
                        self.update_switch(s)
                    elif val == 0 and s in self.held:
                        self.held.discard(s)
                        self.update_switch(s)
            except OSError:
                pass
        self.after(10, self.poll)

    def update_switch(self, s):
        if s in self.rects:
            col = "#38bdf8" if s in self.held else "#1e2636"
            outline = "#38bdf8" if s in self.held else "#525f70"
            txt_col = "#0a0d12" if s in self.held else "#9ca3af"
            self.canvas.itemconfig(self.rects[s], fill=col, outline=outline)
            for item in self.canvas.find_withtag(f"s{s}"):
                if self.canvas.type(item) == "text":
                    self.canvas.itemconfig(item, fill=txt_col)
        held_text = " ".join(f"S{x}" for x in sorted(self.held)) if self.held else "-"
        self.status.config(text=f"held: {held_text}")

if __name__ == "__main__":
    app = App()
    app.mainloop()
