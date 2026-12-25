#!/usr/bin/env python3
# check.py GAME: a running game asks if a newer build of itself is out (see ../game/rosenau_update.h).
# The answer is HOME/check/GAME.txt: version, download size, one line of notes; no file when there is nothing to offer.  Says nothing, changes nothing else.
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine
from engine import HOME, SyncError, Sync


def newer(s, gid):
    mans = s.shelf(gid); g = None
    if not mans: return None
    man = mans[0]; rec = s.state['games'].get(gid, {})
    if man['commit'] in (rec.get('commit'), rec.get('held')): return None      # the usual answer, one small question to GitHub
    g = s.check(man)
    return g if g['status'] == 'update' else None


def main(gid):
    p = f'{HOME}/check/{gid}.txt'
    os.makedirs(HOME + '/check', exist_ok=True); engine.rm(p)
    s = Sync(lambda *a: None)
    if not s.key(): return
    try: g = newer(s, gid)
    except (SyncError, OSError, KeyError, ValueError): return   # no internet: the game just goes on
    if not g: return
    one = lambda t: ' '.join(str(t).split())
    with open(p + '.tmp', 'w', encoding='utf-8') as f: f.write(f"{one(g['man']['version'])}\n{g['bytes']}\n{one(g['man'].get('notes', ''))}\n")
    os.replace(p + '.tmp', p)


if __name__ == '__main__' and len(sys.argv) > 1 and sys.argv[1].isalnum(): main(sys.argv[1])
