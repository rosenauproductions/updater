# Every controller as a few keys: Enter = A, Esc = B, x, y, p = Start, i = the right shoulder button (the page of a game), delete = the left one, tab = Home on a Wii remote, up, down, left, right.  Any pad works at any time, not only player 1's.
# Known pads come through SDL's controller list (A is the lower button), anything else through the plain joystick, Wii remotes straight from Linux.
import os, struct, time
import pygame
OK, BACK, X, Y, START, UP, DOWN = pygame.K_RETURN, pygame.K_ESCAPE, pygame.K_x, pygame.K_y, pygame.K_p, pygame.K_UP, pygame.K_DOWN
LEFT, RIGHT, RB, LB, TAB = pygame.K_LEFT, pygame.K_RIGHT, pygame.K_i, pygame.K_DELETE, pygame.K_TAB
PAD = {0: OK, 1: BACK, 2: X, 3: Y, 6: START, 9: LB, 10: RB, 11: UP, 12: DOWN, 13: LEFT, 14: RIGHT}; SELECT = (4, 5)      # SDL's button numbers; 5 = the logo button
RAW = {0: OK, 1: BACK, 2: X, 3: Y, 4: LB, 5: RB, 7: START}; RAW_SELECT = (6, 8)                    # a joystick SDL does not know: the order of an Xbox pad
# Wii remote, upright or sideways: A or 2 = OK, B or 1 = back, + = x, - = the menu, Home = the other tab
WII = {304: OK, 258: OK, 305: BACK, 257: BACK, 407: X, 412: START, 316: TAB, 103: UP, 106: UP, 108: DOWN, 105: DOWN}
EV = struct.Struct('llHHi')


class Pads:
    def __init__(self, log=print):
        self.log = log; self.open = {}; self.down = {}; self.sel = set(); self.wii = {}; self.next = 0; self.last = {}; self.ctl = None
        try: pygame.joystick.init()
        except pygame.error as e: log('no joysticks:', e)
        try: from pygame._sdl2 import controller; controller.init(); self.ctl = controller
        except Exception as e: log('no controller list, plain joysticks only:', e)
        self.scan()

    def scan(self):
        self.next = time.time() + 2
        for i in range(pygame.joystick.get_count()):
            try:
                j = pygame.joystick.Joystick(i); n = j.get_instance_id()
                name = j.get_name()
                if n in self.open or name.startswith('Nintendo Wii Remote') and 'Pro' not in name and 'Classic' not in name: continue
                known = bool(self.ctl and self.ctl.is_controller(i)); self.open[n] = (known, self.ctl.Controller(i) if known else j, j)
                self.log('controller:', name, '' if known else f'(plain joystick, {j.get_numbuttons()} buttons)')
            except pygame.error as e: self.log('controller', i, e)
        try:
            with open('/proc/bus/input/devices') as f: blocks = f.read().split('\n\n')
        except OSError: return
        self.wiimotes(blocks)

    def wiimotes(self, blocks, folder='/dev/input/'):
        for b in blocks:
            if 'N: Name="Nintendo Wii Remote"' not in b: continue
            for h in b.split('Handlers=', 1)[-1].split('\n')[0].split():
                if h.startswith('event') and h not in self.wii:
                    try: self.wii[h] = os.open(folder + h, os.O_RDONLY | os.O_NONBLOCK); self.log('controller: Wii remote', h)
                    except OSError as e: self.log('Wii remote', h, e)

    def any(self): return bool(self.open or self.wii)

    def hold(self, src, key):
        # a direction that stays pressed goes on moving, for 5 seconds at most (a pedal can rest at the end of its way)
        if key is None: self.down.pop(src, None); return None
        if src in self.down and self.down[src][0] == key: return None
        self.down[src] = [key, time.time() + .45, time.time() + 5]; return key

    def press(self, n, select, key, pressed):
        if select: (self.sel.add if pressed else self.sel.discard)(n); return None
        if key in (UP, DOWN):
            if pressed: return self.hold((n, 'b'), key)
            return self.hold((n, 'b'), None)
        if not pressed: return None
        return BACK if key == START and n in self.sel else key                  # Select + Start closes, as everywhere on Batocera

    def key(self, e):
        # what an event of a pad means, or None
        n = getattr(e, 'instance_id', None); known = self.open.get(n, (None,))[0]
        if e.type in (pygame.JOYDEVICEADDED, pygame.CONTROLLERDEVICEADDED): self.scan(); return None
        if e.type == pygame.JOYDEVICEREMOVED: self.open.pop(n, None); self.sel.discard(n); self.down = {s: v for s, v in self.down.items() if s[0] != n}; return None
        if e.type in (pygame.CONTROLLERBUTTONDOWN, pygame.CONTROLLERBUTTONUP): return self.press(n, e.button in SELECT, PAD.get(e.button), e.type == pygame.CONTROLLERBUTTONDOWN)
        if e.type == pygame.CONTROLLERAXISMOTION and e.axis in (0, 1): return self.stick(n, e.value / 32767, e.axis)
        if known is not False: return None                                        # a known pad also sends plain joystick events
        if e.type in (pygame.JOYBUTTONDOWN, pygame.JOYBUTTONUP): return self.press(n, e.button in RAW_SELECT, RAW.get(e.button), e.type == pygame.JOYBUTTONDOWN)
        if e.type == pygame.JOYHATMOTION:
            side = self.hold((n, 'hx'), RIGHT if e.value[0] > 0 else LEFT if e.value[0] < 0 else None)
            return self.hold((n, 'h'), UP if e.value[1] > 0 else DOWN if e.value[1] < 0 else None) or side
        if e.type == pygame.JOYAXISMOTION and e.axis in (0, 1): return self.stick(n, e.value, e.axis)
        return None

    def stick(self, n, v, axis):
        s = (n, 'xy'[axis]); on = s in self.down; less, more = ((LEFT, RIGHT), (UP, DOWN))[axis]
        return self.hold(s, less if v < -.6 else more if v > .6 else self.down[s][0] if on and abs(v) > .4 else None)

    def more(self):
        # once per picture: keys that no event brings
        out = []; now = time.time()
        if now > self.next: self.scan()
        for h, fd in list(self.wii.items()):
            try:
                while True:
                    d = os.read(fd, EV.size * 32)
                    if not d: break
                    for i in range(0, len(d) - EV.size + 1, EV.size):
                        _, _, t, c, v = EV.unpack_from(d, i)
                        if t == 1 and v < 2 and c in WII and (k := self.press(h, False, WII[c], v == 1)): out.append(k)
            except BlockingIOError: pass
            except OSError: os.close(fd); del self.wii[h]; self.down.pop((h, 'b'), None)      # switched off
        for s in self.down.values():
            if s[0] in (UP, DOWN) and s[1] < now < s[2]: s[1] = now + .12; out.append(s[0])
        return out

    def twice(self, key, src):
        # one press can arrive two ways (Batocera can turn a pad into keys as well): the second one is dropped
        t, s = self.last.get(key, (0, None)); now = time.time()
        if s != src and now - t < .15: return True
        self.last[key] = (now, src); return False
