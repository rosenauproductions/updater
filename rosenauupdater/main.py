#!/usr/bin/env python3
# ROSENAU PRODUCTIONS UPDATER: installs our games on this Batocera box and brings them to the newest build.  No arguments: the window.  --auto: no window, update what is installed.
import os, shutil, subprocess, sys, threading, time, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine, machine
from engine import PC, PLATFORM, SELF, KeyProblem, Stopped, Sync, SyncError

AGAIN = 77                                                     # exit code: RosenauUpdater.sh starts the new version of this tool
BACK = 78                                                      # exit code: RosenauUpdater.sh starts the game named in HOME/back

def log(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)
def play(sync, man, stay=False):
    # Windows and Mac: this window is also where the games are started.  stay: the program given back runs for as long as the game does
    p = sync.path(man, man['launcher'])
    log('starting', p)
    if PLATFORM == 'mac' and '.app/' in p: return subprocess.Popen(['/usr/bin/open'] + ['-W'] * stay + [p[:p.index('.app/') + 4]])
    return subprocess.Popen([p], cwd=os.path.dirname(p), env={k: v for k, v in os.environ.items() if k != 'SDL_WINDOWS_DPI_AWARENESS'})      # that one is a setting of this window

def stamp(p):
    try: st = os.stat(p); return st.st_size, st.st_mtime_ns
    except OSError: return None

def mb(n): return f'{n / 1048576:.0f} MB' if n >= 10 << 20 else f'{n / 1048576:.1f} MB'


class Worker:
    # one job at a time beside the window; the window only reads these fields
    def __init__(self):
        self.sync = Sync(log); self.games = []; self.note = ''; self.error = ''; self.need_key = False
        self.now = None; self.queue = []; self.done = 0; self.total = 0; self.what = ''; self.rate = 0.0
        self.busy = False; self.changed = []; self.restart = False; self.failed = {}
        self.running = {}; self.back = 0; self.loose = False                    # the games started from here that still run; back: when the last one ended; loose: it updated itself and started again on its own
        self.want = ''; self.machine = None; self.said = ''                      # said: how the last job ended, for the headline

    def run(self, job, *a):
        if self.busy: return
        self.busy = True; self.error = self.said = ''; self.sync.stop = False
        def go():
            try: job(*a)
            except KeyProblem as e: self.need_key = True; self.error = '' if not self.sync.key() else str(e); log(e)
            except Stopped: log('stopped')
            except SyncError as e: self.error = str(e); log(e)
            except Exception as e: self.error = f'Something went wrong: {e}'; traceback.print_exc()
            self.now = None; self.queue = []; self.busy = False
        threading.Thread(target=go, daemon=True).start()

    def examine(self, screen=None): threading.Thread(target=self.rater, args=(screen,), daemon=True).start(); threading.Thread(target=self.painter, daemon=True).start()

    def painter(self):
        # beside everything else: fetches the pictures of the games, the one on the screen (want) first.  They stay on this machine
        tried = {}; tidy = False
        while True:
            time.sleep(.1); games = list(self.games); ids = [self.want] * bool(self.want) + [g['man']['id'] for g in games]
            for i in ids:
                shot = self.sync.page(i).get('shot')
                if not shot or tried.get(shot, 0) > time.time() or self.sync.picture(i): continue
                try: self.sync.picture(i, True)
                except (SyncError, OSError) as e: tried[shot] = time.time() + 60; log('picture', i, e)
                break
            else:
                if games and not tidy: tidy = True; self.sync.tidy_pictures()
                time.sleep(.3)

    def rater(self, screen):
        # beside everything else: what this machine is made of, then for each game whether it suits it.  A game whose 'rating' is taken out gets a new one
        fake = os.environ.get('UPDATER_MACHINE'); p = machine.profile(engine.ROMS if os.path.isdir(engine.ROMS) else engine.HOME, screen)
        if fake: p.update(engine.read_json(fake, {}))
        self.machine = p; log('this machine:', {k: v for k, v in p.items() if v})
        while True:
            for g in [g for g in list(self.games) if 'rating' not in g and g['status'] not in ('ask', 'asked')]:
                try: g['rating'] = self.rating(g)
                except Exception as e: g['rating'] = (machine.UNKNOWN, ['It could not be worked out here.']); log('rating', g['man']['id'], repr(e))
            time.sleep(.2)

    def rating(self, g):
        m = g['man']; need = {**self.sync.info('games').get(m['id'], {}), **{k: m[k] for k in ('weight', 'gl') if m.get(k)}}
        here = g['status'] in ('ok', 'update', 'held', 'box_newer'); speed = machine.measured(self.sync.path(m, m['launcher']), m['id'], self.machine['hz']) if here else None
        self.machine['free'] = shutil.disk_usage(engine.HOME).free
        return machine.rate(self.machine, need, g['bytes'] + sum(f['size'] for f in g['need']) + engine.SPARE, here, speed)

    def start(self, g):
        # Windows and Mac: starts a game and keeps an eye on it until it ends
        m = g['man']; gid = m['id']
        if gid in self.running: return
        self.failed.pop(gid, None); exe = self.sync.path(m, m['launcher']); was = stamp(exe); p = play(self.sync, m, True); t = time.time(); self.running[gid] = {'man': m, 'since': t}
        self.sync.played(gid, start=int(t))
        def watch():
            rc = p.wait(); secs = time.time() - t; log(gid, f'ended after {secs:.0f} s, code {rc}'); self.sync.played(gid, secs=int(secs))
            if rc and secs < 5: self.failed[gid] = 'It closed again right away. "Check files" in its menu finds out if a file is damaged.'
            self.running.pop(gid, None); self.back = time.time()
            if stamp(exe) != was: self.loose = True; self.run(self.look)      # it updated itself meanwhile
        threading.Thread(target=watch, daemon=True).start()

    def look(self, known=True):
        self.note = 'Looking for new builds'; self.sync.say = lambda t: setattr(self, 'note', t)
        if PC and known and not self.games:                    # what is installed can be played at once, also without internet
            try: self.games = self.sync.known_games()
            except (SyncError, OSError, KeyError, ValueError) as e: log('games known from last time:', e)
        try: self.look_up()
        finally: self.sync.say = lambda t: None

    def look_up(self):
        games = self.sync.look(True); me = next((g for g in games if g['man']['id'] == SELF), None)
        self.need_key = False
        if me and me['status'] == 'update':
            self.note = f"The Installer updates itself to {me['man']['version']}"
            try: self.sync.install(me); self.restart = True; return
            except OSError as e: log('cannot update itself here:', e); games = self.sync.look()        # a Mac app that was never moved out of Downloads runs from a read-only place
        if me and me['status'] == 'ok' and not PC: self.sync.menu([me['man']])        # its own name and picture in the Batocera menu, when they changed
        self.sync.info('pages'); self.note = ''; games = [g for g in games if g['man']['id'] != SELF]
        for g in games: self.sort_in(g)
        order = {'update': 0, 'new': 1}
        games.sort(key=lambda g: order.get(g['status'], 2))          # what can be done comes first, each group by name
        self.games = games
        try:
            more = self.sync.others({g['man']['id'] for g in games})      # last: what other systems have
            for g in more: self.sort_in(g)
            self.games = games + more
        except (SyncError, OSError, KeyError, ValueError) as e: log('games of other systems:', e)
        self.sync.send(); self.sync.send_classes()

    def sort_in(self, g):
        try: g['class'] = self.sync.kind(g)
        except (SyncError, OSError, KeyError, ValueError) as e: g['class'] = 'ports'; log(e)

    def reclass(self, g, to):
        g['late'] = not self.sync.reclass(g, to); g['class'] = to; self.said = f"{g['man']['title']} is {'Release' if to == 'ports' else 'Dev'} now."

    def request(self, g):
        on = g['status'] == 'ask'; g['status'] = 'asked' if on else 'ask'
        g['waits'] = not self.sync.request(g['man']['id'], on)

    def pull(self, games):
        for i, g in enumerate(games):
            if g['man']['id'] in self.running: self.failed[g['man']['id']] = 'It is running. Close the game first, then update it.'; continue
            self.now = g; self.queue = games[i + 1:]; self.done = 0; self.total = g['bytes']; t = [time.time(), 0]
            def tell(done, total, what):
                self.done, self.total, self.what = done, total, what
                dt = time.time() - t[0]
                if dt > 0.7: self.rate = max(0, done - t[1]) / dt; t[0] = time.time(); t[1] = done
            try: self.sync.install(g, tell)
            except (KeyProblem, Stopped): raise
            except (SyncError, OSError) as e: self.failed[g['man']['id']] = str(e); log(g['man']['id'], e); continue
            self.failed.pop(g['man']['id'], None); self.changed.append(g['man']); g['status'] = 'ok'; g['old'] = g['man']['version']; g['fresh'] = True; self.said = f"{g['man']['title']} is " + ('repaired.' if g.pop('repair', None) else 'ready to play.'); g.pop('gone', None); g['need'] = []; g.pop('rating', None)
        self.now = None
        if len(games) > 1 and self.said: self.said = 'The updates are installed.'
        if not PC: self.sync.menu([g['man'] for g in games if g['status'] == 'ok'])

    def only(self, gid):
        # a game closed itself to be updated: look, install that one, and the window goes back to the game
        self.look(False)
        if self.restart: return
        g = next((g for g in self.games if g['man']['id'] == gid), None)
        if g: self.games = [g]
        if g and g['status'] == 'update': self.pull([g])

    def uninstall(self, g):
        try: self.sync.uninstall(g['man'])
        finally: g.update(self.sync.check(g['man']))
        g.pop('fresh', None); g['gone'] = True; g.pop('repair', None); g.pop('rating', None); self.said = f"{g['man']['title']} is uninstalled."; self.failed.pop(g['man']['id'], None)

    def undo(self, g):
        self.sync.undo(g['man']); g.update(self.sync.check(g['man'])); g.pop('fresh', None); self.said = f"{g['man']['title']} is back on the build before."

    def verify(self, g):
        self.sync.say = lambda t: setattr(self, 'note', t)
        try: g.pop('repair', None); g.update(self.sync.verify(g['man']))
        finally: self.sync.say = lambda t: None
        t = g['man']['title']; n = len(g['need']); g.pop('rating', None)
        self.said = f"{t}: all {len(g['man']['files'])} files are right." if not n else f"{t}: {n} file{'s are' if n > 1 else ' is'} damaged or missing." if g.get('repair') else f"{t}: {n} file{'s' if n > 1 else ''} differ{'' if n > 1 else 's'} from the newest build."


def auto(only=None):
    s = Sync(log); names = []
    try: games = s.look()
    except SyncError as e: s.notify(f'Rosenau Games Installer: {e}'); log(e); return 1
    bad = 0
    for g in games:
        if (g['man']['id'] in only) if only else g['status'] == 'update':
            if g['status'] in ('ok', 'needs_full'): continue
            try: s.install(g); s.menu([g['man']]); names.append(f"{g['man']['title']} {g['man']['version']}")
            except (SyncError, OSError) as e: log(g['man']['id'], e); bad = 1
    s.notify('Rosenau Games Installer: ' + (', '.join(names) if names else 'a download failed' if bad else 'every game is up to date'))
    return bad


def arg(name): return sys.argv[sys.argv.index(name) + 1] if name in sys.argv[:-1] else None

def wait_for(pid):
    # Windows does not replace a program that is still closing
    if PLATFORM == 'windows':
        import ctypes; k = ctypes.windll.kernel32; k.OpenProcess.restype = ctypes.c_void_p; h = k.OpenProcess(0x100000, False, pid)
        if h: k.WaitForSingleObject(ctypes.c_void_p(h), 20000); k.CloseHandle(ctypes.c_void_p(h))
        return
    for _ in range(100):
        try: os.kill(pid, 0)
        except OSError: return
        time.sleep(.2)

def to_game(sync, man):
    # to the game that asked for the update
    if PC: play(sync, man); return 0
    with open(engine.HOME + '/back', 'w') as f: f.write(sync.path(man, man['launcher']))
    return BACK


if __name__ == '__main__':
    if PC and '--auto' not in sys.argv:                        # no terminal there: the log goes into a file
        os.makedirs(engine.HOME, exist_ok=True); sys.stdout = sys.stderr = open(engine.HOME + '/updater.log', 'w', encoding='utf-8', errors='replace')
    if '--auto' in sys.argv: sys.exit(auto(sys.argv[sys.argv.index('--auto') + 1:]))
    try: import pygame
    except ImportError: log('no pygame on this box, updating without a window'); sys.exit(auto())
    if PC:                                                     # where a game finds this tool
        with open(engine.HOME + '/command.txt.tmp', 'w', encoding='utf-8') as f: f.write(sys.executable + '\n' + os.path.dirname(os.path.abspath(__file__)) + '\n')
        os.replace(engine.HOME + '/command.txt.tmp', engine.HOME + '/command.txt')
    if arg('--wait') and arg('--wait').isdigit(): wait_for(int(arg('--wait')))
    before = ''                                                # the version that ran here last: the window says when it has updated itself
    try:
        with open(engine.HOME + '/version.txt') as f: before = f.read().strip()
    except OSError: before = '1.1' if SELF in engine.read_json(engine.HOME + '/state.json', {}).get('games', {}) else ''
    log('version', engine.VERSION, f'(before: {before})' if before != engine.VERSION else '')
    os.makedirs(engine.HOME, exist_ok=True)
    with open(engine.HOME + '/version.txt', 'w') as f: f.write(engine.VERSION + '\n')
    import window
    rc = window.run(Worker(), AGAIN, arg('--update'), bool(before) and before != engine.VERSION)
    if rc == AGAIN and PC: subprocess.Popen([sys.executable, os.path.abspath(__file__), *sys.argv[1:]]); rc = 0
    sys.exit(rc)
