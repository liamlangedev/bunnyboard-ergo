#!/usr/bin/env python3
"""bunny_keys — 28-key live view for the Bunnyboard.

Flashes nothing; it only reads the board's HID reports. Pair it with the
`bunny` keymap, where every switch sends one distinct letter:

    row 0  S1..S11   a b c d e    f g h i j k
    row 1  S12..S22  l m n o p    q r s t u v
    row 2  S23..S28       w x y    z 1 2

    python3 bunny_keys.py [--port 8766]
    open http://127.0.0.1:8766/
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
VERSION = '2026-10-18.2'

# HID usage -> switch number. bunny keymap: a..v, w x y z 1 2
SWITCH = {}
for i in range(11):                 # S1..S11  a..k
    SWITCH[0x04 + i] = i + 1
for i in range(11):                 # S12..S22 l..v
    SWITCH[0x0F + i] = 12 + i
SWITCH[0x1A] = 23                   # w
SWITCH[0x1B] = 24                   # x
SWITCH[0x1C] = 25                   # y
SWITCH[0x1D] = 26                   # z
SWITCH[0x1E] = 27                   # 1
SWITCH[0x1F] = 28                   # 2

STATE = {'connected': False, 'device': None, 'down': [], 'events': [],
         'report_len': None, 'max_down': 0}
LOCK = threading.Lock()
SUBS = []


def publish(kind, **payload):
    entry = {'t': time.strftime('%H:%M:%S'), 'kind': kind, **payload}
    with LOCK:
        STATE['events'].append(entry)
        del STATE['events'][:-200]
    for q in list(SUBS):
        try:
            q.put_nowait(entry)
        except queue.Full:
            pass


def open_hidraw():
    out = []
    for p in sorted(glob.glob(HIDRAW_GLOB)):
        try:
            out.append((os.path.basename(p), os.open(p, os.O_RDONLY | os.O_NONBLOCK)))
        except OSError:
            pass
    return out


def decode(data):
    """Parse either a boot-protocol report (8 bytes) or an NKRO bitmap report.

    Boot:  byte0 mods, byte1 reserved, bytes 2..7 = up to 6 usages
    NKRO:  byte0 mods, bytes 1..N = bitmap, bit u = usage u
    """
    if len(data) < 3:
        return

    if len(data) > 8:
        # NKRO bitmap: usage u is bit u.
        usages = [u for u in range(1, (len(data) - 1) * 8)
                  if data[1 + (u >> 3)] & (1 << (u & 7))]
    else:
        usages = [b for b in data[2:8] if b]

    seen = sorted({SWITCH[u] for u in usages if u in SWITCH})

    with LOCK:
        before = set(STATE['down'])
        STATE['down'] = seen
        STATE['report_len'] = len(data)
        if len(seen) > STATE['max_down']:
            STATE['max_down'] = len(seen)

    for s in set(seen) - before:
        publish('down', switch=s)
    for s in before - set(seen):
        publish('up', switch=s)


def reader():
    hfds, last = [], {}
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

            if not data or last.get(name) == bytes(data):
                continue
            last[name] = bytes(data)
            decode(data)

        time.sleep(0.002)


PAGE = """<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<title>Bunnyboard — 28 Tasten</title>
<style>
  :root {
    --bg:#0f1115; --panel:#171a21; --line:#262b36; --fg:#e6e9ef;
    --muted:#8b93a7; --ok:#35c46a; --bad:#e5484d; --accent:#5b8cff;
  }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--fg);
         font:14px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace; }
  header { display:flex; align-items:center; gap:14px; padding:14px 22px;
           border-bottom:1px solid var(--line); background:var(--panel);
           position:sticky; top:0; z-index:5; }
  h1 { font-size:15px; margin:0; font-weight:600; letter-spacing:.05em; }
  .dot { width:10px; height:10px; border-radius:50%; background:var(--bad); }
  .dot.on { background:var(--ok); box-shadow:0 0 10px var(--ok); }
  .grow { flex:1; }
  .muted { color:var(--muted); }
  main { padding:26px 22px 40px; max-width:1080px; }
  .board { display:flex; flex-direction:column; gap:14px; }
  .row { display:grid; grid-template-columns:repeat(13,1fr); gap:10px; }
  .row.split { grid-template-columns:repeat(13,1fr); }
  .key {
    position:relative; border:1px solid var(--line); border-radius:10px;
    background:#12151b; padding:14px 8px 10px; text-align:center;
    transition:background .08s, border-color .08s, transform .08s;
  }
  .key .s { font-size:10px; color:var(--muted); letter-spacing:.08em; }
  .key .l { font-size:20px; font-weight:600; line-height:1.25; }
  .key.hole { border-style:dashed; opacity:.18; background:transparent; }
  .key.down {
    background:rgba(53,196,106,.18); border-color:var(--ok); color:var(--ok);
    transform:translateY(1px); box-shadow:0 0 0 1px var(--ok) inset;
  }
  .key.down .s { color:var(--ok); }
  .stats { display:flex; gap:26px; margin:26px 0 0; flex-wrap:wrap; }
  .stat b { font-size:22px; display:block; }
  .stat span { font-size:11px; color:var(--muted); letter-spacing:.1em;
               text-transform:uppercase; }
  #log { margin-top:26px; border-top:1px solid var(--line); padding-top:14px;
         display:flex; flex-direction:column; gap:2px; }
  .rowlog { display:flex; gap:12px; font-size:12px; padding:2px 4px; }
  .rowlog time { color:var(--muted); flex:0 0 62px; }
  .rowlog.down { color:var(--ok); }
  .rowlog.connect, .rowlog.disconnect { color:var(--accent); }
  .rowlog.disconnect { color:var(--bad); }
  .hint { color:var(--muted); font-size:12px; margin-top:18px; }
</style>
</head>
<body>
<header>
  <div class="dot" id="dot"></div>
  <h1>BUNNYBOARD · 28 TASTEN</h1>
  <span class="muted" id="dev">warte auf Board …</span>
  <span class="grow"></span>
  <span class="muted" id="clock"></span>
</header>
<main>
  <div class="board" id="board"></div>

  <div class="stats">
    <div class="stat"><b id="seen">0</b><span>Tasten gesehen</span></div>
    <div class="stat"><b id="pressed">–</b><span>gedrückt</span></div>
    <div class="stat"><b id="missing">28</b><span>noch offen</span></div>
    <div class="stat"><b id="maxdown">0</b><span>max. gleichzeitig</span></div>
    <div class="stat"><b id="rlen">–</b><span>Report-Bytes</span></div>
  </div>

  <div id="log"></div>
  <div class="hint">Jede Taste einmal drücken — grün = funktioniert.</div>
</main>
<script>
// Physical layout from keyboard.json: 13 unit columns, gap at 5-6.
const ROWS = [
  [[1,'a'],[2,'b'],[3,'c'],[4,'d'],[5,'e'],null,null,[6,'f'],[7,'g'],[8,'h'],[9,'i'],[10,'j'],[11,'k']],
  [[12,'l'],[13,'m'],[14,'n'],[15,'o'],[16,'p'],null,null,[17,'q'],[18,'r'],[19,'s'],[20,'t'],[21,'u'],[22,'v']],
  [null,null,[23,'w'],[24,'x'],[25,'y'],null,null,[26,'z'],[27,'1'],[28,'2'],null,null,null]
];

const board = document.getElementById('board');
const cells = {};
for (const row of ROWS) {
  const r = document.createElement('div');
  r.className = 'row';
  for (const cell of row) {
    const d = document.createElement('div');
    if (!cell) {
      d.className = 'key hole';
      d.textContent = '';
    } else {
      const [s, l] = cell;
      d.className = 'key';
      d.innerHTML = `<div class="s">S${s}</div><div class="l">${l.toUpperCase()}</div>`;
      cells[s] = d;
    }
    r.appendChild(d);
  }
  board.appendChild(r);
}

const dot = document.getElementById('dot');
const dev = document.getElementById('dev');
const log = document.getElementById('log');
const seenEl = document.getElementById('seen');
const pressedEl = document.getElementById('pressed');
const missingEl = document.getElementById('missing');
const maxdownEl = document.getElementById('maxdown');
const rlenEl = document.getElementById('rlen');

const seen = new Set();
const down = new Set();

function refresh() {
  seenEl.textContent = seen.size;
  pressedEl.textContent = down.size ? [...down].sort((a,b)=>a-b).join(', ') : '–';
  missingEl.textContent = 28 - seen.size;
}

function updateMeta() {
  fetch('/api/state').then(r => r.json()).then(s => {
    maxdownEl.textContent = s.max_down || 0;
    rlenEl.textContent = s.report_len || '–';
  }).catch(()=>{});
}
setInterval(updateMeta, 1000);

function addRow(e) {
  const r = document.createElement('div');
  r.className = 'rowlog ' + e.kind;
  const txt = e.kind === 'down' ? `S${e.switch} gedrückt`
            : e.kind === 'up' ? `S${e.switch} losgelassen`
            : e.text;
  r.innerHTML = `<time>${e.t}</time><span>${txt}</span>`;
  log.prepend(r);
  while (log.children.length > 200) log.lastChild.remove();
}

function onEvent(e) {
  if (e.kind === 'tick') { document.getElementById('clock').textContent = e.t; return; }
  if (e.kind === 'down') {
    seen.add(e.switch);
    down.add(e.switch);
    cells[e.switch].classList.add('down');
  }
  if (e.kind === 'up') {
    down.delete(e.switch);
    cells[e.switch].classList.remove('down');
  }
  if (e.kind === 'connect') { dot.classList.add('on'); dev.textContent = 'Board verbunden'; }
  if (e.kind === 'disconnect') { dot.classList.remove('on'); dev.textContent = 'getrennt'; }
  addRow(e);
  refresh();
}

const es = new EventSource('/events');
es.onmessage = ev => onEvent(JSON.parse(ev.data));
es.onerror = () => { dot.classList.remove('on'); dev.textContent = 'Server getrennt …'; };

fetch('/api/state').then(r => r.json()).then(s => {
  if (s.connected) { dot.classList.add('on'); dev.textContent = 'Board verbunden'; }
  for (const e of s.events) onEvent(e);
});

setInterval(() => { document.getElementById('clock').textContent = new Date().toLocaleTimeString(); }, 1000);

fetch('/api/version').then(r => r.text()).then(v => {
  setInterval(() => {
    fetch('/api/version').then(r => r.text()).then(n => { if (n !== v) location.reload(); }).catch(()=>{});
  }, 3000);
}).catch(()=>{});
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, ctype, code=200, extra=None):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/':
            self._send(PAGE.encode(), 'text/html; charset=utf-8')
            return
        if self.path == '/api/version':
            self._send(VERSION.encode(), 'text/plain')
            return
        if self.path == '/api/state':
            with LOCK:
                self._send(json.dumps(STATE, ensure_ascii=False).encode(),
                           'application/json')
            return
        if self.path == '/events':
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Cache-Control', 'no-cache')
            self.send_header('Connection', 'keep-alive')
            self.end_headers()
            q = queue.Queue(maxsize=500)
            SUBS.append(q)
            try:
                with LOCK:
                    snap = list(STATE['events'])
                for e in snap:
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
                if q in SUBS:
                    SUBS.remove(q)
            return
        self.send_error(404)


def ticker():
    while True:
        time.sleep(2)
        e = {'t': time.strftime('%H:%M:%S'), 'kind': 'tick', 'text': ''}
        for q in list(SUBS):
            try:
                q.put_nowait(e)
            except queue.Full:
                pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8766)
    ap.add_argument('--host', default='127.0.0.1')
    a = ap.parse_args()
    threading.Thread(target=reader, daemon=True).start()
    threading.Thread(target=ticker, daemon=True).start()
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    srv.daemon_threads = True
    print(f"http://{a.host}:{a.port}/", flush=True)
    srv.serve_forever()


if __name__ == '__main__':
    main()
