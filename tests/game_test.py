#!/usr/bin/env python3
"""A game updates itself and comes back:  game_test.py APP_FOLDER DEMO_FOLDER.  DEMO_FOLDER holds demo1 and demo2 (demo.cpp built with -DVER=1 and 2, .exe on Windows).
Windows, Mac: run with the packed Python.  Linux: plays a Batocera box in /tmp/demo-box, a new folder; build the demos with -DROSENAU_UPDATE_DATA='"/tmp/demo-box"'."""
import hashlib, json, os, shutil, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
app, demos = map(os.path.abspath, sys.argv[1:3]); T = tempfile.mkdtemp(); BOX = '/tmp/demo-box'; plat = {'win32': 'windows', 'darwin': 'mac'}.get(sys.platform, 'batocera')
pre = {'windows': 'win', 'mac': 'mac', 'batocera': 'game'}[plat]; box = plat == 'batocera'; exe = '.exe' if plat == 'windows' else ''; blobs = {}; man = {}; hits = []
def shelf(ver, files, launcher):
    fs = []
    for p, b in files.items():
        h = hashlib.sha256(b).hexdigest(); blobs[h] = b; fs.append({'path': p, 'size': len(b), 'sha256': h, 'gz': False, 'exec': True, 'chunks': [{'sha256': h, 'size': len(b), 'blob': h}]})
    man.update(format=1, id='demo', title='DEMO', version=f'Build {ver}', published=int(time.time()) + 5, notes='New\nthings.', system='ports' if box else plat, launcher=launcher, files=fs, needs=[], drop=[])
class H(BaseHTTPRequestHandler):
    refs = None
    def log_message(self, *a): pass
    def do_POST(self): self.rfile.read(int(self.headers['Content-Length'])); self.send_response(200); self.send_header('Content-Length', '0'); self.end_headers()
    def do_GET(self):
        p = self.path; hits.append(p); code = 200; sha = man['version'].replace(' ', '')
        if f'/matching-refs/heads/{pre}' in p: b = json.dumps(H.refs() if H.refs else [{'ref': f'refs/heads/{pre}/demo2', 'object': {'sha': 'other'}}] * ('demo' in p) + [{'ref': f'refs/heads/{pre}/demo', 'object': {'sha': sha}}]).encode()
        elif p.endswith('ref=' + sha): b = json.dumps(man).encode()
        elif '/git/blobs/' in p: b = blobs[p.rsplit('/', 1)[1]]
        else: b = b'{}'; code = 200 if p.endswith('arcade-builds') else 404
        self.send_response(code); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
srv = ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start(); url = f'http://127.0.0.1:{srv.server_port}'
os.environ.update(UPDATER_API=url, UPDATER_ES=url, DEMO_LOG=T + '/demo.log')
if box:
    os.environ.update(SDL_VIDEODRIVER='dummy', UPDATER_DATA=BOX, UPDATER_ROMS=BOX + '/roms', UPDATER_HOME=BOX + '/system/rosenau-updater')
    if os.path.exists(BOX): os.rename(BOX, T + '/box-before')
    os.makedirs(BOX + '/roms/ports')
    for n in ('rosenauupdater', 'RosenauUpdater.sh'): (shutil.copytree if n[0] == 'r' else shutil.copy)(f'{app}/{n}', BOX + '/roms/ports/' + n)
    main = BOX + '/roms/ports/rosenauupdater/main.py'
else:
    main = app + '/app/main.py'
    if plat == 'mac': os.environ['HOME'] = T
    else: os.environ['LOCALAPPDATA'] = T
sys.path.insert(0, os.path.dirname(main)); sys.dont_write_bytecode = True; import engine
def ok(c, what):
    if not c: log(); sys.exit('FAILED: ' + what)
    print('ok', what, flush=True)
def log():
    for p in (T + '/demo.log', engine.HOME + '/updater.log', BOX + '/system/logs/rosenau-updater.log'):
        if os.path.exists(p): print('---', p); print(open(p).read()[-2500:], flush=True)
def said(want, secs=60):
    for _ in range(secs * 5):
        t = open(T + '/demo.log').read().split('\n')[:-1] if os.path.exists(T + '/demo.log') else []
        if len(t) >= len(want): break
        time.sleep(.2)
    if t != want: print('wanted', want, 'got', t)
    return t == want
prog = lambda v: open(f'{demos}/demo{v}{exe}', 'rb').read()
launcher = 'Demo.sh' if box else f'Demo/demo{exe}'; b = 'demo/demo.x86_64' if box else launcher
def build(v): shelf(v, {**({launcher: b'#!/bin/bash\n"$(dirname "$(readlink -f "$0")")"/demo/demo.x86_64\n'} if box else {}), b: prog(v)}, launcher)
def play(): p = s.path(man, launcher); return subprocess.Popen(['bash', p] if box else [p], cwd=os.path.dirname(p))
build(1); s = engine.Sync(print); s.set_key('k'); s.install(s.look()[0])
if not box: ok(play().wait(90) == 0 and said(['started 1', 'nothing new'], 20), 'without the Updater ever started, a game just runs'); os.remove(T + '/demo.log'); subprocess.run([sys.executable, main], env=dict(os.environ, UPDATER_SHOT=T + '/x.png'), timeout=60)
hits.clear(); play().wait(90); ok(said(['started 1', 'nothing new']) and len(hits) == 1, 'nothing new: one question to GitHub'); os.remove(T + '/demo.log')
build(2); play(); want = ['started 1', None, 'leaving', 'started 2', 'nothing new']
want[1] = f'offer Build 2, {(len(prog(2)) + 1048575) >> 20} MB, New things.'
if box: want.remove('leaving')                                 # there the game becomes the Updater
ok(said(want, 100), 'offered, updated itself, came back as the new build'); ok(open(s.path(man, b), 'rb').read() == prog(2), 'the new file is in place')
if box:
    os.remove(T + '/demo.log'); time.sleep(1); ok(subprocess.run(['flock', '-n', engine.HOME + '/lock', 'true']).returncode == 0, 'the Updater is free again')
# the internet goes away between the offer and the update: the old build comes back
build(1); os.path.exists(T + '/demo.log') and os.remove(T + '/demo.log'); real = H.do_GET
def cut(self):
    if '/git/blobs/' in self.path or 'per_page' in self.path and '/demo?' not in self.path: return self.send_error(500)
    real(self)
H.do_GET = cut; play(); w = [x.replace('Build 2', 'Build 1') for x in want[:-2]] + ['started 2']
w[1] = f'offer Build 1, {(len(prog(1)) + 1048575) >> 20} MB, New things.'; w[0] = 'started 2'
t0 = time.time()
while time.time() - t0 < 120 and not (os.path.exists(T + '/demo.log') and open(T + '/demo.log').read().count('started') > 1): time.sleep(.2)
H.do_GET = lambda self: self.send_error(500)
ok(open(T + '/demo.log').read().split('\n')[:len(w)] == w and open(s.path(man, b), 'rb').read() == prog(2), 'no internet halfway: the game comes back unchanged')
# ---- the Updater updates itself: its window starts, fetches the new version, starts again by itself and says so
time.sleep(3 if box else 12)                                   # the game above may still be on its way back
if box: subprocess.run(['flock', '-w', '40', engine.HOME + '/lock', 'true'])
H.do_GET = real; p = 'rosenauupdater/version.txt' if box else 'app/version.txt'; shelf('9.9', {p: b'9.9\n'}, 'RosenauUpdater.sh' if box else 'app/main.py'); man.update(id='updater', title='Rosenau Productions Updater', partial=True)
H.refs = lambda: [{'ref': f'refs/heads/{pre}/updater', 'object': {'sha': 'Build9.9'}}]; shot = os.path.abspath(sys.argv[3] if len(sys.argv) > 3 else T + '/self.png'); os.path.exists(shot) and os.remove(shot)
env = dict(os.environ, UPDATER_SHOT=shot, UPDATER_SHOT_AT='5'); hits.clear(); subprocess.run(['bash', BOX + '/roms/ports/RosenauUpdater.sh'] if box else [sys.executable, main], env=env, timeout=60)
for _ in range(200):
    if os.path.exists(shot) and os.path.getsize(shot): break
    time.sleep(.2)
last = open(BOX + '/system/logs/rosenau-updater.log' if box else engine.HOME + '/updater.log', encoding='utf-8').read()
ok(os.path.exists(shot) and open(engine.HOME + '/version.txt').read().strip() == '9.9' and 'version 9.9 (before: ' in last, 'the Updater updated itself and started again as the new version'); ok(sum('/git/blobs/' in h for h in hits) == 1, 'only once')
