#!/usr/bin/env python3
"""Read bunnyboard GPIO reporter: each letter = one Pico GPIO held LOW."""
import fcntl, os, struct, glob, sys, time

EV_KEY = 1
INPUT_EVENT = struct.Struct("@llHHi")

LETTER_TO_GP = {
    30: "GP0", 48: "GP1", 46: "GP2", 32: "GP3", 18: "GP4", 33: "GP5",
    34: "GP6", 35: "GP7", 23: "GP8", 36: "GP9", 37: "GP10", 38: "GP11",
    50: "GP12", 49: "GP13", 24: "GP14", 25: "GP15", 16: "GP16", 19: "GP17",
    31: "GP18", 20: "GP19", 22: "GP20", 47: "GP21", 17: "GP22", 45: "GP26",
    21: "GP27", 44: "GP28",
}

def _ioc(d, t, n, s): return (d << 30) | (s << 16) | (ord(t) << 8) | n
def _bit(buf, code): return bool(buf[code >> 3] & (1 << (code & 7)))
EVIOCGID = _ioc(2, "E", 0x02, 8)
EVIOCGBIT = lambda ev, sz: _ioc(2, "E", 0x20 + ev, sz)

def find_devices():
    out = []
    for path in sorted(glob.glob("/dev/input/event*"), key=lambda p: int(p.rsplit("event", 1)[1])):
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            v, p = struct.unpack("HHHH", fcntl.ioctl(fd, EVIOCGID, b"\0" * 8))[1:3]
            keys = fcntl.ioctl(fd, EVIOCGBIT(EV_KEY, 128), b"\0" * 128)
            os.close(fd)
            if (v, p) == (0xFEED, 0x0000):
                out.append(path)
        except OSError:
            continue
    return out

def main():
    devs = find_devices()
    if not devs:
        print("NO bunnyboard device found", flush=True)
        return 1
    print(f"listening: {devs}", flush=True)
    fds = {}
    for d in devs:
        fds[os.open(d, os.O_RDONLY | os.O_NONBLOCK)] = d

    held = {}
    deadline = time.time() + float(sys.argv[1]) if len(sys.argv) > 1 else None
    while deadline is None or time.time() < deadline:
        for fd in list(fds):
            try:
                data = os.read(fd, INPUT_EVENT.size * 64)
            except OSError:
                continue
            for off in range(0, len(data) - INPUT_EVENT.size + 1, INPUT_EVENT.size):
                _, _, typ, code, val = INPUT_EVENT.unpack_from(data, off)
                if typ != EV_KEY or code not in LETTER_TO_GP:
                    continue
                gp = LETTER_TO_GP[code]
                if val == 1:
                    held[code] = gp
                    print(f"DOWN {gp}", flush=True)
                elif val == 0:
                    held.pop(code, None)
                    print(f"UP   {gp}", flush=True)
        time.sleep(0.01)
    print("HELD AT END:", sorted(held.values()), flush=True)
    return 0

if __name__ == "__main__":
    sys.exit(main())
