# The window, for keyboard and every controller (pads.py); on Windows and Mac also for the mouse.  Clicks and pad buttons become the same keys.
import os, time, webbrowser
import pygame
import machine
import qrcodegen
from engine import NAMES, PC, PLATFORM, VERSION
from keypage import KeyPage
from main import log, mb, to_game
from pads import Pads

HERE = os.path.dirname(os.path.abspath(__file__))
AMBER = (246, 190, 90)
GOLD = (255, 214, 106)
BG, PANEL, LINE, TEXT, DIM, CYAN, GREEN, RED = (8, 9, 14), (21, 25, 36), (44, 52, 72), (236, 240, 248), (146, 156, 182), (104, 206, 222), (92, 214, 138), (255, 112, 96)
STATUS = {'ok': ('Up to date', DIM), 'update': ('Update', CYAN), 'new': ('Install', GREEN), 'box_newer': ('Box has a newer build', DIM),
          'held': ('Kept on the older build', DIM), 'needs_full': ('Needs a full copy first', DIM),
          'ask': (f'Not for {NAMES[PLATFORM]} yet', DIM), 'asked': ('Requested', CYAN)}


ICONS = ('pad', 'wiimote', 'lightgun', 'keyboard', 'mouse', 'phone', 'wiiupad', 'players', 'batocera', 'windows', 'mac', 'wiiu')      # icons.png, drawn by ../make_icons.py
CONTROLS = {'pad': 'gamepad', 'wiimote': 'Wii remote', 'lightgun': 'light gun', 'keyboard': 'keyboard', 'mouse': 'mouse', 'phone': 'phone', 'wiiupad': 'Wii U GamePad'}
RATING = {machine.GOOD: GREEN, machine.SLOW: TEXT, machine.BAD: AMBER, machine.UNKNOWN: DIM}
if PC: STATUS['ok'] = ('Play', TEXT)


class Win:
    def __init__(self):
        os.environ.setdefault('SDL_WINDOWS_DPI_AWARENESS', 'permonitorv2')
        pygame.display.init(); pygame.font.init(); self.hot = []; self.pics = {}
        shot = os.environ.get('UPDATER_SHOT')
        if PC:
            pygame.display.set_caption('Rosenau Games Installer and Updater'); pygame.display.set_icon(pygame.image.load(HERE + '/icon.png'))
            w, h = (1920, 1080) if shot else (int(v * .75) for v in pygame.display.get_desktop_sizes()[0])
            self.s = pygame.display.set_mode((min(w, h * 16 // 9), min(h, w * 9 // 16)), pygame.RESIZABLE)
        else:
            self.s = pygame.display.set_mode((1920, 1080) if shot else (0, 0), 0 if shot else pygame.FULLSCREEN)
            pygame.mouse.set_visible(False)
        self.away = self.game = False; self.quiet = 0              # away: another window is in front; game: a game that was started from here runs; quiet: until then a pad is not listened to
        self.desktop = (1920, 1080) if shot else pygame.display.get_desktop_sizes()[0]; self.pads = Pads(log); self.fit()
    def fit(self):
        self.s = pygame.display.get_surface(); self.w, self.h = self.s.get_size(); self.k = max(.2, min(self.w / 1920, self.h / 1080)); self.fonts = {}; self.signs = {}; self.pics = {}
        self.ox = (self.w - 1920 * self.k) / 2; self.oy = (self.h - 1080 * self.k) / 2      # everything is laid out on 1920 x 1080
        i = pygame.image.load(HERE + '/logo.png').convert_alpha(); h = 122 * self.k
        self.logo = pygame.transform.smoothscale(i, (round(i.get_width() * h / i.get_height()), round(h)))
    def zone(self, x, y, w, h, key): self.hot.append((x, y, w, h, key))
    def key(self, e):
        # what an event means as a key; a row of the list comes back as ('row', number)
        if e.type == pygame.KEYDOWN: return None if self.pads.twice(e.key, 'keys') else e.key
        k = self.pads.key(e)
        if PC and e.type in (pygame.WINDOWFOCUSLOST, pygame.WINDOWFOCUSGAINED): 
            self.away = e.type == pygame.WINDOWFOCUSLOST
            if self.game: self.quiet = time.time() + .7; self.pads.down.clear()
        if k is not None: return None if self.deaf() else None if self.pads.twice(k, 'pad') else k
        if not PC: return None
        if e.type == pygame.VIDEORESIZE: self.fit()
        elif e.type == pygame.MOUSEWHEEL and e.y: return pygame.K_UP if e.y > 0 else pygame.K_DOWN
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            x, y = (e.pos[0] - self.ox) / self.k, (e.pos[1] - self.oy) / self.k
            for a, b, w, h, key in reversed(self.hot):
                if a <= x < a + w and b <= y < b + h: return key
        return None
    def deaf(self): return self.game and self.away or time.time() < self.quiet      # a pad reaches every window at once: what is pressed in a game is not for this one
    def front(self):
        # a game has ended: this window comes forward again
        self.quiet = time.time() + .7; self.pads.down.clear()
        try: from pygame._sdl2.video import Window; Window.from_display_module().focus()
        except Exception as e: log('to the front:', e)
    def font(self, size, bold):
        k = (size, bold)
        if k not in self.fonts: self.fonts[k] = pygame.font.Font(f"{HERE}/LiberationSans-{'Bold' if bold else 'Regular'}.ttf", max(8, round(size * self.k)))
        return self.fonts[k]
    def rect(self, x, y, w, h, c, r=0):
        pygame.draw.rect(self.s, c, (round(self.ox + x * self.k), round(self.oy + y * self.k), round(w * self.k), round(h * self.k)), border_radius=round(r * self.k))
    def text(self, t, x, y, size=34, c=TEXT, bold=False, right=False, width=0):
        f = self.font(size, bold)
        if width and f.size(t)[0] > width * self.k:
            while t and f.size(t + '...')[0] > width * self.k: t = t[:-1]
            t = t.rstrip() + '...'
        i = f.render(t, True, c); self.s.blit(i, (round(self.ox + x * self.k) - (i.get_width() if right else 0), round(self.oy + y * self.k)))
        return i.get_width() / self.k
    def lines(self, t, width, size):
        f = self.font(size, False); cur = ''; out = []
        for w in t.split():
            if cur and f.size(cur + ' ' + w)[0] > width * self.k: out.append(cur); cur = w
            else: cur = (cur + ' ' + w).strip()
        return out + [cur]
    def wrap(self, t, x, y, width, size=30, c=DIM, lines=9):
        l = self.lines(t, width, size); out = l[:lines]
        if len(l) > lines: out[-1] += '...'
        for i, t in enumerate(out): self.text(t, x, y + i * size * 1.35, size, c, width=width)
        return y + len(out) * size * 1.35
    def warn(self, x, y, h):
        # the sign for a game that is not recommended here: a triangle with a !, drawn large and made small, so its edges are smooth
        n = round(h * self.k)
        if n not in self.signs:
            s = pygame.Surface((440, 400), pygame.SRCALPHA); p = [(220, 30), (410, 370), (30, 370)]; pygame.draw.polygon(s, AMBER, p)
            for a, b in zip(p, p[1:] + p[:1]): pygame.draw.line(s, AMBER, a, b, 40)
            for a in p: pygame.draw.circle(s, AMBER, a, 24)
            pygame.draw.polygon(s, BG, [(196, 130), (244, 130), (236, 268), (204, 268)]); pygame.draw.circle(s, BG, (220, 316), 25)
            self.signs[n] = pygame.transform.smoothscale(s, (max(1, round(n * 1.1)), max(1, n)))
        self.s.blit(self.signs[n], (round(self.ox + x * self.k), round(self.oy + y * self.k))); return h * 1.1
    def picture(self, w, g, x, y, wide):
        # the screenshot of a game, 16 : 9; until it is here (or when there is none) an empty frame
        tall = wide * 9 // 16; path = w.sync.picture(g['man']['id']); size = (round(wide * self.k), round(tall * self.k)); k = (path, size); w.want = g['man']['id']
        if path and k not in self.pics:
            try: self.pics[k] = pygame.transform.smoothscale(pygame.image.load(path).convert(), size)
            except (pygame.error, OSError, ValueError) as e: self.pics[k] = None; log('picture', path, e)
            while len(self.pics) > 24: del self.pics[next(iter(self.pics))]
        if path and self.pics[k]: self.s.blit(self.pics[k], (round(self.ox + x * self.k), round(self.oy + y * self.k)))
        else:
            self.rect(x, y, wide, tall, LINE); t = 'Fetching the picture...' if w.sync.page(g['man']['id']).get('shot') and not path else 'No picture yet'; f = self.font(28, False)
            self.text(t, x + wide / 2 - f.size(t)[0] / self.k / 2, y + tall / 2 - 18, 28, DIM)
        self.badges(w, g, x, y, wide)
        if approved(w, g): h = round(wide * .19); self.seal(x + wide - h - wide * .018, y + tall - h - round(18 + wide * .031) * 1.55, h)
        return tall
    def seal(self, x, y, h, plain=False):
        # the seal of approval, h high: the whole one for a picture, the plain one for a row of the list
        n = max(1, round(h * self.k)); k = ('seal', n, plain)
        if k not in self.signs:
            try: i = pygame.image.load(HERE + '/seal.png').convert_alpha(); e = i.get_height(); self.signs[k] = pygame.transform.smoothscale(i.subsurface((e * plain, 0, e, e)), (n, n))
            except (pygame.error, OSError, ValueError) as err: self.signs[k] = pygame.Surface((n, n), pygame.SRCALPHA); log('seal', err)
        self.s.blit(self.signs[k], (round(self.ox + x * self.k), round(self.oy + y * self.k))); return h
    def icon(self, name, x, y, h, c=TEXT):
        # one of the small signs, h high; gives how wide it is
        n = max(1, round(h * self.k)); k = (name, n, c)
        if k not in self.signs:
            if 'icons' not in self.signs:
                try: self.signs['icons'] = pygame.image.load(HERE + '/icons.png').convert_alpha()
                except (pygame.error, OSError) as e: self.signs['icons'] = pygame.Surface((96 * len(ICONS), 96), pygame.SRCALPHA); log('signs', e)      # no reason not to start
            i = self.signs['icons']; e = i.get_height(); i = i.subsurface((ICONS.index(name) * e, 0, e, e)); b = i.get_bounding_rect(); b = pygame.Rect(b.x, 0, max(1, b.w), e)
            i = pygame.transform.smoothscale(i.subsurface(b), (max(1, round(b.w * n / e)), n)); i.fill((*c, 255), special_flags=pygame.BLEND_RGBA_MULT); self.signs[k] = i
        i = self.signs[k]; self.s.blit(i, (round(self.ox + x * self.k), round(self.oy + y * self.k))); return i.get_width() / self.k
    def badges(self, w, g, x, y, wide):
        # over the foot of the picture: what it is played with and how many can play on the left, the systems it is out for on the right
        gid = g['man']['id']; plays = [(n, CYAN if best else TEXT) for n, best in w.sync.controls(gid) if n in ICONS]; on = w.sync.systems(gid); n = str(w.sync.page(gid).get('players', ''))
        if not (plays or on or n): return
        h = round(18 + wide * .031); foot = y + wide * 9 // 16; deep = round(h * 2.3); k = ('shade', round(wide * self.k), round(deep * self.k))
        if k not in self.signs:
            s = pygame.Surface(k[1:], pygame.SRCALPHA)
            for j in range(k[2]): s.fill((*BG, round(235 * min(1, 1.5 * j / k[2]))), (0, j, k[1], 1))
            self.signs[k] = s
        self.s.blit(self.signs[k], (round(self.ox + x * self.k), round(self.oy + foot * self.k) - k[2])); y = foot - h * 1.3; a = x + h * .45; b = x + wide - h * .45
        for name, c in plays: a += self.icon(name, a, y, h, c) + h * .34
        if n: a += h * .3 * bool(plays); a += self.icon('players', a, y, h) + h * .22; self.text(n, a, y + h * .5 - round(h * .78) * .575, round(h * .78), TEXT, True)
        for name in reversed(on): b -= self.icon(name, -9999, y, h); self.icon(name, b, y, h); b -= h * .34
    def button(self, name, label, x, y):
        key = {'A': pygame.K_RETURN, 'B': pygame.K_ESCAPE, 'X': pygame.K_x, 'Y': pygame.K_y, 'START': pygame.K_p, 'RB': pygame.K_i}[name]
        if PC and not self.pads.any():                               # mouse and keyboard: a plain button
            w = self.font(30, True).size(label)[0] / self.k + 56; main = name == 'A'
            self.rect(x, y - 8, w, 62, CYAN if main else LINE, 12); self.text(label, x + 28, y + 5, 30, BG if main else TEXT, True); self.zone(x, y - 8, w, 62, key)
            return x + w + 24
        if name == 'START': name = '\u2261'
        self.rect(x, y, 46, 46, LINE, 23); f = self.font(22 if len(name) > 1 else 26, True); i = f.render(name, True, TEXT)
        self.s.blit(i, (round(self.ox + (x + 23) * self.k - i.get_width() / 2), round(self.oy + (y + 23) * self.k - i.get_height() / 2)))
        return x + 58 + self.text(label, x + 58, y + 6, 30, DIM) + 44


def draw_key(win, page, error):
    if PC:
        win.text('This computer needs a key', 120, 260, 60, bold=True)
        y = win.wrap('The games are private, so each computer gets its own key. You do this once. A page has opened in your browser: it makes a key on GitHub that can only download games. Paste the key into that page and send it, and this window goes on by itself.', 120, 360, 1300, 36, TEXT)
        if error: win.text(error, 120, y + 30, 32, RED)
        return
    win.text('This box needs a key', 120, 210, 60, bold=True)
    y = win.wrap('The game builds are private, so each box gets its own key. You do this once.', 120, 300, 900, 34)
    for i, t in enumerate(('Point your phone camera at the square. Phone and box must be on the same network.',
                           'Follow the page: it makes a key on GitHub that can only download builds.', 'Paste the key into the page and send it. The box goes on by itself.')):
        win.rect(120, y + 34, 56, 56, CYAN, 28); win.text(str(i + 1), 139, y + 42, 34, BG, True); y = win.wrap(t, 206, y + 38, 800, 34, TEXT) + 6
    win.text(page.url, 120, y + 50, 36, CYAN, True)
    if error: win.text(error, 120, y + 110, 32, RED)
    q = qrcodegen.QrCode.encode_text(page.url, qrcodegen.QrCode.Ecc.MEDIUM); n = q.get_size(); c = 600 // (n + 8)
    x0, y0 = 1140, 240; win.rect(x0, y0, c * (n + 8), c * (n + 8), (255, 255, 255), 12)
    for j in range(n):
        for i in range(n):
            if q.get_module(i, j): win.rect(x0 + (i + 4) * c, y0 + (j + 4) * c, c + .6, c + .6, (0, 0, 0))


def draw_tabs(win, w, tab, ask):
    x = 80
    for key, name in VIEWS.items():
        l = listed(w, key, win.show) if key != ME else []; up = key != PLAY and sum(g['status'] == 'update' for g in l); on = key == tab
        t = f"{name}  {len(l)}" if key != ME else name; more = f"{up} update{'s' if up > 1 else ''}" if up else ''; f = win.font(32, True)
        wide = f.size(t)[0] / win.k + (win.font(24, False).size(more)[0] / win.k + 20 if more else 0) + 64
        win.rect(x, 180, wide, 58, PANEL, 14); x0 = x + 32 + win.text(t, x + 32, 191, 32, TEXT if on else DIM, True)
        if more: win.text(more, x0 + 20, 197, 24, CYAN)
        if on: win.rect(x + 14, 232, wide - 28, 6, CYAN, 3)
        if not ask: win.zone(x, 180, wide, 58, ('tab', key))
        x += wide + 16


COLS = 4
def ago(t):
    d = (time.mktime(time.localtime()[:3] + (12, 0, 0, 0, 0, -1)) - time.mktime(time.localtime(t)[:3] + (12, 0, 0, 0, 0, -1))) / 86400
    return 'today' if d < .5 else 'yesterday' if d < 1.5 else f'on {day(t)}'
def played(w, g):
    r = w.sync.played(g['man']['id']); n = r.get('secs', 0) // 60
    if not r: return 'Not played from here yet'
    return f"Last played {ago(r['last'])}" + (f", {n // 60} h {n % 60} min in all" if n >= 60 else f", {n} minute{'s' if n > 1 else ''} in all" if n else '')
def draw_play(win, w, games, sel, ask):
    # the launcher: the installed games as big pictures, last played first
    draw_tabs(win, w, PLAY, ask); wide, tall, step = 422, 237, 312; row = sel // COLS; rows = (len(games) + COLS - 1) // COLS; top = max(0, min(row, rows - 2))
    if not games:
        if not w.busy and w.games: win.text('Nothing is installed on this computer yet.', 116, 280, 36, TEXT); win.text('Install a game under Release, and it waits here to be played.', 116, 334, 30, DIM)
        return
    for i, g in list(enumerate(games))[top * COLS:(top + 2) * COLS]:
        x = 80 + i % COLS * (wide + 24); y = 262 + (i // COLS - top) * step; m = g['man']; on = i == sel
        if on: win.rect(x - 8, y - 8, wide + 16, tall + 62, CYAN, 12); win.rect(x - 2, y - 2, wide + 4, tall + 50, BG, 8)
        win.picture(w, g, x, y, wide)
        if not ask: win.zone(x, y, wide, tall + 48, ('row', i))
        t, c = ('Running', GREEN) if m['id'] in w.running else (w.what.capitalize(), CYAN) if g is w.now else ('Next in line', CYAN) if g in w.queue else ('!', RED) if m['id'] in w.failed else ('Repair', AMBER) if g.get('repair') else ('Update', CYAN) if g['status'] == 'update' else ('', DIM)
        room = win.font(24, True).size(t)[0] / win.k + 24 if t else 0
        win.text(m['title'], x + 8, y + tall + 8, 28, TEXT if on else DIM, True, width=wide - 16 - room)
        if t: win.text(t, x + wide - 8, y + tall + 11, 24, c, True, right=True)
        if g is w.now: win.rect(x, y + tall - 10, wide, 10, LINE); win.rect(x, y + tall - 10, wide * (min(1, w.done / w.total) if w.total else 1), 10, CYAN)
    if rows > 2: win.rect(1868, 262, 8, 610, LINE, 4); win.rect(1868, 262 + 610 * top / rows, 8, 1220 / rows, CYAN, 4)
    g = games[sel]; m = g['man']; gid = m['id']; x = 80 + win.text(played(w, g), 80, 938, 26, DIM) + 28
    if gid in w.failed: win.text(w.failed[gid], 80, 896, 30, RED, width=1760)
    else: win.text(w.sync.page(gid).get('line') or m['version'], 80, 896, 30, TEXT, width=1760)
    if g['status'] == 'update' and g['need'] and g is not w.now: win.text(f"{m['version']} is ready to download, {mb(g['bytes'])}", x, 938, 26, CYAN, width=1840 - x)

def draw_running(win, w, g):
    wide = 960; win.picture(w, g, 480, 200, wide); t = f"{g['man']['title']} is running"; f = win.font(48, True); win.text(t, 960 - f.size(t)[0] / win.k / 2, 768, 48, TEXT, True)
    t = 'This window waits here until you close the game.'; win.text(t, 960 - win.font(30, False).size(t)[0] / win.k / 2, 838, 30, DIM); win.button('B', 'Back to the list', 80, 990)


def approved(w, g): return w.sync.page(g['man']['id']).get('seal') is True
def bad(g): return 'rating' in g and g['rating'][0] == machine.BAD
def legend(win, games):
    if any(map(bad, games)): win.text('Not recommended for this computer', 90 + win.warn(80, 908, 28), 908, 26, AMBER)
def verdict(win, v, x, y, size):
    if v == machine.BAD: x += win.warn(x, y, size) + 12
    win.text(machine.NAMES[v] + {machine.BAD: ' for this computer', machine.UNKNOWN: ''}.get(v, ' on this computer'), x, y, size, RATING[v], True)


def draw_list(win, w, games, sel, tab, ask):
    top = max(0, min(sel - 3, len(games) - 6)); draw_tabs(win, w, tab, ask)
    for r, g in enumerate(games[top:top + 6]):
        i = top + r; y = 256 + r * 108; m = g['man']; on = i == sel
        win.rect(80, y, 1080, 96, PANEL, 14)
        if on: win.rect(80, y, 10, 96, CYAN, 5)
        if not ask: win.zone(80, y, 1080, 96, ('row', i))
        x = 116 + win.text(m['title'], 116, y + 12, 36, bold=True, width=640)
        if approved(w, g): x += 14 + win.seal(x + 14, y + 9, 46, True)
        if bad(g): win.warn(x + 18, y + 13, 36)
        if g is w.now:
            p = min(1, w.done / w.total) if w.total else 1
            win.text(f'{w.what.capitalize()}  {mb(w.done)} of {mb(w.total)}' + (f'   {mb(w.rate)} a second' if w.what == 'DOWNLOADING' and w.rate else ''), 116, y + 56, 24, CYAN)
            win.rect(700, y + 64, 430, 12, LINE, 6); win.rect(700, y + 64, max(12, 430 * p), 12, CYAN, 6); win.text(f'{p * 100:.0f}%', 1130, y + 14, 32, CYAN, True, right=True)
            continue
        t, c = STATUS[g['status']]
        if g.get('repair'): t, c = 'Repair', AMBER
        if g.get('fresh'): t, c = 'Ready to play', GREEN
        if g in w.queue: t, c = 'Next in line', CYAN
        if m['id'] in w.failed: t, c = 'Not updated', RED
        if g['status'] in ('ask', 'asked'):
            if own(g) and g['status'] == 'ask': t = 'Not in the Installer yet'
            win.text(where(g), 116, y + 56, 24, DIM); win.text(t, 1130, y + 30, 30, c, right=True); continue
        win.text(m['version'], 116, y + 56, 24, DIM); win.text(t, 1130, y + 30, 30, c, right=True)
    if len(games) > 6: win.text(f'{sel + 1} of {len(games)}', 1160, 910, 24, DIM, right=True)
    legend(win, games)
    if not games:
        win.text('' if w.busy or w.error else {HAVE: f'No {VIEWS[tab]} games are installed here.', NOT: f'Every {VIEWS[tab]} game is installed.'}.get(win.show, f'There are no {VIEWS[tab]} games yet.'), 116, 280, 36, DIM); return
    g = games[sel]; m = g['man']; win.rect(1200, 180, 640, 754, PANEL, 14); y = 180 + win.picture(w, g, 1200, 180, 640) + 18
    if not ask: win.zone(1200, 180, 640, 754, pygame.K_i)
    line = w.sync.page(m['id']).get('line', ''); y = win.wrap(m['title'], 1236, y, 570, 38, TEXT, 2) + 2
    if line: y = win.wrap(line, 1236, y, 570, 26, TEXT, 2) + 8
    for t, c in news(w, g): y = win.wrap(t, 1236, y, 570, 26, c, max(1, int((924 - y) / 35))) + 8
    if g['status'] in ('ask', 'asked'): return
    if 'rating' in g and y < 890: verdict(win, g['rating'][0], 1236, y, 28)


def news(w, g):
    # what there is to say about a game on this machine: (text, colour)
    m = g['man']
    if g is w.now: return [(f"{w.what.capitalize()} {m['version']}: {mb(w.done)} of {mb(w.total)}" + (f', {mb(w.rate)} a second' if w.what == 'DOWNLOADING' and w.rate else ''), CYAN)]
    if g['status'] in ('ask', 'asked'):
        return [(where(g) or 'Not in the Installer on any system yet', CYAN),
                ((f'This game runs on {NAMES[PLATFORM]}, but it is not in the Installer yet. Ask for it with one press.' if own(g) else f'There is no version for {NAMES[PLATFORM]} yet. Ask for one with one press.') if g['status'] == 'ask' else
                 'You asked for this game. It shows up here as soon as it is ready.' + (' The request is sent as soon as the internet answers.' if g.get('waits') else ''), DIM)]
    out = [(f"{m['version']}, {day(m['published'])}" + (f". Download: {mb(g['bytes'])}" if g['need'] and g['status'] != 'needs_full' else ''), CYAN)]
    if m['id'] in w.failed: out.append((w.failed[m['id']], RED))
    if g.get('late'): out.append((f"It is in {TABS[g['class']]} here. Your other machines follow as soon as this one can tell them.", TEXT))
    if g.get('repair'): out.append((f"{len(g['need'])} of its files {'are' if len(g['need']) > 1 else 'is'} damaged or missing. Repair downloads only those.", TEXT))
    if g.get('gone'): out.append(('Uninstalled. Saves and settings are kept, in case you install it again.', TEXT))
    if g['status'] == 'needs_full': out.append(('Some of its big files are not on this box, and not on the shelf yet.', TEXT))
    if g['status'] == 'box_newer': out.append(('Somebody copied a build here after this one was made. Update only if you want the build from the Installer instead.', TEXT))
    return out
def day(t): return time.strftime('%d %b %Y', time.localtime(t)).lstrip('0')


PAGE = {'about': 'About', 'log': 'Details'}                    # the two tabs on the page of a game
def played_with(l):
    # the signs on the picture in words
    l = [CONTROLS[n] + (' (best)' if best and not all(v for _, v in l) else '') for n, best in l if n in CONTROLS]
    return 'Play with ' + ', '.join(l[:-1]) + (' or ' if l[1:] else '') + l[-1] if l else ''
def draw_page(win, w, g, tab, down, ask):
    # one game on the whole screen.  About: picture, description, players.  Details: what every build brought, newest first; down = lines scrolled.  Gives how far down it can go
    m = g['man']; e = w.sync.page(m['id']); x = 80
    for key, name in PAGE.items():
        wide = win.font(32, True).size(name)[0] / win.k + 64; win.rect(x, 180, wide, 58, PANEL, 14); win.text(name, x + 32, 191, 32, TEXT if key == tab else DIM, True)
        if key == tab: win.rect(x + 14, 232, wide - 28, 6, CYAN, 3)
        if not ask: win.zone(x, 180, wide, 58, ('page', key))
        x += wide + 16
    if tab == 'about':
        win.picture(w, g, 80, 256, 1120); win.rect(1200, 256, 640, 630, PANEL)
        y = win.wrap(m['title'], 1236, 276, 570, 44, TEXT, 2) + 4; n = str(e.get('players', '')); t = ' to '.join(n.split('-')) + (' player' if n == '1' else ' players') if n else ''
        if approved(w, g): win.text('Rosenau seal of approval', 1236 + win.seal(1236, y - 3, 40, True) + 10, y, 28, GOLD, True); y += 44
        if t: win.text(t, 1236, y, 28, TEXT, True); y += 44
        t = played_with(w.sync.controls(m['id']))
        if t: y = win.wrap(t, 1236, y, 570, 26, TEXT, 2) + 8
        if g['status'] not in ('ask', 'asked'): win.text(KIND[g['class']], 1236, y, 26, DIM); y += 42
        for t, c in news(w, g): y = win.wrap(t, 1236, y, 570, 26, c, 4) + 8
        y = win.wrap(e.get('about') or 'Nobody has written about this game yet.', 1236, y + 8, 570, 27, TEXT if e.get('about') else DIM, max(1, int((806 - y) / 36.5))) + 14
        if 'rating' in g and g['status'] not in ('ask', 'asked') and y < 845: verdict(win, g['rating'][0], 1236, y, 27); room = int((880 - y - 38) / 32); why = g['rating'][1][0]; len(win.lines(why, 570, 24)) <= room and win.wrap(why, 1236, y + 38, 570, 24, DIM, room)
        return 0
    win.rect(80, 256, 1100, 630, PANEL, 14); size = 29; high = 39; rows = []
    builds = w.sync.history(m); here = g['old'] if installed(g) and g['status'] != 'box_newer' else ''
    for i, b in enumerate(builds):
        if i: rows.append(('', None, 0))
        rows.append((b['version'], b, 1)); rows += [(l, None, 2) for l in win.lines(b.get('notes') or 'Nobody wrote down what changed.', 1000, size)]
    fits = 15; last = max(0, len(rows) - fits); down = min(down, last)
    for r, (t, b, kind) in enumerate(rows[down:down + fits]):
        y = 274 + r * high
        if kind == 1:
            x = 116 + win.text(t, 116, y, 32, CYAN, True) + 20; x += win.text(day(b['published']), x, y + 5, 25, DIM) + 20
            if b['version'] == here: win.text('on this ' + ('computer' if PC else 'box'), x, y + 5, 25, GREEN)
            elif b['version'] == m['version'] and here: win.text('new', x, y + 5, 25, AMBER)
        elif kind: win.text(t, 116, y, size, TEXT)
    if last: win.rect(1160, 270, 8, 602, LINE, 4); win.rect(1160, 270 + 602 * down / len(rows), 8, 602 * fits / len(rows), CYAN, 4)
    if not builds: win.text('There is no build of this game in the Installer yet.', 116, 274, size, DIM)
    win.rect(1200, 256, 640, 630, PANEL, 14); y = 256 + win.picture(w, g, 1200, 256, 640) + 18; y = win.wrap(m['title'], 1236, y, 570, 38, TEXT, 2) + 6
    for t, c in news(w, g): y = win.wrap(t, 1236, y, 570, 26, c, max(1, int((880 - y) / 35))) + 8
    if g['status'] in ('ask', 'asked') and builds: win.text('These are its builds for another system.', 80, 900, 26, DIM)
    return last


def how(why): return '' if why[0].startswith('Nobody') else 'measured' if any(t.startswith('Measured') for t in why) else 'estimate'
def suited(w, show=''): return sorted((g for g in w.games if 'rating' in g and shown(g, show)), key=lambda g: (machine.ORDER.index(g['rating'][0]), g['man']['title'].lower()))

def draw_machine(win, w, games, sel, ask):
    # left: every game for this system, the ones that suit this machine first; right: what it is made of, and why the chosen game is where it is
    draw_tabs(win, w, ME, ask); top = max(0, min(sel - 3, len(games) - 6)); p = w.machine
    if not p: win.text('Looking at this computer' + '.' * (1 + int(time.time() * 2) % 3), 116, 280, 36, DIM); return
    for r, g in enumerate(games[top:top + 6]):
        i = top + r; y = 256 + r * 108; v = g['rating'][0]; win.rect(80, y, 1080, 96, PANEL, 14)
        if i == sel: win.rect(80, y, 10, 96, CYAN, 5)
        if not ask: win.zone(80, y, 1080, 96, ('row', i))
        x = 116 + win.text(g['man']['title'], 116, y + 12, 36, bold=True, width=640); win.text(machine.NAMES[v], 1130, y + 30, 30, RATING[v], right=True)
        if approved(w, g): x += 14 + win.seal(x + 14, y + 9, 46, True)
        if bad(g): win.warn(x + 18, y + 13, 36)
        win.text(TABS[g['class']] + ('' if g['status'] == 'new' else ', installed'), 116, y + 56, 24, DIM)
    if len(games) > 6: win.text(f'{sel + 1} of {len(games)}', 1160, 910, 24, DIM, right=True)
    legend(win, games)
    win.rect(1200, 180, 640, 754, PANEL, 14); y = 204
    for name, value, more in machine.specs(p):
        win.text(name, 1236, y + 2, 24, DIM); win.text(value, 1390, y, 26, TEXT, True, width=420); y += 34
        if more: y = win.wrap(more[0].upper() + more[1:], 1390, y, 420, 22, DIM, 2) + 2
        y += 6
    if not games: return
    g = games[sel]; v, why = g['rating']; win.rect(1236, y + 6, 568, 2, LINE); y += 22
    y = win.wrap(g['man']['title'], 1236, y, 570, 30, TEXT, 1); x = win.text(machine.NAMES[v], 1236, y, 28, RATING[v], True); win.text(how(why), 1254 + x, y + 4, 23, DIM); y += 42
    for t in why:
        if y > 890: break
        y = win.wrap(t, 1236, y, 570, 23, TEXT, max(1, int((926 - y) / 31))) + 6


def draw_ask(win, w, g, ask):
    # a question over the list; A = yes, B = no
    to = other(g); stay = stays(w, g); text = ''; yes = 'Yes, go back'
    if ask == 'undo': title = 'Go back to the build before?'
    elif ask == 'uninstall':
        title = f"Uninstall {g['man']['title']}?"; yes = 'Yes, uninstall'
        text = f"This frees {mb(sum(f['size'] for f in g['man']['files']))}. Saves and settings are kept, and you can install it again at any time."
        if g['status'] == 'box_newer': text = 'The build here is newer than the one in the Installer. It would be gone for good. Saves and settings are kept.'
        if g['man'].get('partial'): title = 'It cannot be uninstalled here'; yes = ''; text = 'Only its newest files are in the Installer, so it could not be installed again.'
    elif stay: title = f"It stays in {TABS[g['class']]}"; text = stay; yes = ''
    else:
        title = f'Move to {TABS[to]}?'; yes = 'Yes, move it'
        text = f"{g['man']['title']} goes to {TABS[to]} on all your machines, and new builds follow it there." + ('' if PC else ' Saves and settings stay with it.')
    win.rect(460, 370, 1000, 330, LINE, 18); win.rect(464, 374, 992, 322, BG, 16); win.text(title, 510, 410, 44, bold=True, width=900)
    if text: win.wrap(text, 510, 480, 900, 30, TEXT, 3)
    x = win.button('A', yes, 510, 620) if yes else 510
    win.button('B', 'No' if yes else 'Close', x, 620)


def actions(w, g):
    a = offers(w, g); return [x for x in a if x[0] in ('about', 'move')] if g and g['man']['id'] in w.running else a      # nothing changes the files of a game that runs
def offers(w, g):
    # what the menu of a game offers: (name, label, a line about it).  While something runs, a game can still be played
    if not g: return []
    m = g['man']; out = [('about', 'About this game', 'Picture, description and what every build brought')]; p = primary(g)
    if PC and installed(g) and g is not w.now: out.append(('play', 'Play', ''))
    if w.busy: return out
    if p and p != 'Play': out.append(('main', p, f"Downloads {mb(g['bytes'])}" if g['need'] else ''))
    if installed(g): out.append(('verify', 'Check files', 'Reads every file again and finds damaged or missing ones'))
    if w.sync.can_undo(m['id']): out.append(('undo', 'Go back a build', 'The build that was here before this one'))
    if movable(g): out.append(('move', f'Move to {TABS[other(g)]}', 'On all your machines' if PC else f"To the system {'Ports' if other(g) == 'ports' else 'Dev'} in Batocera, with its saves" if installed(g) else f"It installs to the system {'Ports' if other(g) == 'ports' else 'Dev'} then"))
    if installed(g): out.append(('uninstall', 'Uninstall', 'Saves and settings are kept'))
    return out

def draw_menu(win, w, g, acts, at):
    h = 130 + 88 * len(acts) + 84; y = 540 - h / 2; win.zone(0, 0, 1920, 1080, pygame.K_ESCAPE); win.zone(560, y, 800, h, None)
    win.rect(560, y, 800, h, LINE, 18); win.rect(564, y + 4, 792, h - 8, BG, 16); win.text(g['man']['title'], 604, y + 34, 40, bold=True, width=712); y += 108
    for i, (_, label, more) in enumerate(acts):
        win.rect(592, y, 736, 78, LINE if i == at else PANEL, 12); win.zone(592, y, 736, 78, ('menu', i))
        if i == at: win.rect(592, y, 10, 78, CYAN, 5)
        win.text(label, 624, y + (8 if more else 20), 32, TEXT, True)
        if more: win.text(more, 624, y + 47, 22, DIM, width=690)
        y += 88
    win.button('B', 'Close', win.button('A', 'Choose', 604, y + 18), y + 18)


ME = 'me'                                                      # the last tab: this machine, and the games that suit it
HAVE, NOT = 'have', 'not'                                      # what Y shows: everything, what is installed here, what is not
SHOW = {'': 'All', HAVE: 'Installed', NOT: 'Not installed'}
TABS = {'ports': 'Release', 'dev': 'Dev'}                      # the names of the two systems on Batocera are the keys everywhere
PLAY = 'play'                                                  # Windows and Mac: the first tab, the launcher
VIEWS = {**({PLAY: 'Play'} if PC else {}), **TABS, ME: 'This computer'}
KIND = {'ports': 'Release: good to play', 'dev': 'Dev: still in the works'}
def shown(g, show): return not show or bool(installed(g)) == (show == HAVE)
def listed(w, tab, show=''):
    if tab == PLAY: return sorted((g for g in w.games if installed(g)), key=lambda g: (-w.sync.played(g['man']['id']).get('last', 0), g['man']['title'].lower()))
    # updates first, then what can be installed, then what is up to date; games without a version for this system last
    return sorted((g for g in w.games if g['class'] == tab and shown(g, show)), key=lambda g: (g['status'] != 'update', not movable(g), bool(installed(g)), g['man']['title'].lower()))
def other(g): return 'dev' if g['class'] == 'ports' else 'ports'
def stays(w, g): return w.sync.info('games').get(g['man']['id'], {}).get('stays', '')
def installed(g): return g and g['status'] in ('ok', 'update', 'held', 'box_newer')
def movable(g): return g and g['status'] not in ('ask', 'asked')
def own(g): return NAMES[PLATFORM] in g['made']
def where(g): return 'Made for ' + ', '.join(g['made']) if g['made'] else ''


def headline(w):
    if w.now: return 'Installing' if w.now['status'] == 'new' else 'Updating'
    if w.busy: return w.note + '.' * (1 + int(time.time() * 2) % 3) if w.note else ''
    if w.error: return 'No internet. Your games still start.' if PC and w.error.startswith('No internet') and any(map(installed, w.games)) else w.error
    if w.failed: return 'Some games could not be downloaded.'
    if w.said: return w.said
    up, new = (sum(g['status'] == s for g in w.games) for s in ('update', 'new')); t = []
    if up: t.append(f"{up} update{'s' if up > 1 else ''}")
    if new: t.append(f'{new} to install')
    return ', '.join(t) if t else 'Every game is up to date.' if w.games else ''


def primary(g, tab=''):
    if tab == PLAY and installed(g): return 'Play'                                      # the launcher starts it, an update can wait
    if g and g['status'] in ('new', 'update', 'box_newer', 'held'): return 'Install' if g['status'] == 'new' else 'Repair' if g.get('repair') else 'Update'
    if g and g['status'] in ('ask', 'asked'): return 'Request for this platform' if g['status'] == 'ask' else 'Take back the request'
    return 'Play' if PC and g and g['status'] == 'ok' else ''


def ready(w): return [g for g in w.games if g['status'] == 'update' and g['man']['id'] not in w.running]
def run(w, again, only=None, renewed=False):
    # only: the game that closed itself to be updated; it is started again at the end
    last = 0; win = Win(); clock = pygame.time.Clock(); tab = 'ports'; front = ''; came = 0; at = dict.fromkeys(VIEWS, 0); win.show = os.environ.get('UPDATER_SHOW', ''); first = True; menu = None; held = ''; view = ''; down = 0; w.examine(win.desktop if PC else None); page = None; ask = ''; w.run(w.only, only) if only else w.run(w.look); ended = 0; shot = os.environ.get('UPDATER_SHOT'); t0 = time.time()
    if shot and os.environ.get('UPDATER_TAB'): first = False; tab = os.environ['UPDATER_TAB']; at[tab] = int(os.environ.get('UPDATER_SEL', '0'))
    if shot and os.environ.get('UPDATER_MENU'): menu = int(os.environ['UPDATER_MENU'])
    if shot: view = os.environ.get('UPDATER_PAGE', ''); down = int(os.environ.get('UPDATER_DOWN', '0'))
    while True:
        if w.restart and not w.busy and not w.running: pygame.quit(); return again
        if w.need_key and not page and not w.busy: page = KeyPage(w.sync, lambda: setattr(w, 'need_key', False)); log('waiting for a key'); (PC and not shot and webbrowser.open(page.url))
        if page and not w.need_key: page.close(); page = None; w.error = ''; w.run(w.look)
        if only and not w.busy and not page and not shot:
            # without internet the shelf's last known entry still says how the game is started
            mine = next((m for m in [x['man'] for x in w.games] + list(w.sync.state['manifests'].values()) if m['id'] == only), None)
            ended = ended or time.time()
            if time.time() - ended > (6 if w.error or w.failed else 1):                # time to read what went wrong
                pygame.quit(); return to_game(w.sync, mine) if mine else 0
        def do(what):
            nonlocal ask, view, down, front
            if what == 'about': view, down = 'about', 0
            elif what == 'play':
                try: w.start(g); front = g['man']['id']; view = ''
                except OSError as err: w.failed[g['man']['id']] = f'It would not start: {err}'; log(err)
            elif what == 'main':
                if g['status'] in ('ask', 'asked'): w.note = 'Sending your request'; w.run(w.request, g)
                else: w.run(w.pull, [g])
            elif what == 'verify': w.note = 'Checking the files'; w.failed.pop(g['man']['id'], None); w.run(w.verify, g)
            else: ask = what
        def here():
            l = suited(w, win.show) if tab == ME else w.games if only else listed(w, tab, win.show)
            if view and held not in (x['man']['id'] for x in l): l = l + [x for x in w.games if x['man']['id'] == held]      # installed while its page is open: the list of what is not installed keeps it
            at[tab] = min(at[tab], len(l) - 1) if l else at[tab]; return l, l[at[tab]] if l else None
        if first and w.games: first = False; held = ''; tab = PLAY if PC and not only and listed(w, PLAY) else 'ports' if listed(w, 'ports') else 'dev'
        games, g = here()
        if held and tab == PLAY and (i := next((i for i, x in enumerate(games) if x['man']['id'] == held), None)) is not None: at[tab] = i; games, g = here()      # what was played moves to the front, and the choice with it
        if held and (ask or view or menu is not None):                              # the list sorts itself: an open question stays with its game
            if (i := next((i for i, x in enumerate(games) if x['man']['id'] == held), None)) is None: ask, menu, view = '', None, ''
            else: at[tab] = i; games, g = here()
        events = pygame.event.get()
        if any(e.type == pygame.QUIT for e in events): w.sync.stop = True; return 0
        if w.back != came: came = w.back; win.front()                                # the game has ended
        if front not in w.running: front = ''
        if not win.away: w.loose = False
        win.game = bool(w.running) or w.loose
        for k in [win.key(e) for e in events] + [k for k in win.pads.more() if not win.deaf() and not win.pads.twice(k, 'pad')]:
            if k is None: continue
            first = False
            if front:                                                                    # its game runs: only the way back to the list
                if k in (pygame.K_ESCAPE, pygame.K_BACKSPACE): front = ''
                continue
            if isinstance(k, tuple):
                if k[0] == 'menu':
                    a = actions(w, g)[k[1]:]; menu = None
                    if a: do(a[0][0])
                elif not ask and menu is None:
                    if k[0] == 'page': view, down = k[1], 0
                    elif k[0] == 'tab': tab = k[1]
                    elif k[1] == at[tab] and g and tab == PLAY: do('play') if g is not w.now else None
                    elif k[1] == at[tab] and g: view, down = 'about', 0       # a second click opens it
                    else: at[tab] = k[1]
                    games, g = here(); held = g['man']['id'] if g else ''
                continue
            if menu is not None and not actions(w, g): menu = None
            ok, back = k in (pygame.K_RETURN, pygame.K_KP_ENTER), k in (pygame.K_ESCAPE, pygame.K_BACKSPACE)
            if ask:
                if ok and g and ask == 'undo': w.run(w.undo, g)
                elif ok and g and ask == 'uninstall':
                    if not g['man'].get('partial'): w.note = 'Uninstalling'; w.run(w.uninstall, g)
                elif ok and g and not stays(w, g): w.note = f"Moving to {TABS[other(g)]}"; w.run(w.reclass, g, other(g))
                if ok or back: ask = ''
            elif menu is not None:
                a = actions(w, g)
                if ok: do(a[min(menu, len(a) - 1)][0]); menu = None
                elif back or k == pygame.K_p: menu = None
                elif k in (pygame.K_UP, pygame.K_DOWN): menu = (menu + (1 if k == pygame.K_DOWN else -1)) % len(a)
            elif k == pygame.K_i and not page:
                if view: view, down = 'log' if view == 'about' else 'about', 0
                elif g: view, down = 'about', 0
            elif view and back: view = ''
            elif view and k in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_TAB): view, down = ('log' if view == 'about' else 'about') if k == pygame.K_TAB else 'about' if k == pygame.K_LEFT else 'log', 0
            elif view == 'log' and k in (pygame.K_UP, pygame.K_DOWN): down = max(0, min(last, down + (3 if k == pygame.K_DOWN else -3)))
            elif view and k in (pygame.K_x, pygame.K_y): continue
            elif back:
                # leaving in the middle of a swap would leave half a build: downloads stop at once, a swap is waited for
                w.sync.stop = True
                while w.busy: clock.tick(30); pygame.event.pump()
                return 0
            elif page:
                if ok and PC: webbrowser.open(page.url)
            elif tab == PLAY and k == pygame.K_LEFT or tab == PLAY and k == pygame.K_RIGHT and at[tab] % COLS < COLS - 1 and at[tab] < len(games) - 1:
                if k == pygame.K_RIGHT or at[tab] % COLS: at[tab] += 1 if k == pygame.K_RIGHT else -1; games, g = here(); held = g['man']['id']
            elif tab == PLAY and k in (pygame.K_UP, pygame.K_DOWN):
                if k == pygame.K_UP and at[tab] >= COLS: at[tab] -= COLS
                elif k == pygame.K_DOWN and at[tab] // COLS < (len(games) - 1) // COLS: at[tab] = min(at[tab] + COLS, len(games) - 1)
                games, g = here(); held = g['man']['id'] if g else ''
            elif k in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_TAB):                  # in the launcher: to the right of the last picture in a row
                l = list(VIEWS); i = l.index(tab); tab = l[(i + 1) % len(l)] if k == pygame.K_TAB else l[max(0, i - 1)] if k == pygame.K_LEFT else l[min(len(l) - 1, i + 1)]; games, g = here(); held = g['man']['id'] if g else ''
            elif k in (pygame.K_UP, pygame.K_DOWN) and games: at[tab] = (at[tab] + (1 if k == pygame.K_DOWN else -1)) % len(games); g = games[at[tab]]; held = g['man']['id']; games, g = here()
            elif k == pygame.K_y and not page and tab != PLAY: win.show = {'': HAVE, HAVE: NOT, NOT: ''}[win.show]; at = dict.fromkeys(at, 0); games, g = here()
            elif k in (pygame.K_p, pygame.K_m) and not page:
                if actions(w, g): menu = 0
            elif tab == ME and not view:                             # only a look: A goes to the game in its own tab
                if ok and g: tab = g['class']; at[tab] = listed(w, tab, win.show).index(g); games, g = here()
                elif k == pygame.K_x and not w.busy: w.run(w.look)
            elif ok and tab == PLAY and not g: tab = 'ports' if listed(w, 'ports') else 'dev'; games, g = here()
            elif ok and primary(g, tab) == 'Play' and g is not w.now: do('play')
            elif w.busy: continue
            elif ok and w.error and not w.games: w.run(w.look)
            elif ok and primary(g): do('main')
            elif ok and g: view, down = ('about', 0) if not view else ('log' if view == 'about' else 'about', 0)      # up to date: nothing to say yes to, so its page
            elif k == pygame.K_x:
                up = ready(w); w.failed.clear()
                w.run(w.pull, up) if len(up) > (tab != PLAY) else w.run(w.look)
            elif k == pygame.K_r and movable(g): ask = 'move'
            elif k == pygame.K_DELETE and installed(g) and g['man']['id'] not in w.running: ask = 'uninstall'
        win.s.fill(BG); win.hot = []
        win.s.blit(win.logo, (round(win.ox + 80 * win.k), round(win.oy + 40 * win.k))); win.text('GAMES INSTALLER', 510, 62, 44, CYAN, True); x = 511 + win.text('and updater', 511, 118, 28, TEXT)
        win.text(f'Just updated itself to version {VERSION}' if renewed else f'Version {VERSION}', x + 26, 121, 24, GREEN if renewed else DIM)
        if shot and w.games and (i := os.environ.pop('UPDATER_PLAY', '')): g = next(x for x in w.games if x['man']['id'] == i); do('play')
        if front and (f := next((x for x in w.games if x['man']['id'] == front), None)): draw_running(win, w, f)
        elif page: draw_key(win, page, w.error); win.button('B', 'Close', win.button('A', 'Open the page again', 80, 990) if PC else 80, 990)
        else:
            up = ready(w)
            win.text(headline(w), 1840, 86, 36, RED if w.error and not w.busy else TEXT, right=True, width=780)
            games, g = here(); held = g['man']['id'] if g else ''; x = 80; last = draw_page(win, w, g, view, down, ask) if view and g else draw_play(win, w, games, at[tab], ask) if tab == PLAY else draw_machine(win, w, games, at[tab], ask) if tab == ME else draw_list(win, w, games, at[tab], tab, ask)
            if view:
                if (p := primary(g, tab)) and (p == 'Play' or not w.busy) and g is not w.now: x = win.button('A', p, x, 990)
                if actions(w, g)[1:]: x = win.button('START', 'Menu', x, 990)
                x = win.button('RB', PAGE['log' if view == 'about' else 'about'], x, 990)
            elif tab == ME:
                if g: x = win.button('A', 'Go to this game', x, 990)
                if actions(w, g): x = win.button('START', 'Menu', x, 990)
            elif tab == PLAY:
                if g and g is not w.now: x = win.button('A', 'Play', x, 990)
                elif not g and w.games: x = win.button('A', 'Go to the games', x, 990)
                if actions(w, g): x = win.button('START', 'Menu', x, 990)
                if g: x = win.button('RB', 'About', x, 990)
                if not w.busy: x = win.button('X', f"Update {len(up)} game{'s' if len(up) > 1 else ''}" if up else 'Look again', x, 990)
            elif not w.busy:
                if w.error and not w.games: x = win.button('A', 'Try again', x, 990)
                elif primary(g): x = win.button('A', primary(g), x, 990)
                if actions(w, g): x = win.button('START', 'Menu', x, 990)
                if g: x = win.button('RB', 'About', x, 990)
                x = win.button('X', f'Update all {len(up)}' if len(up) > 1 else 'Look again', x, 990)
            elif g: x = win.button('RB', 'About', x, 990)
            if w.games and not only and not view and tab != PLAY: x = win.button('Y', f'Show: {SHOW[win.show]}', x, 990)
            win.button('B', 'Back' if view else 'Stop and close' if w.now else 'Close', x, 990)
            if ask and g: win.hot = []; draw_ask(win, w, g, ask)
            elif menu is not None and (a := actions(w, g)): win.hot = []; draw_menu(win, w, g, a, min(menu, len(a) - 1))
        pygame.display.flip(); clock.tick(10 if front else 30)
        if shot and time.time() - t0 > float(os.environ.get('UPDATER_SHOT_AT', '2')): pygame.image.save(win.s, shot); return 0
