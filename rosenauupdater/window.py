# The window.  RosenauUpdater.sh.keys turns every gamepad into keys, so only the keyboard is read here.
import os, time
import pygame
import qrcodegen
from keypage import KeyPage
from main import mb, log

HERE = os.path.dirname(os.path.abspath(__file__))
BG, PANEL, LINE, TEXT, DIM, CYAN, GREEN, RED = (8, 9, 14), (21, 25, 36), (44, 52, 72), (236, 240, 248), (146, 156, 182), (104, 206, 222), (92, 214, 138), (255, 112, 96)
STATUS = {'ok': ('Up to date', DIM), 'update': ('Update', CYAN), 'new': ('Install', GREEN), 'box_newer': ('Box has a newer build', DIM),
          'held': ('Kept on the older build', DIM), 'needs_full': ('Needs a full copy first', DIM)}


class Win:
    def __init__(self):
        pygame.display.init(); pygame.font.init()
        shot = os.environ.get('UPDATER_SHOT')
        self.s = pygame.display.set_mode((1920, 1080) if shot else (0, 0), 0 if shot else pygame.FULLSCREEN)
        pygame.mouse.set_visible(False); self.w, self.h = self.s.get_size(); self.k = min(self.w / 1920, self.h / 1080); self.fonts = {}
        self.ox = (self.w - 1920 * self.k) / 2; self.oy = (self.h - 1080 * self.k) / 2      # everything is laid out on 1920 x 1080
        i = pygame.image.load(HERE + '/logo.png').convert_alpha(); h = 122 * self.k
        self.logo = pygame.transform.smoothscale(i, (round(i.get_width() * h / i.get_height()), round(h)))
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
    def wrap(self, t, x, y, width, size=30, c=DIM, lines=9):
        f = self.font(size, False); cur = ''; out = []
        for w in t.split():
            if cur and f.size(cur + ' ' + w)[0] > width * self.k: out.append(cur); cur = w
            else: cur = (cur + ' ' + w).strip()
        for i, l in enumerate((out + [cur])[:lines]): self.text(l, x, y + i * size * 1.35, size, c)
        return y + min(len(out) + 1, lines) * size * 1.35
    def button(self, name, label, x, y):
        self.rect(x, y, 46, 46, LINE, 23); f = self.font(26, True); i = f.render(name, True, TEXT)
        self.s.blit(i, (round(self.ox + (x + 23) * self.k - i.get_width() / 2), round(self.oy + (y + 23) * self.k - i.get_height() / 2)))
        return x + 58 + self.text(label, x + 58, y + 6, 30, DIM) + 44


def draw_key(win, page, error):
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


def draw_list(win, w, sel, ask):
    games = w.games; top = max(0, min(sel - 3, len(games) - 7))
    for r, g in enumerate(games[top:top + 7]):
        i = top + r; y = 190 + r * 108; m = g['man']; on = i == sel
        win.rect(80, y, 1080, 96, PANEL, 14)
        if on: win.rect(80, y, 10, 96, CYAN, 5)
        win.text(m['title'], 116, y + 12, 36, bold=True, width=640)
        if g is w.now:
            p = min(1, w.done / w.total) if w.total else 1
            win.text(f'{w.what.capitalize()}  {mb(w.done)} of {mb(w.total)}' + (f'   {mb(w.rate)} a second' if w.what == 'DOWNLOADING' and w.rate else ''), 116, y + 56, 24, CYAN)
            win.rect(700, y + 64, 430, 12, LINE, 6); win.rect(700, y + 64, max(12, 430 * p), 12, CYAN, 6); win.text(f'{p * 100:.0f}%', 1130, y + 14, 32, CYAN, True, right=True)
            continue
        t, c = STATUS[g['status']]
        if g.get('fresh'): t, c = 'Ready to play', GREEN
        if g in w.queue: t, c = 'Next in line', CYAN
        if m['id'] in w.failed: t, c = 'Not updated', RED
        win.text(f"{m['version']}   {'Ports' if m['system'] == 'ports' else 'Dev Games'}", 116, y + 56, 24, DIM); win.text(t, 1130, y + 30, 30, c, right=True)
    if len(games) > 7: win.text(f'{sel + 1} of {len(games)}', 1160, 955, 24, DIM, right=True)
    if not games:
        win.text('No games on the shelf yet.' if not w.busy and not w.error else '', 116, 200, 36, DIM); return
    g = games[sel]; m = g['man']; win.rect(1200, 190, 640, 744, PANEL, 14)
    y = win.wrap(m['title'], 1236, 216, 570, 44, TEXT, 2) + 4
    win.text(f"{m['version']}, {time.strftime('%d %b %Y', time.localtime(m['published']))}", 1236, y, 28, CYAN); y += 56
    if m['id'] in w.failed: y = win.wrap(w.failed[m['id']], 1236, y, 570, 28, RED) + 16
    if g['status'] == 'needs_full': y = win.wrap('Some of its big files are not on this box, and not on the shelf yet.', 1236, y, 570, 28, TEXT) + 16
    if g['status'] == 'box_newer': y = win.wrap('Somebody copied a build here after this one was made. Press A only if you want the shelf build instead.', 1236, y, 570, 28, TEXT) + 16
    if g['need'] and g['status'] != 'needs_full': win.text(f"Download: {mb(g['bytes'])}", 1236, y, 28, TEXT); y += 50
    if m.get('notes'):
        win.text("What's new", 1236, y, 30, TEXT, True); win.wrap(m['notes'], 1236, y + 46, 570, 28, DIM, max(1, int((880 - y) / 38)))
    if ask:
        win.rect(500, 400, 920, 260, LINE, 18); win.rect(504, 404, 912, 252, BG, 16)
        win.text('Go back to the build before?', 550, 440, 44, bold=True); win.button('A', 'Yes, go back', 550, 570); win.button('B', 'No', 860, 570)


def headline(w):
    if w.now: return 'Installing' if w.now['status'] == 'new' else 'Updating'
    if w.busy: return w.note + '.' * (1 + int(time.time() * 2) % 3) if w.note else ''
    if w.error: return w.error
    if w.failed: return 'Some games could not be downloaded.'
    up, new = (sum(g['status'] == s for g in w.games) for s in ('update', 'new')); t = []
    if up: t.append(f"{up} update{'s' if up > 1 else ''}")
    if new: t.append(f'{new} to install')
    return ', '.join(t) if t else 'Every game is up to date.' if w.games else ''


def run(w, again):
    win = Win(); clock = pygame.time.Clock(); sel = 0; page = None; ask = False; w.run(w.look); shot = os.environ.get('UPDATER_SHOT'); t0 = time.time()
    while True:
        if w.restart and not w.busy: pygame.quit(); return again
        if w.need_key and not page and not w.busy: page = KeyPage(w.sync, lambda: setattr(w, 'need_key', False)); log('waiting for a key')
        if page and not w.need_key: page.close(); page = None; w.error = ''; w.run(w.look)
        g = w.games[sel] if sel < len(w.games) else None
        for e in pygame.event.get():
            if e.type == pygame.QUIT: w.sync.stop = True; return 0
            if e.type != pygame.KEYDOWN: continue
            ok, back = e.key in (pygame.K_RETURN, pygame.K_KP_ENTER), e.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE)
            if ask:
                if ok and g: w.run(w.undo, g)
                if ok or back: ask = False
            elif back:
                # leaving in the middle of a swap would leave half a build: downloads stop at once, a swap is waited for
                w.sync.stop = True
                while w.busy: clock.tick(30); pygame.event.pump()
                return 0
            elif page: continue
            elif e.key == pygame.K_UP and w.games: sel = (sel - 1) % len(w.games)
            elif e.key == pygame.K_DOWN and w.games: sel = (sel + 1) % len(w.games)
            elif w.busy: continue
            elif ok and w.error and not w.games: w.run(w.look)
            elif ok and g and g['status'] in ('new', 'update', 'box_newer', 'held'): w.run(w.pull, [g])
            elif e.key == pygame.K_x:
                up = [x for x in w.games if x['status'] == 'update']; w.failed.clear()
                w.run(w.pull, up) if len(up) > 1 else w.run(w.look)
            elif e.key == pygame.K_y and g and w.sync.can_undo(g['man']['id']): ask = True
        win.s.fill(BG)
        win.s.blit(win.logo, (round(win.ox + 80 * win.k), round(win.oy + 40 * win.k))); win.text('UPDATER', 510, 66, 44, CYAN, True)
        if page: draw_key(win, page, w.error); win.button('B', 'Close', 80, 990)
        else:
            up = [x for x in w.games if x['status'] == 'update']
            win.text(headline(w), 1840, 86, 36, RED if w.error and not w.busy else TEXT, right=True)
            draw_list(win, w, sel, ask); x = 80
            if not w.busy:
                if w.error and not w.games: x = win.button('A', 'Try again', x, 990)
                elif g and g['status'] in ('new', 'update', 'box_newer', 'held'): x = win.button('A', 'Install' if g['status'] == 'new' else 'Update', x, 990)
                if g and w.sync.can_undo(g['man']['id']): x = win.button('Y', 'Go back a build', x, 990)
                x = win.button('X', f'Update all {len(up)}' if len(up) > 1 else 'Look again', x, 990)
            win.button('B', 'Stop and close' if w.now else 'Close', x, 990)
        pygame.display.flip(); clock.tick(30)
        if shot and time.time() - t0 > float(os.environ.get('UPDATER_SHOT_AT', '2')): pygame.image.save(win.s, shot); return 0
