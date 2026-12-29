"""Runs with the packed Python on a real Windows or Mac:  pc_test.py APP_FOLDER SHOT_DIR.  A stand-in shelf is served from memory."""
import hashlib, json, os, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
app, shots = map(os.path.abspath, sys.argv[1:3]); T = tempfile.mkdtemp(); os.makedirs(shots, exist_ok=True)
plat = os.environ.get('UPDATER_PLATFORM') or {'win32': 'windows', 'darwin': 'mac'}[sys.platform]; pre = {'windows': 'win', 'mac': 'mac'}[plat]
blobs = {}; mans = {}
def game(id, title, ver, files, launcher):
    fs = []
    for p, b in files.items():
        h = hashlib.sha256(b).hexdigest(); blobs[h] = b; fs.append({'path': p, 'size': len(b), 'sha256': h, 'gz': False, 'exec': p == launcher, 'chunks': [{'sha256': h, 'size': len(b), 'blob': h}]})
    mans[id] = {'format': 1, 'id': id, 'title': title, 'version': ver, 'published': int(time.time()) + 5, 'notes': 'Bombs leave craters, and gunfire wrecks houses and hangars.', 'system': plat, 'launcher': launcher, 'files': fs, 'needs': [], 'drop': []}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        p = self.path; R = '/repos/rosenauproductions/arcade-builds'; code = 200
        if p == R: b = b'{}'
        elif '/matching-refs/heads?' in p: b = json.dumps([{'ref': 'refs/heads/wiiu/deadquiet', 'object': {'sha': 'dq'}}] + [{'ref': f'refs/heads/{pre}/{i}', 'object': {'sha': (i + m['version']).replace(' ', '')}} for i, m in mans.items()]).encode()
        elif p.endswith('manifest.json?ref=dq'): b = b'{"title": "DEAD QUIET"}'
        elif '/contents/manifest.json?ref=' in p: b = json.dumps(next(m for i, m in mans.items() if (i + m['version']).replace(' ', '') == p.split('ref=')[1])).encode()
        elif '/git/blobs/' in p: b = blobs[p.rsplit('/', 1)[1]]
        else: b = b'{}'; code = 404
        self.send_response(code); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
srv = ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ.update(UPDATER_REQUESTS='http://127.0.0.1:9', UPDATER_API=f'http://127.0.0.1:{srv.server_port}', UPDATER_ROMS=T + '/Games', UPDATER_HOME=T + '/Updater')
sys.path.insert(0, app + '/app'); import engine, main
def ok(c, what):
    if not c: sys.exit('FAILED: ' + what)
    print('ok', what, flush=True)
ok(engine.PLATFORM == plat and engine.CERTS.cert_store_stats()['x509_ca'] > 100, f'{plat}, Python {sys.version.split()[0]}, {engine.CERTS.cert_store_stats()["x509_ca"]} certificates')
import urllib.request, urllib.error
if 'UPDATER_PLATFORM' not in os.environ:
    try: urllib.request.urlopen(urllib.request.Request('https://api.github.com/repos/rosenauproductions/arcade-builds', headers={'Authorization': 'Bearer wrong', 'User-Agent': 'x'}), context=engine.CERTS); ok(False, 'GitHub')
    except urllib.error.HTTPError as e: ok(e.code == 401, 'a safe connection to GitHub')
# a "game" that leaves a mark when it is started
exe = 'Foo/Foo.bat' if plat == 'windows' else 'Foo/foo'
prog = lambda v: (f'@echo {v}> started.txt\r\n' if plat == 'windows' else f'#!/bin/sh\necho {v} > started.txt\n').encode()
game('foo', 'TALLY HO', 'v66', {exe: prog('one'), 'Foo/data/big.pak': os.urandom(3 << 20)}, exe)
s = engine.Sync(print); s.set_key('k'); look = lambda: {g['man']['id']: g for g in s.look()}
def started(v):
    main.play(s, mans['foo']); p = T + '/Games/Foo/started.txt'
    for _ in range(100):
        if os.path.exists(p) and open(p).read().strip() == v: os.remove(p); return True
        time.sleep(.1)
g = look()['foo']; ok(g['status'] == 'new', 'offered'); s.install(g); ok(look()['foo']['status'] == 'ok' and started('one'), 'installed and started')
game('foo', 'TALLY HO', 'v70', {exe: prog('two'), 'Foo/data/big.pak': blobs[mans['foo']['files'][1]['sha256']]}, exe)
g = look()['foo']; ok(g['status'] == 'update' and len(g['need']) == 1, 'update found'); s.install(g); ok(started('two'), 'updated and started'); s.undo(g['man']); ok(started('one'), 'went back a build')
s.state['games'].clear(); s.save(); os.utime(f'{T}/Games/{exe}', (1, 1))
game('nula', 'NULL ARENA', 'Build 9', {'NullArena/n': b'x'}, 'NullArena/n'); game('bar', 'IRON HARBOR', 'Build 3', {'IronHarbor/i': b'y'}, 'IronHarbor/i'); s.install(look()['bar'])
# uninstall
nul = look()['nula']; s.install(nul); n = T + '/Games/NullArena/n'
if plat == 'windows' and os.name == 'nt':
    with open(n, 'rb'):                                       # Windows keeps an open file, like a running game's
        try: s.uninstall(nul['man']); ok(False, 'running')
        except engine.SyncError as e: ok('Close' in str(e) and os.path.exists(n), 'a running game is not uninstalled')
open(T + '/Games/NullArena/save.dat', 'w').write('1'); s.uninstall(nul['man']); ok(not os.path.exists(n) and os.path.exists(T + '/Games/NullArena/save.dat') and look()['nula']['status'] == 'new', 'uninstalled, the save stays')
os.remove(T + '/Games/NullArena/save.dat'); s.install(look()['nula']); s.uninstall(nul['man']); ok(not os.path.exists(T + '/Games/NullArena') and os.path.isdir(T + '/Games'), 'nothing left without a save')
import machine; p = machine.profile(T, (1920, 1080)); print(p); ok(p['cpu'] and p['cores'] and p['ram'] > 1 and p['free'] and p['os'] and not p.get('problem') and ('UPDATER_PLATFORM' in os.environ or p['gl'] and p['gpu']), 'the specs of this machine')
for m in mans.values(): m.update(weight='medium', gl='3.3')
def shot(name, **e):
    p = f'{shots}/{plat}-{name}.png'
    if os.path.exists(p): os.remove(p)
    subprocess.run([sys.executable, app + '/app/main.py'], env=dict(os.environ, UPDATER_SHOT=p, **e), timeout=60); print(open(T + '/Updater/updater.log').read()[-1500:]); ok(os.path.exists(p), 'window: ' + name)
shot('list'); shot('not', UPDATER_SHOW='not'); shot('machine', UPDATER_TAB='me', UPDATER_SHOT_AT='12'); os.remove(T + '/Updater/key.txt'); shot('key')
