#!/usr/bin/env python3
"""bunny_live — live dashboard for the Bunnyboard.

Reads the board's raw HID reports and serves a self-updating web page.

    python3 bunny_live.py [--port 8765]

Open http://127.0.0.1:8765/

The page streams events over SSE, so it never needs a manual refresh and
survives unplugging/replugging the board.
"""
import argparse
import glob
import json
import os
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HIDRAW_GLOB = '/dev/input/by-id/*bunny*hidraw'
EVDEV_GLOB = '/dev/input/by-id/*bunny*event*'
VERSION = '2026-10-18.3'

MOD_CTRL = 0x01
MOD_ALT = 0x04

MATRIX_PINS = {1: 'Column 0', 2: 'Column 1', 12: 'Column 2', 13: 'Column 3',
               14: 'Column 4', 16: 'Column 5', 17: 'Column 6', 18: 'Column 7',
               26: 'Column 8', 27: 'Column 9', 28: 'Column 10',
               4: 'Row 0', 9: 'Row 1', 15: 'Row 2'}

# HID usages: F8=0x41, F9=0x42, F10=0x43, F11=0x44, F12=0x45, F13=0x68.
# The firmware uses F8/F10 as self-test results, F11 as scan-loop proof,
# F12 as boot marker, and F13+ as the pin encoding.
KEY_NAMES = {
    0x41: 'F8', 0x42: 'F9', 0x43: 'F10', 0x44: 'F11', 0x45: 'F12',
    0x68: 'F13', 0x69: 'F14', 0x6A: 'F15', 0x6B: 'F16', 0x6C: 'F17',
    0x6D: 'F18', 0x6E: 'F19', 0x6F: 'F20', 0x70: 'F21', 0x71: 'F22',
    0x72: 'F23', 0x73: 'F24',
    0x04: 'A', 0x05: 'B', 0x06: 'C', 0x07: 'D', 0x08: 'E', 0x09: 'F',
    0x0A: 'G', 0x0B: 'H', 0x0C: 'I', 0x0D: 'J', 0x0E: 'K', 0x0F: 'L',
    0x10: 'M', 0x11: 'N', 0x12: 'O', 0x13: 'P', 0x14: 'Q', 0x15: 'R',
    0x16: 'S', 0x17: 'T', 0x18: 'U', 0x19: 'V', 0x1A: 'W', 0x1B: 'X',
    0x1C: 'Y', 0x1D: 'Z', 0x1E: '1', 0x1F: '2', 0x27: '0', 0x28: 'Enter',
    0x29: 'Esc', 0x2C: 'Space',
}

STATE = {
    'connected': False,
    'device': None,
    'firmware_alive': False,
    'selftest': None,
    'scan_loop': False,
    'pins': {},
    'events': [],
    'last_pin': None,
    'updated': time.time(),
}
LOCK = threading.Lock()
SUBSCRIBERS = []


def publish(kind, **payload):
    entry = {'t': time.strftime('%H:%M:%S'), 'kind': kind, **payload}
    with LOCK:
        STATE['events'].append(entry)
        del STATE['events'][:-200]
        STATE['updated'] = time.time()
    for q in list(SUBSCRIBERS):
        try:
            q.put_nowait(entry)
        except queue.Full:
            pass


def open_hidraw():
    out = []
    for p in sorted(glob.glob(HIDRAW_GLOB)):
        try:
            fd = os.open(p, os.O_RDONLY | os.O_NONBLOCK)
            out.append((os.path.basename(p), fd))
        except OSError:
            pass
    return out


def decode(name, data):
    """Turn one boot-keyboard report into dashboard events."""
    if len(data) < 3:
        return

    mods = data[0]
    usages = [b for b in data[2:8] if b]

    # Bare LEFT_SHIFT tap = firmware heartbeat (inert, no text, no shortcut).
    if not usages and mods == 0x02:
        with LOCK:
            STATE['firmware_alive'] = True
        publish('heartbeat', text='Firmware lebt')
        return

    for u in usages:
        if u == 0x45:  # F12 — boot marker
            with LOCK:
                STATE['firmware_alive'] = True
            publish('firmware', text='Firmware läuft')
        elif u == 0x43:  # F10 — self-test passed
            with LOCK:
                STATE['selftest'] = 'ok'
            publish('selftest', ok=True, text='SELFTEST OK — Pins lesbar')
        elif u == 0x41:  # F8 — self-test failed
            with LOCK:
                STATE['selftest'] = 'fail'
            publish('selftest', ok=False, text='SELFTEST FAIL — Lesepfad defekt')
        elif u == 0x44:  # F11 — scan loop proved to run
            with LOCK:
                STATE['scan_loop'] = True
            publish('scan', text='Scan-Loop läuft')
        elif 0x68 <= u <= 0x74:
            idx = u - 0x68
            if mods & MOD_CTRL:
                pin = 12 + idx
            elif mods & MOD_ALT:
                pin = 26 + idx
            else:
                pin = idx
            with LOCK:
                STATE['pins'][pin] = time.time()
                STATE['last_pin'] = pin
            label = MATRIX_PINS.get(pin)
            publish('pin', pin=pin, label=label,
                    text=f"GP{pin} verbunden" + (f" ({label})" if label else ''))
        else:
            publish('key', usage=u,
                    text=f"Taste {KEY_NAMES.get(u, hex(u))}")


def ticker():
    """Server-driven heartbeat so the page visibly proves it is live."""
    while True:
        time.sleep(2)
        entry = {'t': time.strftime('%H:%M:%S'), 'kind': 'tick', 'text': ''}
        for q in list(SUBSCRIBERS):
            try:
                q.put_nowait(entry)
            except queue.Full:
                pass


def reader():
    hfds = []
    last = {}
    while True:
        if not hfds:
            hfds = open_hidraw()
            with LOCK:
                STATE['connected'] = bool(hfds)
                STATE['device'] = hfds[0][0] if hfds else None
            if hfds:
                publish('connect', text='Board verbunden')
            else:
                time.sleep(0.4)
                continue

        for name, fd in hfds:
            try:
                data = os.read(fd, 64)
            except BlockingIOError:
                continue
            except OSError:
                hfds = []
                with LOCK:
                    STATE['connected'] = False
                    STATE['device'] = None
                publish('disconnect', text='Board getrennt')
                break

            if not data:
                continue
            if last.get(name) == bytes(data):
                continue
            last[name] = bytes(data)
            decode(name, data)

        time.sleep(0.002)


PAGE = """<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<title>Bunnyboard Live</title>
<style>
  :root {
    --bg: #0f1115; --panel: #171a21; --line: #262b36; --fg: #e6e9ef;
    --muted: #8b93a7; --ok: #35c46a; --bad: #e5484d; --accent: #5b8cff;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--bg); color: var(--fg);
    font: 14px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace;
  }
  header {
    display: flex; align-items: center; gap: 14px; padding: 14px 20px;
    border-bottom: 1px solid var(--line); background: var(--panel);
    position: sticky; top: 0; z-index: 5;
  }
  h1 { font-size: 15px; margin: 0; font-weight: 600; letter-spacing: .04em; }
  .dot { width: 10px; height: 10px; border-radius: 50%; background: var(--bad); }
  .dot.on { background: var(--ok); box-shadow: 0 0 10px var(--ok); }
  #beat {
    width: 8px; height: 8px; border-radius: 50%; background: var(--accent);
    opacity: .25; transition: opacity .1s, transform .1s;
  }
  #beat.pulse { opacity: 1; transform: scale(1.5); }
  .grow { flex: 1; }
  .muted { color: var(--muted); }
  main { display: grid; grid-template-columns: 1fr 380px; gap: 0; height: calc(100vh - 57px); }
  section { padding: 18px 20px; overflow: auto; }
  section + section { border-left: 1px solid var(--line); }
  h2 { font-size: 11px; letter-spacing: .12em; text-transform: uppercase;
       color: var(--muted); margin: 0 0 12px; font-weight: 600; }
  .grid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 8px; }
  .pin {
    border: 1px solid var(--line); border-radius: 8px; padding: 9px 6px;
    text-align: center; background: #12151b; transition: .15s;
  }
  .pin b { display: block; font-size: 13px; }
  .pin span { font-size: 9px; color: var(--muted); letter-spacing: .02em; }
  .pin.matrix { border-color: #33405c; }
  .pin.hit {
    background: rgba(53,196,106,.16); border-color: var(--ok); color: var(--ok);
    box-shadow: 0 0 0 1px var(--ok) inset;
  }
  .checks { display: flex; gap: 10px; margin: 0 0 18px; flex-wrap: wrap; }
  .check {
    border: 1px solid var(--line); border-radius: 8px; padding: 8px 12px;
    font-size: 12px; background: #12151b; color: var(--muted);
  }
  .check.ok { color: var(--ok); border-color: rgba(53,196,106,.45); }
  .check.bad { color: var(--bad); border-color: rgba(229,72,77,.45); }
  .banner {
    border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px;
    background: #12151b; margin-bottom: 18px;
  }
  .banner .big { font-size: 26px; font-weight: 600; letter-spacing: .02em; }
  #log { display: flex; flex-direction: column-reverse; gap: 2px; }
  .row { display: flex; gap: 10px; padding: 3px 6px; border-radius: 4px; }
  .row time { color: var(--muted); flex: 0 0 62px; }
  .row.pin { color: var(--ok); }
  .row.selftest.ok { color: var(--ok); }
  .row.selftest.fail { color: var(--bad); }
  .row.connect, .row.firmware, .row.scan { color: var(--accent); }
  .row.disconnect { color: var(--bad); }
  .hint { color: var(--muted); font-size: 12px; margin-top: 14px; }
  code { background: #12151b; padding: 1px 5px; border-radius: 4px; }
</style>
</head>
<body>
<header>
  <div class="dot" id="dot"></div>
  <h1>BUNNYBOARD LIVE</h1>
  <span class="muted" id="dev">warte auf Board …</span>
  <span class="muted" id="ver" style="font-size:11px;opacity:.6"></span>
  <span class="grow"></span>
  <div id="beat" title="Server lebt"></div>
  <span class="muted" id="clock"></span>
</header>
<main>
  <section>
    <h2>Selbsttest der Firmware</h2>
    <div class="checks">
      <div class="check" id="c-fw">Firmware</div>
      <div class="check" id="c-self">Pins lesbar</div>
      <div class="check" id="c-scan">Scan-Loop</div>
    </div>

    <h2>Zuletzt erkannter Pin</h2>
    <div class="banner">
      <div class="big" id="last">—</div>
      <div class="muted" id="lastlabel">noch nichts berührt</div>
    </div>

    <h2>Pins — berührt = grün</h2>
    <div class="grid" id="grid"></div>
    <div class="hint">
      Kabel von <code>Pin 3 (GND)</code> auf das <b>Lötauge</b> des jeweiligen Pins.
      Rahmen = Matrix-Pin.
    </div>
  </section>

  <section>
    <h2>Ereignisse</h2>
    <div id="log"></div>
  </section>
</main>
<script>
const ALL = [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,26,27,28];
const MATRIX = {
  1:'C0',2:'C1',12:'C2',13:'C3',14:'C4',16:'C5',17:'C6',18:'C7',
  26:'C8',27:'C9',28:'C10',4:'R0',9:'R1',15:'R2'
};
const grid = document.getElementById('grid');
const cells = {};
for (const p of ALL) {
  const d = document.createElement('div');
  d.className = 'pin' + (MATRIX[p] ? ' matrix' : '');
  d.innerHTML = `<b>GP${p}</b><span>${MATRIX[p] || ''}</span>`;
  grid.appendChild(d);
  cells[p] = d;
}

const dot = document.getElementById('dot');
const dev = document.getElementById('dev');
const log = document.getElementById('log');
const last = document.getElementById('last');
const lastlabel = document.getElementById('lastlabel');
const cFw = document.getElementById('c-fw');
const cSelf = document.getElementById('c-self');
const cScan = document.getElementById('c-scan');

function mark(el, cls, text) {
  el.className = 'check ' + cls;
  el.textContent = text;
}

function addRow(e) {
  const row = document.createElement('div');
  row.className = 'row ' + e.kind + (e.kind === 'selftest' ? (e.ok ? ' ok' : ' fail') : '');
  row.innerHTML = `<time>${e.t}</time><span>${e.text}</span>`;
  log.prepend(row);
  while (log.children.length > 200) log.lastChild.remove();
}

let lastBeat = 0;

function onEvent(e) {
  if (e.kind === 'tick') {
    document.getElementById('clock').textContent = e.t;
    return;
  }
  if (e.kind === 'heartbeat') {
    lastBeat = Date.now();
    document.getElementById('beat').classList.add('pulse');
    setTimeout(() => document.getElementById('beat').classList.remove('pulse'), 300);
    mark(cFw, 'ok', 'Firmware läuft');
    mark(cScan, 'ok', 'Scan-Loop läuft');
    return;
  }
  addRow(e);
  if (e.kind === 'connect') { dot.classList.add('on'); dev.textContent = 'Board verbunden'; }
  if (e.kind === 'disconnect') { dot.classList.remove('on'); dev.textContent = 'getrennt'; }
  if (e.kind === 'firmware') mark(cFw, 'ok', 'Firmware läuft');
  if (e.kind === 'scan') mark(cScan, 'ok', 'Scan-Loop läuft');
  if (e.kind === 'selftest') mark(cSelf, e.ok ? 'ok' : 'bad', e.ok ? 'Pins lesbar' : 'Pins NICHT lesbar');
  if (e.kind === 'pin') {
    const c = cells[e.pin];
    if (c) {
      c.classList.add('hit');
      setTimeout(() => c.classList.remove('hit'), 4000);
    }
    last.textContent = 'GP' + e.pin;
    lastlabel.textContent = e.label || 'berührt';
  }
}

const es = new EventSource('/events');
es.onmessage = ev => onEvent(JSON.parse(ev.data));
es.onerror = () => {
  dot.classList.remove('on');
  dev.textContent = 'Server getrennt — verbinde neu …';
};

setInterval(() => {
  document.getElementById('clock').textContent = new Date().toLocaleTimeString();
  if (lastBeat && Date.now() - lastBeat > 25000) {
    mark(cFw, 'bad', 'Firmware antwortet nicht');
    mark(cScan, 'bad', 'Scan-Loop unklar');
  }
}, 1000);

// Version marker: if the server restarts with new code, reload automatically
// so a stale page can never be mistaken for a broken board.
fetch('/api/version').then(r => r.text()).then(v => {
  document.getElementById('ver').textContent = 'v' + v;
  setInterval(() => {
    fetch('/api/version').then(r => r.text()).then(n => {
      if (n !== v) location.reload();
    }).catch(() => {});
  }, 3000);
}).catch(() => {});
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == '/':
            body = PAGE.encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if self.path == '/events':
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Cache-Control', 'no-cache')
            self.send_header('Connection', 'keep-alive')
            self.end_headers()

            q = queue.Queue(maxsize=500)
            SUBSCRIBERS.append(q)
            try:
                with LOCK:
                    snapshot = list(STATE['events'])
                for e in snapshot:
                    self.wfile.write(f"data: {json.dumps(e, ensure_ascii=False)}\n\n".encode())
                self.wfile.flush()
                while True:
                    try:
                        e = q.get(timeout=15)
                        self.wfile.write(f"data: {json.dumps(e, ensure_ascii=False)}\n\n".encode())
                    except queue.Empty:
                        self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                if q in SUBSCRIBERS:
                    SUBSCRIBERS.remove(q)
            return

        if self.path == '/api/version':
            body = VERSION.encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if self.path == '/api/state':
            with LOCK:
                body = json.dumps(STATE, ensure_ascii=False).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self.send_error(404)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--host', default='127.0.0.1')
    args = ap.parse_args()

    threading.Thread(target=reader, daemon=True).start()
    threading.Thread(target=ticker, daemon=True).start()

    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    srv.daemon_threads = True
    print(f"http://{args.host}:{args.port}/", flush=True)
    srv.serve_forever()


if __name__ == '__main__':
    main()
