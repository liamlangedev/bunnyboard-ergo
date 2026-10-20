#!/usr/bin/env python3
"""GUI switch tester for bunnyboard — shows pressed switches S1..S28 on the PCB layout."""
import fcntl, os, select, struct, sys, tkinter as tk

EV_KEY, EV_SYN = 1, 0
BTN_JOYSTICK, BTN_TRIGGER_HAPPY = 0x120, 0x2C0
INPUT_EVENT = struct.Struct("@llHHi")

# Switch positions (x, y, rotation_deg) in mm, from the KiCad PCB
POSITIONS = {
    1: (-98.0, -9.2, 0.0), 2: (-79.0, -19.1, 0.0), 3: (-60.0, -18.0, 0.0),
    4: (-41.0, -9.2, 0.0), 5: (-22.0, -9.2, 0.0), 6: (22.0, -9.2, 0.0),
    7: (41.0, -9.2, 0.0), 8: (60.0, -18.0, 0.0), 9: (79.0, -19.1, 0.0),
    10: (98.0, -9.2, 0.0), 11: (115.5, -9.2, 0.0), 12: (-98.0, 8.8, 0.0),
    13: (-79.0, -1.1, 0.0), 14: (-60.0, 0.0, 0.0), 15: (-41.0, 8.8, 0.0),
    16: (-22.0, 8.8, 0.0), 17: (22.0, 8.8, 0.0), 18: (41.0, 8.8, 0.0),
    19: (60.0, 0.0, 0.0), 20: (79.0, -1.1, 0.0), 21: (98.0, 8.8, 0.0),
    22: (115.5, 8.8, 0.0), 23: (-60.0, 44.7, -3.0), 24: (-41.0, 41.0, -3.0),
    25: (-22.0, 45.0, -3.0), 26: (22.0, 45.0, 3.0), 27: (41.0, 41.0, 3.0),
    28: (60.0, 44.7, 3.0)
}

CODE_TO_SWITCH = {
    (BTN_JOYSTICK + i if i < 16 else BTN_TRIGGER_HAPPY + (i - 16)): i + 1
    for i in range(28)
}

def _ioc(d, t, n, s): return (d << 30) | (s << 16) | (ord(t) << 8) | n
def _bit(buf, code): return bool(buf[code >> 3] & (1 << (code & 7)))

EVIOCGNAME = lambda sz: _ioc(2, "E", 0x06, sz)
EVIOCGID = _ioc(2, "E", 0x02, 8)
EVIOCGBIT = lambda ev, sz: _ioc(2, "E", 0x20 + ev, sz)

def find_joystick():
    import glob
    for path in sorted(glob.glob("/dev/input/event*"), key=lambda p: int(p.rsplit("event", 1)[1])):
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            v, p = struct.unpack("HHHH", fcntl.ioctl(fd, EVIOCGID, b"\0" * 8))[1:3]
            keys = fcntl.ioctl(fd, EVIOCGBIT(EV_KEY, 128), b"\0" * 128)
            os.close(fd)
            if (v, p) == (0xFEED, 0x0000) and _bit(keys, BTN_JOYSTICK):
                return path
        except OSError:
            continue
    return None

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("bunnyboard switch tester")
        self.geometry("900x500")
        self.canvas = tk.Canvas(self, bg="white")
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.status = tk.Label(self, text="held: -", font=("monospace", 12), anchor="w", bg="#f0f0f0")
        self.status.pack(side=tk.BOTTOM, fill=tk.X)

        self.dev = find_joystick()
        if not self.dev:
            self.status.config(text="ERROR: no bunnyboard joystick found", fg="red")
            self.fd = None
        else:
            self.fd = os.open(self.dev, os.O_RDONLY | os.O_NONBLOCK)
            self.status.config(text=f"listening on {self.dev}")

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

        for s, (x_mm, y_mm, rot) in POSITIONS.items():
            x = x_off + x_mm * scale
            y = y_off + y_mm * scale
            sz = 16 * scale
            col = "#4ade80" if s in self.held else "#d1d5db"
            r = self.canvas.create_rectangle(x - sz / 2, y - sz / 2, x + sz / 2, y + sz / 2,
                                             fill=col, outline="#6b7280", width=1, tags=f"s{s}")
            self.canvas.create_text(x, y, text=f"S{s}", font=("sans", int(max(8, sz / 3))), tags=f"s{s}")
            self.rects[s] = r

    def poll(self):
        if self.fd is not None:
            try:
                data = os.read(self.fd, INPUT_EVENT.size * 64)
                for off in range(0, len(data) - INPUT_EVENT.size + 1, INPUT_EVENT.size):
                    _, _, typ, code, val = INPUT_EVENT.unpack_from(data, off)
                    if typ != EV_KEY:
                        continue
                    s = CODE_TO_SWITCH.get(code)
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
            col = "#4ade80" if s in self.held else "#d1d5db"
            self.canvas.itemconfig(self.rects[s], fill=col)
        held_text = " ".join(f"S{x}" for x in sorted(self.held)) if self.held else "-"
        self.status.config(text=f"held: {held_text}")

if __name__ == "__main__":
    app = App()
    app.mainloop()
