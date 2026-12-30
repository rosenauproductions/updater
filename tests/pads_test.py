"""Controllers:  pads_test.py APP_FOLDER.  SDL's own virtual joysticks are plugged into the real window, on any system; a pipe stands in for a Wii remote."""
import ctypes, glob, os, struct, sys, tempfile, threading, time, types
app = os.path.abspath(sys.argv[1]); app = app + '/app' if os.path.isdir(app + '/app') else app; sys.path.insert(0, app)
os.environ.setdefault('UPDATER_HOME', tempfile.mkdtemp()); os.environ['SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS'] = '1'
import pygame, main, pads, window
def ok(c, what):
    if not c: sys.exit('FAILED: ' + what)
    print('ok', what, flush=True)
d = os.path.dirname(pygame.__file__)
libs = [p for pat in ('/../pygame.libs/libSDL2-2*', '/SDL2.dll', '/.dylibs/libSDL2-2*', '/.dylibs/libSDL2.*') for p in glob.glob(d + pat)]
sdl = ctypes.CDLL(libs[0])
def plug(kind): i = sdl.SDL_JoystickAttachVirtual(kind, 6, 15, 1); ok(i >= 0, f'virtual joystick, kind {kind}'); return i
calls = []; games = [{'man': {'id': c, 'title': c, 'version': '1', 'system': 'ports', 'published': 1, 'files': [{'size': 1}]}, 'status': 'ok' if c == 'f' else 'new', 'need': [], 'bytes': 1, 'class': 'dev' if c in 'gh' else 'ports'} for c in 'abcdefgh']
sync = types.SimpleNamespace(stop=False, can_undo=lambda i: False, info=lambda n: {}, page=lambda i: {'players': '1-4'}, controls=lambda i: [('pad', True), ('keyboard', False), ('newer', False)], systems=lambda i: ['batocera', 'windows', 'mac', 'wiiu'], history=lambda m, made=(): [], played=lambda i: {'last': 1} if i == 'f' else {}, picture=lambda i, load=False: None)
class W:
    def examine(self, *a): pass
    games = games; queue = []; failed = {}; running = {}; back = 0; loose = False; start = lambda self, g: calls.append(('play', g['man']['id'])); now = None; busy = False; restart = False; need_key = False; error = note = said = ''; verify = 'verify'; only = None; sync = sync; look = 'look'; pull = 'pull'; reclass = 'move'; uninstall = 'uninstall'
    def run(self, f, *a): calls.append((f, (a[0][0] if f == 'pull' else a[0])['man']['id'] + (a[1] if f == 'move' else '') if a else ''))
make = lambda: window.Win()
def play(steps):
    # the real window loop runs here; the steps press buttons from inside its clock
    calls.clear(); todo = list(steps); real = pygame.time.Clock; t = [time.time() + .5]
    class C:
        def __init__(self): self.c = real()
        def tick(self, n):
            self.c.tick(n)
            if todo and time.time() > t[0]: f, wait = todo.pop(0); f(); t[0] = time.time() + wait
    pygame.time.Clock = C; end = threading.Timer(15, os._exit, (3,)); end.daemon = True; end.start()
    try: r = window.run(W(), 'again')
    finally: pygame.time.Clock = real; end.cancel()
    return [c for c in calls if c[0] in ('pull', 'move', 'uninstall', 'verify', 'play')]
J = {}
def grab(n):
    sdl.SDL_JoystickFromInstanceID.restype = ctypes.c_void_p; J[n] = ctypes.c_void_p(sdl.SDL_JoystickFromInstanceID(n))
btn = lambda n, b, v: sdl.SDL_JoystickSetVirtualButton(J[n], b, v)
def press(n, b): return [(lambda: btn(n, b, 1), .1), (lambda: btn(n, b, 0), .25)]
axis = lambda n, v, way=1: sdl.SDL_JoystickSetVirtualAxis(J[n], way, ctypes.c_int16(v))
hat = lambda n, v: sdl.SDL_JoystickSetVirtualHat(J[n], 0, v)
pygame.display.init(); pygame.joystick.init()
one = plug(1); two = plug(1); raw = plug(3)                 # two gamepads, and an arcade stick SDL has no list for
ids = [sdl.SDL_JoystickGetDeviceInstanceID(i) for i in (one, two, raw)]
def opened():
    for i in ids: grab(i); [btn(i, k, 0) for k in range(15)]         # the last press of the round before was never let go
p = pads.Pads(main.log); kinds = [p.open[i][0] for i in ids]; print('known to SDL:', kinds); del p
a, b, c = ids; close = lambda n, known: press(n, 1)
key = lambda k: pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k))
TAB = [(lambda: key(pygame.K_TAB), .3)] if window.PC else []            # Windows and Mac open with the launcher, one tab before Release
START = [(opened, .1)] + TAB; OPEN = START + [(lambda: key(pygame.K_y), .3)]      # it opens with Release, a to f; f is installed, and Y shows only that
ok(play(START + press(a, 0) + close(a, 1)) == [('pull', 'a')], 'player 1: A installs, B closes')
down = [(lambda: axis(a, 32000), .15), (lambda: axis(a, 0), .3)]
ok(play(START + down + down + press(b, 0) + close(b, 1)) == [('pull', 'c')], 'left stick twice down, player 2 installs')
ok(play(START + press(b, 12) + press(a, 12) + press(a, 11) + press(a, 0) + close(a, 1)) == [('pull', 'b')] if kinds[0] else True, 'd-pad')
ok(play(START + [(lambda: axis(a, 32000), .75), (lambda: axis(a, 0), .3)] + press(a, 0) + close(a, 1))[0][1] in 'cdef', 'a stick held down goes on')
h = [(lambda: hat(c, 4), .1), (lambda: hat(c, 0), .3)]
ok(play(START + h + press(c, 0) + close(c, 0)) == [('pull', 'b')], 'arcade stick: hat and buttons')
side = [(lambda: axis(a, 32000, 0), .8), (lambda: axis(a, 0, 0), .3)]
ok(play(START + side + press(a, 0) + close(a, 1)) == [('pull', 'g')], 'stick to the right: Dev, one step only')
ok(play(START + side + press(b, 10) + press(b, 10) + press(b, 12) + press(b, 1) + press(b, 12) + press(b, 10) + press(b, 0) + press(b, 1) + close(b, 1)) == [('pull', 'h')] if kinds[1] else True, 'right shoulder: the page of a game and its second tab, B goes back, A installs from there')
ok(play(START + press(b, 3) + press(b, 3) + press(b, 3) + press(b, 3) + press(b, 9) + press(b, 1) + press(b, 9) + press(b, 0) + close(b, 1)) == [('uninstall', 'f')] if kinds[1] else True, 'Y: all, installed, not installed, and round again; left shoulder: uninstall, after a question')
ok(play(OPEN + press(b, 6) + press(b, 11) + press(b, 0) + press(b, 0) + close(b, 1)) == [('uninstall', 'f')] if kinds[1] else True, 'Start: the menu, its last line is Uninstall, A says yes')
# the list sorts itself while a question is open: the answer is for the game it was asked about
def status(c, v): games['abcdefgh'.index(c)]['status'] = v
ok(play(OPEN + [(lambda: key(pygame.K_DELETE), .3), (lambda: status('a', 'update'), .3), (lambda: key(pygame.K_RETURN), .3), (lambda: key(pygame.K_ESCAPE), .3)]) == [('uninstall', 'f')], 'another game moves above it: still the same one'); status('a', 'new')
ok(play(OPEN + [(lambda: key(pygame.K_DELETE), .3), (lambda: (status('a', 'ok'), status('f', 'new')), .3), (lambda: key(pygame.K_RETURN), .3)] + [(lambda: key(pygame.K_ESCAPE), .3)] * 2) in ([], [('play', 'a')]), 'it leaves the list: the question closes'); status('a', 'new'); status('f', 'ok')
ok(play(OPEN + press(b, 6) + press(b, 12) + (press(b, 12) if window.PC else []) + press(b, 0) + close(b, 1)) == [('verify', 'f')] if kinds[1] else True, 'Check files from the menu')
ok(play(OPEN + press(b, 6) + press(b, 1) + press(b, 6) + press(b, 6) + close(b, 1)) == [] if kinds[1] else True, 'B or Start closes the menu')
ok(play(START + press(b, 6) + press(b, 12) + press(b, 12) + press(b, 0) + press(b, 0) + close(b, 1)) == [('move', 'adev')] if kinds[1] else True, 'a game that is not installed: menu, Move')
ok(play(START + press(b, 9) + press(b, 1)) == [] if kinds[1] else True, 'nothing to uninstall: B closes')
ok(play(START + press(b, 10) + press(b, 1) + press(b, 0) + close(b, 1)) == [('pull', 'a')] if kinds[1] else True, 'B: back to the list, and A still installs')
ok(play(START + press(c, 5) + press(c, 0) + press(c, 1) + close(c, 0)) == [('pull', 'a')], 'arcade stick: its right shoulder too')
ok(play(START + [(lambda: btn(a, 4, 1), .1)] + press(a, 6) + [(lambda: btn(a, 4, 0), .1)]) == [], 'Select + Start closes')
# the same press as key and as pad: once
ok(play(START + [(lambda: (btn(a, 0, 1), key(pygame.K_RETURN)), .1), (lambda: btn(a, 0, 0), .3)] + [(lambda: key(pygame.K_DOWN), .01), (lambda: key(pygame.K_DOWN), .3), (lambda: key(pygame.K_ESCAPE), 1)]) == [('pull', 'a')], 'a press that comes twice counts once')
# plugged in while the window is open
new = []
def late(): i = plug(1); new.append(sdl.SDL_JoystickGetDeviceInstanceID(i))
ok(play(TAB + [(late, 2.5), (lambda: grab(new[0]), .1), (lambda: btn(new[0], 0, 1), .1), (lambda: btn(new[0], 0, 0), .3), (lambda: btn(new[0], 1, 1), 1)]) == [('pull', 'a')], 'plugged in later')
if window.PC:
    LAUNCH = [(opened, .1)]; status('b', 'ok'); status('g', 'update')                # installed: f (played last), then b and g by name
    ok(play(LAUNCH + press(a, 0) + close(a, 1)) == [('play', 'f')], 'the launcher: A starts the game that was played last')
    ok(play(LAUNCH + side + press(c, 0) + close(a, 1)) == [('play', 'b')], 'the launcher: stick to the right, one step')
    ok(play(LAUNCH + side + side + press(a, 0) + close(a, 1)) == [('play', 'g')], 'a game with an update starts too')
    ok(play(LAUNCH + side + side + side + press(a, 0) + close(a, 1)) == [('pull', 'a')], 'right of the last picture: Release')
    W.running = {'f': {}}; ok(play(LAUNCH + [(lambda: key(pygame.K_DELETE), .3), (lambda: key(pygame.K_RETURN), .3)] + close(a, 1) + close(a, 1))[:1] != [('uninstall', 'f')], 'a running game is not uninstalled'); W.running = {}
    lost = lambda t: pygame.event.post(pygame.event.Event(t))
    W.running = {'x': {}}; ok(play(LAUNCH + [(lambda: lost(pygame.WINDOWFOCUSLOST), .3)] + press(a, 0) + [(lambda: lost(pygame.WINDOWFOCUSGAINED), .1)] + press(a, 0) + [(lambda: None, .8)] + press(a, 1)) == [], 'a pad pressed in a game does nothing here, nor right after it'); W.running = {}
    status('b', 'new'); status('g', 'new')
if sys.platform == 'linux':
    r, wr = os.pipe(); os.set_blocking(r, False); ev = lambda k, v: os.write(wr, pads.EV.pack(0, 0, 1, k, v)); more = pads.Pads.scan
    pads.Pads.scan = lambda s: (more(s), s.wii.setdefault('event9', r))
    w = lambda k: [(lambda: ev(k, 1), .1), (lambda: ev(k, 0), .25)]
    ok(play(TAB + w(108) + w(304) + w(305)) == [('pull', 'b')], 'Wii remote')
print('controllers: everything passed')
