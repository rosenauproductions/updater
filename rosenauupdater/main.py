#!/usr/bin/env python3
# ROSENAU PRODUCTIONS UPDATER: installs our games on this Batocera box and brings them to the newest build.  No arguments: the window.  --auto: no window, update what is installed.
import os, subprocess, sys, threading, time, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine
from engine import PC, PLATFORM, SELF, KeyProblem, Stopped, Sync, SyncError

AGAIN = 77                                                     # exit code: RosenauUpdater.sh starts the new version of this tool

def log(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)
def play(sync, man):
    # Windows and Mac: this window is also where the games are started
    p = sync.path(man, man['launcher'])
    log('starting', p)
    if PLATFORM == 'mac' and '.app/' in p: subprocess.Popen(['/usr/bin/open', p[:p.index('.app/') + 4]])
    else: subprocess.Popen([p], cwd=os.path.dirname(p))

def mb(n): return f'{n / 1048576:.0f} MB' if n >= 10 << 20 else f'{n / 1048576:.1f} MB'


class Worker:
    # one job at a time beside the window; the window only reads these fields
    def __init__(self):
        self.sync = Sync(log); self.games = []; self.note = ''; self.error = ''; self.need_key = False
        self.now = None; self.queue = []; self.done = 0; self.total = 0; self.what = ''; self.rate = 0.0
        self.busy = False; self.changed = []; self.restart = False; self.failed = {}

    def run(self, job, *a):
        if self.busy: return
        self.busy = True; self.error = ''; self.sync.stop = False
        def go():
            try: job(*a)
            except KeyProblem as e: self.need_key = True; self.error = '' if not self.sync.key() else str(e); log(e)
            except Stopped: log('stopped')
            except SyncError as e: self.error = str(e); log(e)
            except Exception as e: self.error = f'Something went wrong: {e}'; traceback.print_exc()
            self.now = None; self.queue = []; self.busy = False
        threading.Thread(target=go, daemon=True).start()

    def look(self):
        self.note = 'Looking for new builds'
        games = self.sync.look(); me = next((g for g in games if g['man']['id'] == SELF), None)
        self.games = [g for g in games if g['man']['id'] != SELF]; self.need_key = False
        if me and me['status'] == 'update':
            self.note = 'Updating the Updater itself'
            try: self.sync.install(me); self.restart = True; return
            except OSError as e: log('cannot update itself here:', e)        # a Mac app that was never moved out of Downloads runs from a read-only place
        self.note = ''
        order = {'update': 0, 'new': 1}
        self.games.sort(key=lambda g: order.get(g['status'], 2))          # what can be done comes first, each group by name

    def pull(self, games):
        for i, g in enumerate(games):
            self.now = g; self.queue = games[i + 1:]; self.done = 0; self.total = g['bytes']; t = [time.time(), 0]
            def tell(done, total, what):
                self.done, self.total, self.what = done, total, what
                dt = time.time() - t[0]
                if dt > 0.7: self.rate = max(0, done - t[1]) / dt; t[0] = time.time(); t[1] = done
            try: self.sync.install(g, tell)
            except (KeyProblem, Stopped): raise
            except (SyncError, OSError) as e: self.failed[g['man']['id']] = str(e); log(g['man']['id'], e); continue
            self.failed.pop(g['man']['id'], None); self.changed.append(g['man']); g['status'] = 'ok'; g['fresh'] = True; g['need'] = []
        self.now = None
        if not PC: self.sync.menu([g['man'] for g in games if g['status'] == 'ok'])

    def undo(self, g):
        self.sync.undo(g['man']); g.update(self.sync.check(g['man'])); g.pop('fresh', None)


def auto(only=None):
    s = Sync(log); names = []
    try: games = s.look()
    except SyncError as e: s.notify(f'Rosenau Updater: {e}'); log(e); return 1
    bad = 0
    for g in games:
        if (g['man']['id'] in only) if only else g['status'] == 'update':
            if g['status'] in ('ok', 'needs_full'): continue
            try: s.install(g); s.menu([g['man']]); names.append(f"{g['man']['title']} {g['man']['version']}")
            except (SyncError, OSError) as e: log(g['man']['id'], e); bad = 1
    s.notify('Rosenau Updater: ' + (', '.join(names) if names else 'a download failed' if bad else 'every game is up to date'))
    return bad


if __name__ == '__main__':
    if PC and '--auto' not in sys.argv:                        # no terminal there: the log goes into a file
        os.makedirs(engine.HOME, exist_ok=True); sys.stdout = sys.stderr = open(engine.HOME + '/updater.log', 'w', encoding='utf-8', errors='replace')
    if '--auto' in sys.argv: sys.exit(auto(sys.argv[sys.argv.index('--auto') + 1:]))
    try: import pygame
    except ImportError: log('no pygame on this box, updating without a window'); sys.exit(auto())
    import window
    rc = window.run(Worker(), AGAIN)
    if rc == AGAIN and PC: subprocess.Popen([sys.executable, os.path.abspath(__file__)]); rc = 0
    sys.exit(rc)
