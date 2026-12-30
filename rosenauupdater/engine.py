# ROSENAU PRODUCTIONS UPDATER engine: compares the games on this box with the online shelf (a private GitHub repo), downloads what differs and swaps it in.
#
# The shelf: one branch per game and system, "game/<id>" for Batocera, "win/<id>" and "mac/<id>", with manifest.json and chunks/<sha256> (pieces of at most 40 MB, see ../publish.py).
# Only files named in a manifest are ever touched, so saves and settings stay.  A game is only changed when everything is downloaded and checked.
import concurrent.futures, gzip, hashlib, io, json, os, re, shutil, ssl, sys, threading, time, urllib.error, urllib.request, uuid
import xml.etree.ElementTree as ET

REPO = os.environ.get('UPDATER_REPO', 'rosenauproductions/arcade-builds')
API = os.environ.get('UPDATER_API', 'https://api.github.com')
ES = os.environ.get('UPDATER_ES', 'http://127.0.0.1:1234')
PLATFORM = os.environ.get('UPDATER_PLATFORM') or {'win32': 'windows', 'darwin': 'mac'}.get(sys.platform, 'batocera')
PC = PLATFORM != 'batocera'
SHELVES = {'game': 'batocera', 'win': 'windows', 'mac': 'mac', 'wiiu': 'wiiu'}
SHELF = next(k for k, v in SHELVES.items() if v == PLATFORM)
NAMES = {'batocera': 'Batocera', 'windows': 'Windows', 'mac': 'Mac', 'wiiu': 'Wii U'}
# where requests for other systems go: ../requests/requests.sql.  This key is public by design, it can only call the functions made there
ASK = os.environ.get('UPDATER_REQUESTS', 'https://uintlnczobksmowtekbj.supabase.co')
ASK_KEY = 'sb_publishable_YNaXY-_TaTUk9eAua1CJTg_hqsFIQP9'
HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.environ.get('UPDATER_APP', os.path.dirname(HERE))     # Windows and Mac: the folder that holds app/ and python/
if PLATFORM == 'windows': _data = os.path.join(os.environ.get('LOCALAPPDATA') or os.path.expanduser('~'), 'RosenauProductions')
elif PLATFORM == 'mac': _data = os.path.expanduser('~/Library/Application Support/Rosenau Productions')
else: _data = ''
ROMS = os.environ.get('UPDATER_ROMS', os.path.join(_data, 'Games') if PC else '/userdata/roms')
HOME = os.environ.get('UPDATER_HOME', os.path.join(_data, 'Updater') if PC else '/userdata/system/rosenau-updater')
CERTS = ssl.create_default_context()
if os.path.exists(HERE + '/cacert.pem'): CERTS.load_verify_locations(HERE + '/cacert.pem')     # packed with the Windows and Mac versions
try:
    with open(HERE + '/version.txt') as _f: VERSION = _f.read().strip()
except OSError: VERSION = '?'
SELF = 'updater'                        # this tool's own id on the shelf
SPARE = 200 << 20                       # disk space that must stay free


class SyncError(Exception): pass
class KeyProblem(SyncError): pass
class Stopped(SyncError): pass


def sha_file(path, step=None):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
            if step: step(len(b))
    return h.hexdigest()

def read_json(path, default):
    try:
        with open(path) as f: return json.load(f)
    except (OSError, ValueError): return default

_writing = threading.Lock()
def write_json(path, data):
    # the list, the ratings and the pictures work side by side: one at a time here, and once more when another one changed the data in the middle
    with _writing:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        for n in range(20):
            try: t = json.dumps(data, indent=1); break
            except RuntimeError:
                if n == 19: raise
                time.sleep(.01)
        with open(path + '.tmp', 'w') as f: f.write(t); f.flush(); os.fsync(f.fileno())
        os.replace(path + '.tmp', path)

def rm(path):
    try: os.remove(path)
    except FileNotFoundError: pass

def move(a, b):
    os.makedirs(os.path.dirname(b), exist_ok=True)
    try: os.replace(a, b)
    except OSError: shutil.move(a, b)      # another disk


class Sync:
    # status of a game: new (not on this box) / update / ok / box_newer / held (Chris went back a build) / needs_full
    def __init__(self, log=print):
        self.log = log
        self.state = read_json(HOME + '/state.json', {})
        for k in ('games', 'hashes', 'manifests', 'titles', 'requests', 'kinds', 'cloud', 'choice', 'played'): self.state.setdefault(k, {})
        self.stop = False; self.refs = []; self.say = lambda text: None; self.reading = None      # say: what it is doing, for the window; reading: [name, bytes read, bytes in all, last saved]

    def save(self): write_json(HOME + '/state.json', self.state)

    # ---- the key and the shelf
    def key(self):
        try:
            with open(HOME + '/key.txt') as f: return f.read().strip()
        except OSError: return ''

    def set_key(self, key):
        key = key.strip()
        if not key or len(key) > 400 or not key.isascii() or not key.isprintable() or ' ' in key: raise KeyProblem('That does not look like a key.')
        self.get(f'/repos/{REPO}', key=key)
        os.makedirs(HOME, exist_ok=True)
        fd = os.open(HOME + '/key.txt', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as f: f.write(key + '\n')

    def open(self, path, raw=False, key=None):
        k = self.key() if key is None else key
        if not k: raise KeyProblem('This box has no key yet.')
        q = urllib.request.Request(API + path, headers={
            'Authorization': 'Bearer ' + k, 'User-Agent': 'rosenau-updater', 'X-GitHub-Api-Version': '2022-11-28',
            'Accept': 'application/vnd.github.raw+json' if raw else 'application/vnd.github+json'})
        try: return urllib.request.urlopen(q, timeout=30, context=CERTS)
        except urllib.error.HTTPError as e:
            if e.code == 401: raise KeyProblem('GitHub does not accept this key any more.')
            if e.code == 404 and path == f'/repos/{REPO}': raise KeyProblem('This key cannot open the game shelf.')
            if e.code in (403, 429): raise SyncError('GitHub refused the download (%d). Try again in a while.' % e.code)
            raise SyncError(f'GitHub answered {e.code}.')

    def get(self, path, raw=False, key=None):
        for n in range(3):
            try:
                with self.open(path, raw, key) as r: return json.load(r)
            except (OSError, ValueError) as e:
                self.log(f'{path}: {e}')
                if n == 2: raise SyncError('No internet, or GitHub cannot be reached.')
                time.sleep(1 + n)

    # ---- what is on the shelf, what is on the box
    def path(self, man, rel):
        # everything lives in roms/<system>/ (PC: Games/, this tool itself: its own folder); a manifest can never reach outside of it
        parts = rel.split('/')
        if man['system'] not in ((PLATFORM,) if PC else ('ports', 'dev')) or rel.startswith('/') or '\\' in rel or ':' in rel or any(p in ('', '.', '..') for p in parts):
            raise SyncError(f'Bad file name on the shelf: {rel}')
        if PC: return os.path.join(APP if man['id'] == SELF else ROMS, *parts)
        return os.path.join(ROMS, man['system'], *parts)

    def local_sha(self, path, size=None):
        try: st = os.stat(path)
        except OSError: return None
        if size is not None and st.st_size != size: return 'size'
        tag = [st.st_size, st.st_mtime_ns]; c = self.state['hashes'].get(path)
        if c and c[:2] == tag: return c[2]
        def step(n):                                           # a slow disk needs minutes for a big game: say so, and keep what is known if the player closes the window
            if self.stop: raise Stopped('Stopped.')
            if r := self.reading: r[1] += n; self.say(f'Reading {r[0]}, {min(99, r[1] * 100 // max(1, r[2]))}%')
        s = sha_file(path, step); self.state['hashes'][path] = tag + [s]; r = self.reading
        if r and time.time() - r[3] > 5: r[3] = time.time(); self.save()
        return s

    def known(self, man, f):
        # nothing to read: not here, another size, or read before
        try: p = self.path(man, f['path']); st = os.stat(p)
        except (OSError, SyncError): return True
        return bool(f.get('keep')) or st.st_size != f['size'] or (self.state['hashes'].get(p) or [])[:2] == [st.st_size, st.st_mtime_ns]

    def shelf(self, only=None):
        out, seen = [], {}
        refs = self.get(f'/repos/{REPO}/git/matching-refs/heads' + (f'/{SHELF}/{only}' if only else '') + '?per_page=100')
        if not only: self.refs = refs                          # every system's games at once, others() needs them
        want = [c for r in refs if r['ref'].startswith(f'refs/heads/{SHELF}/') and (not only or r['ref'] == f'refs/heads/{SHELF}/{only}') and (c := r['object']['sha']) not in self.state['manifests']]
        if want:                                               # the first start: all of them, several at once
            n = 0
            with concurrent.futures.ThreadPoolExecutor(8) as pool:
                for c, man in zip(want, pool.map(lambda c: self.get(f'/repos/{REPO}/contents/manifest.json?ref={c}', raw=True), want)):
                    n += 1; self.say(f'Reading about the games, {n} of {len(want)}'); self.state['manifests'][c] = man
            self.save()
        for r in refs:
            if not r['ref'].startswith(f'refs/heads/{SHELF}/') or only and r['ref'] != f'refs/heads/{SHELF}/{only}': continue
            commit = r['object']['sha']; man = self.state['manifests'][commit]
            if man.get('format') != 1: self.log(f"{r['ref']}: made for a newer Updater, skipped"); continue
            if r['ref'] != f'refs/heads/{SHELF}/' + man['id']: self.log(f"{r['ref']}: wrong id, skipped"); continue
            man['commit'] = commit; seen[commit] = man; out.append(man)
            if not PC and man['id'] != SELF: man['system'] = self.chosen(man['id']) or man.setdefault('shelf_system', man['system'])
        if not only: self.state['manifests'] = seen
        return sorted(out, key=lambda m: m['title'].lower())

    def differs(self, man):
        d = []
        for f in man['files']:
            p = self.path(man, f['path'])
            if f.get('keep'):
                if not os.path.exists(p): d.append(f)
            elif self.local_sha(p, f['size']) != f['sha256']: d.append(f)
        return d

    def check(self, man):
        # partial: the shelf holds only what changed lately, the rest of the game must be on the box already
        have = os.path.exists(self.path(man, man['launcher'])); rec = self.state['games'].get(man['id'], {})
        g = {'man': man, 'need': self.differs(man), 'old': rec.get('version', '')}
        missing = [n['path'] for n in man.get('needs', []) if self.local_sha(self.path(man, n['path']), n['size']) != n['sha256']]
        g['bytes'] = sum({c['sha256']: c['size'] for f in g['need'] for c in f['chunks']}.values())
        if not g['need'] and not missing and have: g['status'] = 'ok'
        elif missing or man.get('partial') and not have: g['status'] = 'needs_full'; self.log(f"{man['id']}: not on this box and not on the shelf: {missing}")
        elif not have: g['status'] = 'new'
        elif rec.get('held') == man['commit']: g['status'] = 'held'
        else:
            # a file that the Updater did not put here, copied after this build went on the shelf, is somebody's newer build
            mine = rec.get('files', {}); late = False
            for f in g['need']:
                p = self.path(man, f['path'])
                if f['path'] not in rec.get('broken', []) and os.path.exists(p) and self.local_sha(p) != mine.get(f['path']) and os.stat(p).st_mtime > man['published']: late = True
            g['status'] = 'box_newer' if late else 'update'; g['repair'] = not late and rec.get('commit') == man['commit']      # repair: this very build, with files missing or damaged
        if g['status'] == 'ok' and rec.get('commit') != man['commit']: self.record(man)
        return g

    def gone(self, man):
        # taken out of the Installer ("gone" in the list info/games): only shown where it is installed, so that it can be uninstalled
        return bool(self.info('games').get(man['id'], {}).get('gone')) and not os.path.exists(self.path(man, man['launcher']))

    def known_games(self):
        # the games as they were at the last look, without a question to the shelf and without reading big files again
        out = []
        for m in sorted(self.state['manifests'].values(), key=lambda m: m['title'].lower()):
            if m['id'] == SELF or m.get('format') != 1 or self.gone(m): continue
            if all(self.known(m, f) for f in m['files']): g = self.check(m)
            else: g = {'man': m, 'need': [], 'old': '', 'bytes': 0, 'status': 'ok' if os.path.exists(self.path(m, m['launcher'])) else 'new'}
            g['class'] = self.kind(g); out.append(g)
        return out

    def played(self, gid, start=0, secs=0):
        # when a game was started from here last, and for how long it has run in all: {last, secs}
        if start or secs: r = self.state['played'].setdefault(gid, {'last': 0, 'secs': 0}); r['last'] = start or r['last']; r['secs'] += secs; self.save()
        return self.state['played'].get(gid, {})

    def verify(self, man):
        # reads every file of an installed game again, also those that look untouched: a card or a disk can go bad.  Gives the game as check() does, and how many files are wrong
        old = self.state['hashes']; mine = {self.path(man, f['path']): f for f in man['files'] if not f.get('keep')}; rec = self.state['games'].get(man['id'], {}); was = self.check(man)['status']
        tags = {p: old.pop(p) for p in mine if p in old}
        try:
            self.reading = [man['title'], 0, sum(f['size'] for f in man['files'] if not self.known(man, f)), time.time()]
            for p, f in mine.items(): self.local_sha(p, f['size'])
        except BaseException: old.update({p: t for p, t in tags.items() if p not in old}); raise
        finally: self.reading = None
        if was != 'box_newer' and rec.get('commit') == man['commit']: rec['broken'] = [f['path'] for p, f in mine.items() if self.local_sha(p, f['size']) != f['sha256']]
        g = self.check(man); self.save(); self.log(f"{man['id']}: files checked, {len(g['need'])} differ from the shelf: {[f['path'] for f in g['need']][:9]}"); return g

    def look(self, me_first=False):
        # me_first: a newer Updater comes before the games are read, which can take minutes; the list then holds only the Updater
        self.classes(); mans = self.shelf(); me = me_first and next((m for m in mans if m['id'] == SELF), None)
        if me and (g := self.check(me))['status'] == 'update': return [g]
        if not PC:                                             # moved to the other tab on another machine: the files follow here
            for m in mans:
                if self.chosen(m['id']): self.follow(m)
        games = []; mans = [m for m in mans if not self.gone(m)]
        for m in mans:
            self.reading = [m['title'], 0, sum(f['size'] for f in m['files'] if not self.known(m, f)), time.time()]
            try: games.append(self.check(m))
            finally: self.reading = None
        self.state['hashes'] = {p: v for p, v in self.state['hashes'].items() if os.path.exists(p)}
        self.save()
        return games

    # ---- Release and Dev: 'ports' or 'dev', like the two systems on Batocera.  Publishing says where a game starts, a button in the window moves it for every machine
    def rpc(self, name, args, timeout=15):
        q = urllib.request.Request(f'{ASK}/rest/v1/rpc/{name}', data=json.dumps(args).encode(), headers={'apikey': ASK_KEY, 'Content-Type': 'application/json', 'User-Agent': 'rosenau-updater'})
        with urllib.request.urlopen(q, timeout=timeout, context=CERTS) as r: b = r.read()
        return json.loads(b) if b.strip() else None

    def chosen(self, gid): return self.state['choice'].get(gid) or self.state['cloud'].get(gid)      # choice: made here and not sent yet

    def info(self, name):
        # the file of a branch info/..., asked for again only when it changes
        commit = next((r['object']['sha'] for r in self.refs if r['ref'] == 'refs/heads/info/' + name), None); c = self.state.get('info_' + name) or ['', {}]
        if commit and c[0] != commit:
            try: c = self.state['info_' + name] = [commit, self.get(f'/repos/{REPO}/contents/{name}.json?ref={commit}', raw=True)]; self.save()
            except SyncError as e: self.log(f'{name}: {e}')    # the copy from last time will do
        return c[1]

    # ---- the page of a game: branch info/pages holds pages.json (what every system shows the same) and the pictures, publish.py keeps both up to date
    def page(self, gid): return (self.state.get('info_pages') or ['', {}])[1].get(gid, {})      # what is known here: info('pages') asks

    def controls(self, gid):
        # what a game is played with on this system, the usual one first: [(name, is it made for that)].  A game that is not out here: on the first system it runs on
        c = self.page(gid).get('controls', {}); l = c.get(PLATFORM) or next((c[p] for p in NAMES if c.get(p)), [])
        return [(v.rstrip('*'), v.endswith('*')) for v in l]

    def systems(self, gid): h = self.page(gid).get('history', {}); return [p for p in NAMES if h.get(p)]      # the systems it can be had for

    def history(self, man, made=()):
        # every build of this game for this system, newest first: [{version, published, notes}].  A game without one here: the builds of the first system it runs on
        h = self.page(man['id']).get('history', {}); mine = [dict(e) for e in h.get(PLATFORM, [])]
        if man.get('version'): mine = [{k: man.get(k, '') for k in ('version', 'published', 'notes')}] + [e for e in mine if e['version'] != man['version']]
        else: mine = next(([dict(e) for e in h[p]] for p in NAMES if h.get(p)), [])
        return sorted(mine, key=lambda e: -e['published'])

    def picture(self, gid, load=False):
        # the picture of a game as a file here, or None.  load: fetch it when it is not here yet
        shot = self.page(gid).get('shot'); p = shot and f'{HOME}/pictures/{shot}.jpg'
        if not shot or not re.fullmatch('[0-9a-f]{40}', shot): return None
        if os.path.exists(p): return p
        if not load: return None
        with self.open(f'/repos/{REPO}/git/blobs/{shot}', raw=True) as r: b = r.read(4 << 20)
        if hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest() != shot: raise SyncError(f'{gid}: the picture arrived damaged')
        os.makedirs(HOME + '/pictures', exist_ok=True)
        with open(p + '.tmp', 'wb') as f: f.write(b)
        os.replace(p + '.tmp', p); return p

    def tidy_pictures(self):
        use = {str(e.get('shot')) + '.jpg' for e in (self.state.get('info_pages') or ['', {}])[1].values()}
        for n in os.listdir(HOME + '/pictures') if use and os.path.isdir(HOME + '/pictures') else (): n in use or rm(f'{HOME}/pictures/{n}')

    def classes(self):
        try: self.state['cloud'] = {r['game']: r['class'] for r in self.rpc('class_list', {}, 8) if r['class'] in ('ports', 'dev')}
        except (OSError, ValueError, KeyError, TypeError) as e: self.log(f'Release and Dev list: {e}')

    def send_classes(self):
        for gid, c in list(self.state['choice'].items()):
            try: self.rpc('class_set', {'p_word': self.info('settings').get('word', ''), 'p_game': gid, 'p_class': c})
            except (OSError, ValueError) as e: self.log(f'{gid} to {c} waits: {e}'); self.save(); return False
            self.log(f'{gid} is in {c} for every machine'); self.state['cloud'][gid] = c; del self.state['choice'][gid]
        self.save(); return True

    def kind(self, g):
        gid = g['man']['id']; c = self.chosen(gid)
        if c: return c
        if g['man']['system'] in ('ports', 'dev'): return g['man']['system']
        e = self.info('games').get(gid, {}).get('class') or self.state['kinds'].get(gid)
        if not e and not self.refs: return 'ports'             # not asked yet
        if not e:                                              # newer than the list: what its Batocera build says
            ref = next((r['object']['sha'] for r in self.refs if r['ref'] == 'refs/heads/game/' + gid), None)
            e = self.state['kinds'][gid] = self.get(f'/repos/{REPO}/contents/manifest.json?ref={ref}', raw=True)['system'] if ref else 'ports'
        return e

    def reclass(self, g, to):
        man = g['man']; why = self.info('games').get(man['id'], {}).get('stays')
        if why: raise SyncError(why)
        if not PC: self.relocate(man, to)
        self.state['choice'][man['id']] = to; self.save(); return self.send_classes()

    def follow(self, man):
        other = 'dev' if man['system'] == 'ports' else 'ports'; at = lambda s: os.path.exists(os.path.join(ROMS, s, man['launcher']))
        if at(man['system']) or not at(other): return
        to = man['system']; man['system'] = other
        try: self.relocate(man, to)
        except (SyncError, OSError) as e: self.log(f"{man['id']} stays in {other}: {e}")

    def relocate(self, man, to):
        # Batocera: the whole game with its saves goes to the other system's folder.  Everything is a rename on the same disk; when one fails all go back
        frm = man['system']; a, b = os.path.join(ROMS, frm), os.path.join(ROMS, to); run = man['launcher']
        if frm == to: return
        if not os.path.exists(f'{a}/{run}'): man['system'] = to; return               # not on this box
        entry = self.entry(man, frm); single = {run, run + '.keys'}; whole = set()
        for f in man['files']:
            self.path(man, f['path']); top = f['path'].split('/')[0]
            (whole if '/' in f['path'] and top not in ('images', 'videos', 'manuals') else single).add(top if '/' in f['path'] and top not in ('images', 'videos', 'manuals') else f['path'])
        if entry is not None:
            for t in entry:
                p = (t.text or '').strip()
                if p.startswith('./') and '..' not in p and p.count('/') == 2 and p.split('/')[1] in ('images', 'videos', 'manuals'): single.add(p[2:])
        names = [n for n in sorted(whole) + sorted(single) if os.path.lexists(f'{a}/{n}')]
        for n in names:
            if os.path.lexists(f'{b}/{n}'):
                if n in whole or n == run: raise SyncError(f"There is another {n} in {'Ports' if to == 'ports' else 'Dev'} already. Nothing was moved.")
                rm(f'{b}/{n}')                                 # a picture or a button file left from before
        links = []                                             # other games that borrow files from this one, and what this one borrows
        for s in ('ports', 'dev'):
            for d in (os.path.join(ROMS, s),) if os.path.isdir(os.path.join(ROMS, s)) else ():
                for g in os.scandir(d):
                    links += [(p, os.path.realpath(p)) for p in self.links(g) if os.path.exists(p)]
        moved = []
        now = lambda p: next((f'{b}/{n}' + p[len(f'{a}/{n}'):] for n in names if p == f'{a}/{n}' or p.startswith(f'{a}/{n}/')), p)
        try:
            for n in names: os.makedirs(os.path.dirname(f'{b}/{n}'), exist_ok=True); os.rename(f'{a}/{n}', f'{b}/{n}'); moved.append(n)
        except OSError as e:
            for n in reversed(moved): os.rename(f'{b}/{n}', f'{a}/{n}')
            raise SyncError(f'It could not be moved: {e}')
        real = os.path.realpath(ROMS)
        for p, target in links:
            q, t = now(p), os.path.join(ROMS, os.path.relpath(target, real)) if target.startswith(real + '/') else target
            t = now(t)
            if os.path.realpath(q) != os.path.realpath(t):
                try: os.symlink(t, q + '.gslink'); os.replace(q + '.gslink', q)
                except OSError as e: self.log(f'link {q}: {e}')
        self.state['hashes'] = {now(p): v for p, v in self.state['hashes'].items()}
        prev = f"{HOME}/prev/{man['id']}/prev.json"; old = read_json(prev, None)
        if old: old['system'] = to; write_json(prev, old)
        man['system'] = to; self.save(); self.log(f"{man['id']}: moved from {frm} to {to}, {len(names)} files and folders")
        self.remenu(man, frm, entry)

    def entry(self, man, system):
        # the game's entry in the Batocera menu: what the box has now (play count, favourite), else what came with the build
        out = None
        for src in (lambda: ET.parse(os.path.join(ROMS, system, 'gamelist.xml')).getroot(), lambda: ET.fromstring(man['gamelist'])):
            try: e = next((g for g in src().iter('game') if g.findtext('path') == './' + man['launcher']), None)
            except (OSError, ET.ParseError, KeyError): e = None
            if e is None: continue
            if out is None: out = e
            else: out.extend([t for t in e if out.find(t.tag) is None])
        return out

    def remenu(self, man, frm, entry):
        def post(what, system, e):
            x = ET.Element('gameList'); x.append(e)
            with urllib.request.urlopen(urllib.request.Request(f'{ES}/{what}/{system}', data=ET.tostring(x), headers={'Content-Type': 'text/xml'}), timeout=20) as r: self.log(f"{what} {system}: {r.status}")
        ghost = os.path.join(ROMS, frm, man['launcher'])       # the menu only forgets a game whose file it can delete
        try:
            with open(ghost, 'x'): pass
            old = ET.Element('game'); ET.SubElement(old, 'path').text = './' + man['launcher']; post('removegames', frm, old)
        except OSError as e: self.log(f'menu entry in {frm}: {e}')
        finally: rm(ghost)
        if entry is None: return
        try: post('addgames', man['system'], entry); self.state['games'].setdefault(man['id'], {})['listed'] = man.get('gamelist', ''); self.save()
        except OSError as e: self.log(f"menu entry in {man['system']}: {e}")

    # ---- games that this system does not have (yet), and asking for them
    def others(self, here):
        # every other game, from the shelves of the other systems and from the list in the branch info/games (titles, and games on no shelf at all)
        out, extra = {}, self.info('games')
        for r in self.refs:
            p = r['ref'].split('/'); commit = r['object']['sha']
            if len(p) == 4 and p[2] in SHELVES and p[3] != SELF and p[3] not in here: out.setdefault(p[3], {})[SHELVES[p[2]]] = commit
        for gid, e in extra.items():
            if gid not in here: out.setdefault(gid, {}); self.state['titles'][gid] = e['title']
        games = []
        for gid, on in out.items():
            if extra.get(gid, {}).get('gone'): continue
            if gid not in self.state['titles']: self.state['titles'][gid] = self.get(f'/repos/{REPO}/contents/manifest.json?ref={next(iter(on.values()))}', raw=True)['title']
            made = set(on) | set(extra.get(gid, {}).get('made', []))
            games.append({'man': {'id': gid, 'title': self.state['titles'][gid], 'version': '', 'system': '', 'published': 0}, 'need': [], 'bytes': 0, 'old': '',
                          'made': [n for k, n in NAMES.items() if k in made], 'status': 'asked' if self.state['requests'].get(gid, {}).get('on') else 'ask'})
        for gid in here: self.state['requests'].pop(gid, None)                    # it came: nothing left to ask for
        self.save()
        return sorted(games, key=lambda g: g['man']['title'].lower())

    def request(self, gid, on):
        self.state['requests'][gid] = {'on': on, 'sent': False}; self.save(); return self.send()

    def send(self):
        # requests wait here until they got through
        for gid, r in list(self.state['requests'].items()):
            if r['sent']: continue
            box = self.state.setdefault('box', str(uuid.uuid4()))
            try: self.rpc('request_set', {'p_box': box, 'p_game': gid, 'p_platform': PLATFORM, 'p_on': r['on']})
            except OSError as e: self.log(f'request for {gid} waits: {e}'); self.save(); return False
            self.log(f"request for {gid}: {'sent' if r['on'] else 'taken back'}")
            if r['on']: r['sent'] = True
            else: del self.state['requests'][gid]
        self.save(); return True

    def record(self, man, **more):
        self.state['games'][man['id']] = dict(version=man['version'], commit=man['commit'], when=int(time.time()),
                                              files={f['path']: f['sha256'] for f in man['files'] if not f.get('keep')}, **more)
        for f in man['files']:                                 # just checked: no need to read the whole game again next time
            p = self.path(man, f['path'])
            if not f.get('keep') and os.path.exists(p): st = os.stat(p); self.state['hashes'][p] = [st.st_size, st.st_mtime_ns, f['sha256']]

    # ---- download and install
    def chunk(self, c, d, tell):
        dst = f"{d}/{c['sha256']}"
        if os.path.exists(dst) and os.path.getsize(dst) == c['size'] and sha_file(dst) == c['sha256']: tell(c['size']); return dst
        err = None
        for n in range(4):
            got = 0; h = hashlib.sha256()
            try:
                with self.open(f"/repos/{REPO}/git/blobs/{c['blob']}", raw=True) as r, open(dst + '.part', 'wb') as f:
                    for b in iter(lambda: r.read(1 << 18), b''):
                        if self.stop: raise Stopped('Stopped.')
                        f.write(b); h.update(b); got += len(b); tell(len(b))
                if h.hexdigest() == c['sha256']: os.replace(dst + '.part', dst); return dst
                err = 'a damaged piece'
            except (KeyProblem, Stopped): raise
            except (OSError, SyncError, ValueError) as e: err = e
            except Exception as e: err = e                    # http.client.IncompleteRead and friends
            tell(-got); self.log(f"piece {c['sha256'][:8]}: {err}, try {n + 1}"); time.sleep(1 + 2 * n)
        raise SyncError('The download broke off. Run the Installer again to go on from here.')

    def install(self, g, tell=lambda done, total, what: None):
        man, need = g['man'], g['need']; gid = man['id']; d = f'{HOME}/staging/{gid}'
        os.makedirs(d, exist_ok=True)
        want = {c['sha256'] for f in need for c in f['chunks']}
        for n in os.listdir(d):
            if n not in want: rm(f'{d}/{n}')
        total = g['bytes']; done = [0]; have = {}              # small files share a piece: fetch and check it once
        left = {}
        for f in need:
            for c in f['chunks']: left[c['sha256']] = left.get(c['sha256'], 0) + 1
        room = total + sum(f['size'] for f in need) + SPARE
        if shutil.disk_usage(HOME).free < room: raise SyncError(f'The disk is too full: {room >> 20} MB must be free.')

        def step(n): done[0] += n; tell(done[0], total, 'DOWNLOADING')
        ready = []
        try:
            for f in need:
                dst = self.path(man, f['path']); self.folder(os.path.dirname(dst)); tmp = dst + '.gsnew'; ready.append((f, dst, tmp))
                for c in f['chunks']:
                    if c['sha256'] not in have: have[c['sha256']] = self.chunk(c, d, step)
                tell(done[0], total, 'UNPACKING')
                self.join([have[c['sha256']] for c in f['chunks']], tmp, f)
                for c in f['chunks']:
                    left[c['sha256']] -= 1
                    if not left[c['sha256']]: rm(have[c['sha256']])
        except BaseException:
            for _, _, tmp in ready: rm(tmp)
            raise
        tell(total, total, 'INSTALLING')
        first = self.defaults(man) if g['status'] == 'new' else {}
        # everything is here and checked: swap.  Data first, programs and the launcher last
        ready.sort(key=lambda r: (r[0]['path'] == man['launcher'], bool(r[0].get('exec'))))
        fix = g.get('repair'); undo = self.can_undo(gid)         # a repair keeps the build before, and no copy of the damaged files
        prev = f'{HOME}/prev/{gid}'; old = {'id': gid, 'version': g['old'] or 'the build before', 'system': man['system'], 'files': []}
        if not fix: shutil.rmtree(prev, ignore_errors=True); os.makedirs(prev)
        for i, (f, dst, tmp) in enumerate(ready):
            had = os.path.exists(dst)
            if not fix: old['files'].append({'path': f['path'], 'saved': str(i) if had else None}); write_json(prev + '/prev.json', old)
            try:
                if had and not fix: move(dst, f'{prev}/{i}')
                os.replace(tmp, dst)
            except PermissionError:                            # Windows does not let go of a running program
                for _, _, t in ready[i:]: rm(t)
                raise SyncError(f"Close {man['title']} first, then try again.")
            # a build left waiting as .new would be swapped in over this one by the game's own launcher
            rm(dst + '.new'); rm(dst + '.new.md5')
        for rel in man.get('drop', []) if not fix else ():
            p = self.path(man, rel)
            if os.path.isfile(p):
                n = str(len(old['files'])); old['files'].append({'path': rel, 'saved': n}); write_json(prev + '/prev.json', old); move(p, f'{prev}/{n}')
        for p, text in first.items():
            try:
                self.folder(os.path.dirname(p))
                with open(p + '.gsnew', 'w', encoding='utf-8', newline='') as f: f.write(text)
                os.replace(p + '.gsnew', p)
            except OSError as e: self.log(f'{gid}: settings {p}: {e}')      # the game then starts with its own
        shutil.rmtree(d, ignore_errors=True)
        self.record(man, can_undo=undo if fix else g['status'] != 'new'); self.save()
        self.log(f"{gid}: {g['old'] or '?'} -> {man['version']}, {len(ready)} files")

    def defaults(self, man):
        # the settings a game starts with on a machine that never had it: branch info/defaults, written by requests/defaults.py.  "roms:" = beside the game, "home:" = in the player's
        # .config or .local/share.  Only files that are not there now, so nobody's own settings are ever touched
        out = {}
        for k, text in self.info('defaults').get(PLATFORM, {}).get(man['id'], {}).items():
            where, rel = k.split(':', 1)
            if where == 'roms': p = self.path(man, rel)
            elif where == 'home' and not PC and rel.startswith(('.config/', '.local/share/')) and not any(x in ('', '.', '..') for x in rel.split('/')): p = os.path.join(os.path.expanduser('~'), rel)
            else: self.log(f"{man['id']}: settings for {k} skipped"); continue
            if not os.path.lexists(p): out[p] = text
        return out

    def folder(self, d):
        # a link into another game's folder that is gone: this game gets a folder of its own there
        x = d
        while len(x) > len(ROMS):
            if os.path.islink(x) and not os.path.exists(x): rm(x)
            x = os.path.dirname(x)
        os.makedirs(d, exist_ok=True)

    def join(self, parts, tmp, f):
        class Cat:                                             # the pieces as one stream
            def __init__(s): s.it = iter(parts); s.f = None
            def read(s, n=-1):
                while True:
                    if s.f is None:
                        p = next(s.it, None)
                        if p is None: return b''
                        s.f = open(p, 'rb')
                    b = s.f.read(n)
                    if b: return b
                    s.f.close(); s.f = None
        if 'at' in f:                                          # one of many small files in a shared piece
            with open(parts[0], 'rb') as p: p.seek(f['at']); raw = io.BytesIO(p.read(f['len']))
        else: raw = Cat()
        src = gzip.GzipFile(fileobj=raw) if f.get('gz') else raw
        h = hashlib.sha256()
        with open(tmp, 'wb') as o:
            for b in iter(lambda: src.read(1 << 20), b''): o.write(b); h.update(b)
            o.flush(); os.fsync(o.fileno())
        if h.hexdigest() != f['sha256']: raise SyncError(f"{f['path']} came out damaged, nothing was changed.")
        os.chmod(tmp, 0o755 if f.get('exec') else 0o644)

    def can_undo(self, gid): return bool(self.state['games'].get(gid, {}).get('can_undo')) and os.path.exists(f'{HOME}/prev/{gid}/prev.json')

    def undo(self, man):
        prev = f"{HOME}/prev/{man['id']}"; old = read_json(prev + '/prev.json', None)
        if not old: raise SyncError('There is no older build to go back to.')
        for f in reversed(old['files']):
            p = self.path({'id': man['id'], 'system': old['system']}, f['path'])
            if f['saved'] is None: rm(p)
            elif os.path.exists(f"{prev}/{f['saved']}"): move(f"{prev}/{f['saved']}", p)
        shutil.rmtree(prev, ignore_errors=True)
        self.state['games'][man['id']] = {'version': old['version'], 'held': man['commit'], 'files': {}}; self.save()
        self.log(f"{man['id']}: back to {old['version']}")

    # ---- uninstall
    def links(self, g):
        # the links in a game's folder, down to game/data/music/x
        near = [(g, 0)]; out = []
        for e, deep in near:
            if e.is_symlink(): out.append(e.path)
            elif deep < 3 and e.is_dir():
                try: near += [(x, deep + 1) for x in os.scandir(e.path)]
                except OSError: pass
        return out

    def lent(self, man):
        # files of this game that another game reaches through a link: (link, what it points to)
        out = []; own = {f['path'].split('/')[0] for f in man['files'] if '/' in f['path']}
        for s in ('ports', 'dev') if not PC else ():
            d = os.path.join(ROMS, s)
            for g in os.scandir(d) if os.path.isdir(d) else ():
                if s == man['system'] and g.name in own: continue
                out += [os.path.realpath(p) for p in self.links(g)]
        return out

    def uninstall(self, man):
        # only what can be downloaded again goes; saves, changed settings and anything else that is not from the shelf stays for the next time
        if man.get('partial'): raise SyncError('Only its newest files are in the Installer, so it could not be installed again.')
        run = self.path(man, man['launcher']); lent = self.lent(man); rec = self.state['games'].get(man['id'], {}); n = size = 0; dirs = {os.path.dirname(run)}
        same = lambda p, h: os.path.isfile(p) and self.local_sha(p) == h
        go = [p for f in man['files'] if (p := self.path(man, f['path'])) != run and (not f.get('keep') or same(p, f['sha256']))]
        go += [p for rel, h in rec.get('files', {}).items() if (p := self.path(man, rel)) not in go and p != run and same(p, h)]      # left from an older build
        try: rm(run)                                           # first: Windows does not let go of a running game, and then nothing has changed
        except PermissionError: raise SyncError(f"Close {man['title']} first, then try again.")
        base = os.path.join(ROMS, *([] if PC else [man['system']])); links = set()
        for p in go:
            at = base; way = None                              # a folder of this game can be a link into another game's: only the link goes
            for x in os.path.relpath(p, base).split(os.sep)[:-1]:
                at = os.path.join(at, x)
                if os.path.islink(at): way = at; break
            if way: links.add(way); dirs.add(os.path.dirname(way)); continue
            r = os.path.realpath(p) if not os.path.islink(p) else p
            if any(r == t or r.startswith(t + os.sep) for t in lent): self.log('stays, another game uses it:', p); continue
            try:
                if os.path.isfile(p): size += os.path.getsize(p); rm(p); n += 1
            except OSError as e: self.log(f'could not remove {p}: {e}')
            dirs.add(os.path.dirname(p))
        for l in links: rm(l)
        shared = {os.path.join(base, x) for x in ('images', 'videos', 'manuals')}
        for d in sorted(dirs, key=len, reverse=True):
            while d.startswith(base + os.sep) and d not in shared:
                try: os.rmdir(d)
                except OSError: break                          # something is left in it
                d = os.path.dirname(d)
        shutil.rmtree(f"{HOME}/prev/{man['id']}", ignore_errors=True); self.state['games'].pop(man['id'], None)
        self.state['hashes'] = {p: v for p, v in self.state['hashes'].items() if os.path.exists(p)}; self.save()
        self.log(f"{man['id']}: uninstalled, {n} files, {size >> 20} MB")
        if not PC: self.remenu(man, man['system'], None)

    # ---- the Batocera menu
    def menu(self, mans):
        # EmulationStation merges the entries into its own gamelist, so its play counts and favourites stay
        for m in mans:
            if not m.get('gamelist') or self.state['games'].get(m['id'], {}).get('listed') == m['gamelist']: continue
            try:
                q = urllib.request.Request(f"{ES}/addgames/{m['system']}", data=m['gamelist'].encode(), headers={'Content-Type': 'text/xml'})
                with urllib.request.urlopen(q, timeout=20) as r: self.log(f"menu entry for {m['id']}: {r.status}")
                self.state['games'][m['id']]['listed'] = m['gamelist']; self.save()
            except OSError as e: self.log(f"menu entry for {m['id']} failed: {e}")

    def notify(self, text):
        try: urllib.request.urlopen(urllib.request.Request(ES + '/notify', data=text.encode(), headers={'Content-Type': 'text/plain'}), timeout=5).close()
        except OSError as e: self.log(f'notify: {e}')
