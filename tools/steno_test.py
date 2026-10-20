#!/usr/bin/env python3
"""Quick steno test - shows which switches work via Gemini PR serial output."""
import sys, serial, time

STENO_MAP = {
    0x01: "S1/S23",  # both N1 (left/right #)
    0x02: "S2", 0x04: "S3", 0x08: "S4", 0x10: "S5", 0x20: "S6",
    0x40: "S7", 0x80: "S8", 0x100: "S9", 0x200: "S10", 0x400: "S11",
    0x800: "S12", 0x1000: "S13", 0x2000: "S14", 0x4000: "S15",
    0x8000: "S16", 0x10000: "S17", 0x20000: "S18", 0x40000: "S19",
    0x80000: "S20", 0x100000: "S21", 0x200000: "S22",
    0x400000: "S24", 0x800000: "S25", 0x1000000: "S26",
    0x2000000: "S27", 0x4000000: "S28"
}

def find_port():
    import glob
    for p in glob.glob('/dev/ttyACM*'):
        return p
    print("kein ttyACM* gefunden")
    sys.exit(1)

port = find_port()
print(f"listening on {port}...")
ser = serial.Serial(port, 9600, timeout=1)

while True:
    if ser.read(1) != b'\x80': continue
    data = ser.read(5)
    if len(data) < 5: continue
    chord = int.from_bytes(data[:4], 'big')
    if chord == 0: continue
    pressed = [s for bit, s in STENO_MAP.items() if chord & bit]
    print(f"chord: {' '.join(pressed)}")
    sys.stdout.flush()
