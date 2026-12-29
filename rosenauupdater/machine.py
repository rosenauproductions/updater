# What this machine is made of, and which of our games suit it.  Nothing found here leaves the machine.
#   profile()              the specs: every value may be missing (None or ''), then nothing is claimed about it
#   measured(...)          the speed a game wrote into its own log here (Batocera)
#   rate(...)              (verdict, reasons): a measured speed beats the estimate from the parts
# What a game needs is on the shelf: "weight" (light, medium, heavy), "gl" and "note" in its manifest (publish.py --weight --gl) or in info/games (requests/games.json).
import ctypes, glob, math, os, platform, re, shutil, subprocess, sys

GOOD, SLOW, BAD, UNKNOWN = 'good', 'slow', 'bad', 'unknown'
NAMES = {GOOD: 'Should run well', SLOW: 'Might be slow', BAD: 'Not recommended', UNKNOWN: 'Not rated yet'}
ORDER = [GOOD, SLOW, BAD, UNKNOWN]
# weight: strength for a smooth 1080p picture, the least that is worth trying, memory in GB, processor cores, what it is
WEIGHTS = {'light': (8, 3, 2, 1, 'a small game'), 'medium': (30, 8, 4, 2, 'a middle-weight 3D game'), 'heavy': (70, 35, 8, 4, 'one of our heaviest 3D games')}
REF = 'the Radeon RX 570 in our main arcade'
# rough strength of graphics chips, Radeon RX 570 = 100.  Rounded from general benchmark lists, good for sorting and nothing finer; the first line that fits counts
CHIPS = [(re.compile(p, re.I), s) for p, s in (
    (r'llvmpipe|softpipe|swiftshader|software|basic render|gdi generic|swrast', 1),
    (r'(rtx|geforce) ?50[89]0', 550), (r'(rtx|geforce) ?50[67]0', 380), (r'(rtx|geforce) ?5050', 250), (r'(rtx|geforce) ?40[89]0', 500), (r'(rtx|geforce) ?4070', 390), (r'(rtx|geforce) ?40[56]0', 260),
    (r'(rtx|geforce) ?30[89]0', 370), (r'(rtx|geforce) ?3070', 320), (r'(rtx|geforce) ?3060', 245), (r'(rtx|geforce) ?3050', 170), (r'(rtx|geforce) ?20[78]0', 270), (r'(rtx|geforce) ?20[56]0', 190),
    (r'gtx ?16[56]0', 130), (r'gtx ?1630', 65), (r'gtx ?10[78]0', 210), (r'gtx ?1060', 145), (r'gtx ?1050', 80), (r'gt ?1030', 36), (r'mx ?[1-5]\d0', 45), (r'gtx ?9[78]0', 140), (r'gtx ?9[56]0', 75), (r'gtx ?7[78]0', 115), (r'gtx ?7[56]0', 60), (r'gt ?7[1-4]0', 11),
    (r'rx ?9\d{3}', 380), (r'rx ?7[89]\d0', 380), (r'rx ?7\d{3}', 280), (r'rx ?6[89]\d0', 360), (r'rx ?6[67]\d0', 240), (r'rx ?6[45]\d0', 120), (r'rx ?6[45]0m', 100), (r'rx ?5[67]\d0', 210), (r'rx ?5[35]00', 125),
    (r'rx ?vega ?(56|64)', 200), (r'rx ?5[89]0', 125), (r'rx ?[45]70', 100), (r'rx ?480', 120), (r'rx ?[45]60', 52), (r'rx ?[45]50', 38), (r'r9 ', 110), (r'r7 ', 45),
    (r'(8[89]0m|780m|8060s|strix|phoenix)', 90), (r'(680m|760m|rembrandt)', 70), (r'(660m|740m)', 45), (r'(vangogh|van gogh|steam ?deck)', 45), (r'vega ?(8|9|10|11)\b|(renoir|cezanne|picasso|raven|lucienne|barcelo)', 27), (r'vega ?[1-7]\b', 18), (r'raphael|mendocino|610m', 13),
    (r'arc.*\b[ab]?[57][5-8]0\b', 180), (r'arc.*a3[18]0', 70), (r'arc.*(1[34]0[vt]|graphics)|(meteor|lunar|arrow) ?lake', 75), (r'iris.*xe|(tiger|alder|raptor) ?lake.*(gt2)', 39), (r'xe graphics|uhd.*7[37]0|(alder|raptor|rocket) ?lake', 24), (r'uhd.*(75\d|73\d)', 22),
    (r'iris', 22), (r'uhd.*6[0-1]0|(gemini|apollo|jasper|elkhart) ?lake|alder ?lake-n', 9), (r'uhd|coffee ?lake|comet ?lake', 17), (r'hd (graphics )?[56]30|(skylake|kaby ?lake).*gt2', 14), (r'hd (graphics )?[56][12]\d', 12), (r'hd (graphics )?(5[56]00|4[46]00)|haswell|broadwell', 9), (r'hd (graphics )?[2345]\d{2,3}|(ivy|sandy) ?bridge', 5),
    (r'apple m\d+ ultra', 500), (r'apple m\d+ max', 330), (r'apple m\d+ pro', 190), (r'apple m[345]', 130), (r'apple m2', 110), (r'apple m1', 85),
)]


def run(*a, timeout=6):
    try: return subprocess.run(a, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout, creationflags=0x08000000 if os.name == 'nt' else 0).stdout.decode(errors='replace')
    except (OSError, subprocess.SubprocessError): return ''

def read(path):
    try:
        with open(path, errors='replace') as f: return f.read()
    except OSError: return ''

def num(p, t):
    m = re.search(p, t); return float(m[1]) if m else None

def tidy(name):
    # "AMD Radeon RX 570 Series (radeonsi, polaris10, ...)", "Mesa Intel(R) HD Graphics 530 (SKL GT2)", "NVIDIA GeForce RTX 3060/PCIe/SSE2"
    name = re.sub(r'\((R|TM|C)\)', '', name, flags=re.I); name = re.sub(r'\s*\(.*|/PCIe.*| Series\b|^Mesa (DRI )?|^ANGLE \(', '', name)
    return re.sub(r'\s+', ' ', name).strip()

def tidy_cpu(name):
    name = re.sub(r'\((R|TM|C)\)|\bCPU\b|\b\d+-Core Processor\b|\bProcessor\b|\d+th Gen ', '', name, flags=re.I); return re.sub(r'\s+', ' ', name.split('@')[0]).strip()

def strength(gpu, raw=''):
    return next((s for p, s in CHIPS if p.search(gpu) or p.search(raw)), None)


def probe():
    # its own process: asks the driver through a hidden window, so a bad driver cannot take the Updater with it
    os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'; import pygame
    pygame.display.init()
    if sys.platform == 'darwin':
        for k, v in ((pygame.GL_CONTEXT_MAJOR_VERSION, 4), (pygame.GL_CONTEXT_MINOR_VERSION, 1), (pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE), (pygame.GL_CONTEXT_FORWARD_COMPATIBLE_FLAG, 1)): pygame.display.gl_set_attribute(k, v)
    pygame.display.set_mode((64, 64), pygame.OPENGL | pygame.HIDDEN)
    lib = ctypes.WinDLL('opengl32') if os.name == 'nt' else ctypes.CDLL('/System/Library/Frameworks/OpenGL.framework/OpenGL' if sys.platform == 'darwin' else 'libGL.so.1')
    f = lib.glGetString; f.restype = ctypes.c_char_p; f.argtypes = [ctypes.c_uint]
    print('RENDERER', (f(0x1F01) or b'').decode(errors='replace')); print('VERSION', (f(0x1F02) or b'').decode(errors='replace'))


def linux(p):
    t = read('/proc/cpuinfo'); p['cpu'] = tidy_cpu((re.search(r'model name\s*: (.*)', t) or ['', ''])[1])
    p['threads'] = os.cpu_count(); p['cores'] = len(set(re.findall(r'physical id\s*: (\d+)[\s\S]*?core id\s*: (\d+)', t))) or p['threads']
    k = num(r'MemTotal:\s+(\d+)', read('/proc/meminfo')); p['ram'] = k / 1048576 if k else None
    os.environ.setdefault('DISPLAY', ':0.0'); g = run('glxinfo', '-B')
    p['raw'] = (re.search(r'OpenGL renderer string: (.*)', g) or ['', ''])[1]; p['gl'] = (re.search(r'Max core profile version: (\d\.\d)', g) or re.search(r'OpenGL core profile version string: (\d\.\d)', g) or ['', ''])[1]
    v = num(r'Dedicated video memory: (\d+) MB', g)
    if not p['raw']: p['raw'] = '; '.join(x.split(': ', 1)[1] for x in run('lspci').splitlines() if re.search('VGA|3D controller|Display controller', x) and ': ' in x)
    for i in range(4):
        b = num(r'(\d+)', read(f'/sys/class/drm/card{i}/device/mem_info_vram_total'))
        if b: v = max(v or 0, b / 1048576)
    p['vram'] = v / 1024 if v else None
    x = re.search(r'^(\d+)x(\d+)\S*\s+.*?([\d.]+)\*', re.sub(r'^\s+', '', run('xrandr'), flags=re.M), re.M)
    if x: p['screen'] = (int(x[1]), int(x[2])); p['hz'] = float(x[3])
    try: s = (read('/usr/share/batocera/batocera.version').split() or [''])[0]
    except IndexError: s = ''
    p['os'] = 'Batocera ' + s if s else 'Linux'


def windows(p):
    import winreg
    def reg(key, name):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k: return winreg.QueryValueEx(k, name)[0]
        except OSError: return None
    p['cpu'] = tidy_cpu(reg(r'HARDWARE\DESCRIPTION\System\CentralProcessor\0', 'ProcessorNameString') or ''); p['threads'] = os.cpu_count()
    class Mem(ctypes.Structure): _fields_ = [('len', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in 'abcdefg']
    m = Mem(); m.len = ctypes.sizeof(m)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)): p['ram'] = m.a / (1 << 30)
    n = ctypes.c_ulong(0); f = ctypes.windll.kernel32.GetLogicalProcessorInformation; f(None, ctypes.byref(n))
    b = (ctypes.c_ubyte * n.value)()
    if n.value and f(b, ctypes.byref(n)): p['cores'] = sum(int.from_bytes(bytes(b[i + 8:i + 12]), 'little') == 0 for i in range(0, n.value, 32))      # entries of 32 bytes, 0 = a core
    cards = {}
    for i in range(12):
        k = r'SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\%04d' % i; d = reg(k, 'DriverDesc'); v = reg(k, 'HardwareInformation.qwMemorySize')
        if d: cards[tidy(d)] = v / (1 << 30) if isinstance(v, int) else None
    gl(p)
    if not p.get('raw') or strength(p['raw']) in (None, 1): p['raw'] = max(cards, key=lambda c: strength(c) or 0, default=p.get('raw', ''))
    p['vram'] = cards.get(tidy(p['raw'])); v = sys.getwindowsversion(); p['os'] = 'Windows 11' if v.build >= 22000 else f'Windows {v.major}'


def mac(p):
    s = lambda n: run('/usr/sbin/sysctl', '-n', n).strip()
    p['cpu'] = tidy_cpu(s('machdep.cpu.brand_string')); p['cores'] = int(s('hw.physicalcpu') or 0) or None; p['threads'] = os.cpu_count(); m = s('hw.memsize'); p['ram'] = int(m) / (1 << 30) if m else None
    gl(p); p['raw'] = p.get('raw') or p['cpu']; p['os'] = 'macOS ' + platform.mac_ver()[0]


def gl(p):
    t = run(sys.executable, os.path.abspath(__file__), '--probe', timeout=15)
    p['raw'] = p.get('raw') or (re.search(r'RENDERER (.*)', t) or ['', ''])[1].strip(); p['gl'] = p.get('gl') or (re.search(r'VERSION (\d\.\d)', t) or ['', ''])[1]


def profile(folder, screen=None):
    # folder: where the games are, screen: the size the window sees (Windows and Mac)
    p = {'cpu': '', 'cores': None, 'threads': None, 'ram': None, 'raw': '', 'gl': '', 'vram': None, 'screen': screen, 'hz': None, 'os': '', 'arch': platform.machine().lower()}
    try: (windows if os.name == 'nt' else mac if sys.platform == 'darwin' else linux)(p)
    except Exception as e: p['problem'] = f'{type(e).__name__}: {e}'       # half a profile is better than none
    if not p['gl'] and sys.platform.startswith('linux'): gl(p)
    p['gpu'] = tidy(p['raw']); p['strength'] = strength(p['gpu'], p['raw'])
    try: d = shutil.disk_usage(folder); p['free'], p['disk'] = d.free, d.total
    except OSError: p['free'] = p['disk'] = None
    return p


def gb(v): return f'{v:.0f} GB' if v >= 9.5 else f'{v:.1f} GB'.replace('.0 ', ' ')

def ram(p): return math.ceil(p['ram'] - .1) if p['ram'] else None      # a little is always kept back by the machine itself

def share(s):
    # how strong next to the main arcade, in words
    if s >= 160: return f'about {s / 100:.0f} times as strong as {REF}'
    if s >= 115: return f'stronger than {REF}'
    if s >= 85: return f'about as strong as {REF}'
    if s >= 40: return f'about {"two thirds" if s >= 60 else "half"} as strong as {REF}'
    return f'about {"a third" if s >= 29 else "a quarter" if s >= 22 else "a sixth" if s >= 15 else "a seventh" if s >= 13 else "a tenth" if s >= 8 else "a small part"} as strong as {REF}' if s >= 8 else f'far weaker than {REF}'

def specs(p):
    # (what, value, remark) for the page.  Estimates say so in the window
    out = [('System', p['os'], '')]
    c = f"{p['cores']} cores" if p['cores'] else ''
    out.append(('Processor', p['cpu'] or 'Not found', c + (f", {p['threads']} threads" if c and p['threads'] and p['threads'] != p['cores'] else '')))
    s = p['strength']; out.append(('Graphics', p['gpu'] or 'Not found', 'draws without a graphics card, very slow' if s == 1 else share(s) if s else 'its strength is not known to the Installer' if p['gpu'] else ''))
    v = [f"OpenGL {p['gl']}"] if p['gl'] else []
    if p['vram'] and p['vram'] >= .9: v.append(f"{gb(p['vram'])} of video memory")
    if v: out.append(('', ', '.join(v), ''))
    out.append(('Memory', gb(ram(p)) if p['ram'] else 'Not found', ''))
    if p['screen']: out.append(('Screen', f"{p['screen'][0]} x {p['screen'][1]}" + (f", {p['hz']:.0f} Hz" if p['hz'] else ''), 'games cannot look smoother than that' if p['hz'] and p['hz'] < 50 else ''))
    if p['free'] is not None: out.append(('Free space', f"{gb(p['free'] / (1 << 30))} of {gb(p['disk'] / (1 << 30))}", ''))
    return out


FPS = [(re.compile(r'\bspeed: ([\d.]+) pictures a second'), 1), (re.compile(r'\[speed\] ([\d.]+) ms a frame'), 0), (re.compile(r'(?:^|\s)([\d.]+) fps\b'), 1), (re.compile(r'\bfps:? +([\d.]+)'), 1)]

def log_of(launcher, gid):
    # Batocera: the launcher says it, LOG=/userdata/system/logs/x.log.  Windows and Mac: <id>.log beside the game or where our games keep their saves
    if launcher.endswith('.sh'): m = re.search(r'^\s*LOG="?(/[\w./-]+\.log)"?\s*$', read(launcher), re.M); return m[1] if m else None
    places = [os.path.dirname(launcher)] + [d for v in ('APPDATA', 'LOCALAPPDATA') if os.environ.get(v) for d in glob.glob(os.path.join(os.environ[v], 'RosenauProductions', '*'))]
    if sys.platform == 'darwin': places += glob.glob(os.path.expanduser('~/Library/Application Support/RosenauProductions/*'))
    return max((p for d in places if os.path.isfile(p := os.path.join(d, gid + '.log'))), key=os.path.getmtime, default=None)

def measured(launcher, gid, hz=None):
    log = log_of(launcher, gid)
    if not log: return None
    try:
        with open(log, 'rb') as f: f.seek(max(0, os.path.getsize(log) - (2 << 20))); t = f.read().decode(errors='replace')
    except OSError: return None
    speeds = []; small = []
    for l in t.splitlines():
        if re.search(r'bench|QA REPORT|hills AUTO|FLOWN', l): continue
        v = next(((float(x[1]) if up else 1000 / max(.1, float(x[1]))) for p, up in FPS if (x := p.search(l))), None)
        if v is not None: speeds.append(v)
        x = re.search(r'picture (?:at |scale )?([\d.]+) ?(%|lines|)', l)
        if x: small.append(float(x[1]) / (100 if x[2] == '%' else 1080 if x[2] == 'lines' else 1))
    speeds = speeds[1:]                                        # the first one is still loading
    if len(speeds) < 5: return None
    speeds.sort(); small.sort(); return {'fps': round(speeds[len(speeds) // 2]), 'low': round(speeds[len(speeds) // 10]), 'picture': round(min(1, small[len(small) // 2]), 2) if small else None}


def rate(p, need, size=0, installed=False, speed=None):
    # need: {'weight', 'gl', 'note'}; size: bytes to download and unpack
    w = WEIGHTS.get(need.get('weight')); why = []; g = need.get('gl')
    if p['arch'] not in ('x86_64', 'amd64') and sys.platform.startswith('linux'): return BAD, ['Our games are made for Intel and AMD processors, this machine has another kind.']
    if not installed and size and p['free'] is not None and p['free'] < size: why.append(f"There is not enough free space: it needs {gb(size / (1 << 30))}, {gb(p['free'] / (1 << 30))} are free.")
    full = bool(why)
    if speed:
        top = min(60, p['hz'] or 60); r = speed['fps'] / top; cut = speed['picture'] is not None and speed['picture'] < .6
        v = GOOD if r >= .85 and not cut else SLOW if r >= .45 else BAD
        why.append(f"Measured here: about {speed['fps']} pictures a second the last time it was played" + (f", {speed['low']} in the busy moments." if speed['low'] < speed['fps'] - 5 else '.'))
        if speed['picture'] is not None and speed['picture'] < .95: why.append(f"It drew a smaller picture to keep up, {speed['picture'] * 100:.0f}% of full size.")
        return BAD if full else v, why
    if g and p['gl'] and tuple(map(int, g.split('.'))) > tuple(map(int, p['gl'].split('.'))): return BAD, why + [f"It needs OpenGL {g}, this machine has {p['gl']}."]
    if not w: return (BAD if full else UNKNOWN), why + ['Nobody has written down yet what this game needs.']
    ok, least, mem, cores, kind = w; s = p['strength']; n = p['screen'][0] * p['screen'][1] / (1920 * 1080) if p['screen'] else 1; k = max(1, n) ** .7
    def step(k): return GOOD if s >= ok * k else SLOW if s >= least * k else BAD
    chip = p['gpu'] or 'the graphics chip'
    if s is None:
        v = GOOD if need['weight'] == 'light' and p['gl'] and float(p['gl']) >= 3.3 else UNKNOWN
        why.append(f'It is {kind}. ' + (f'The Installer does not know how strong {chip} is' + (', but this game needs little.' if v == GOOD else '.')))
    else:
        v = step(k); much = 'That is enough' if v == GOOD else 'That may be too little for a smooth picture' if v == SLOW else 'That is too weak for it'
        why.append(f"It is {kind}, and {chip} is {'the card in our main arcade' if 'RX 570' in chip else share(s) if s > 1 else 'not a real graphics card'}. " + much + '.')
        if k > 1.05 and ORDER.index(step(1)) < ORDER.index(v): why.append(f"The screen is {p['screen'][0]} x {p['screen'][1]}. Set to 1920 x 1080 it has much less to draw: then it is {'fine' if step(1) == GOOD else 'worth a try'}.")
        elif v == SLOW: why.append('Lower the picture size in its settings, or play with fewer people on one screen.')
    m = ram(p)
    if m and m < mem: why.append(f'It wants {mem} GB of memory, this machine has {m} GB.'); v = SLOW if v == GOOD else v
    if p['cores'] and p['cores'] < cores: why.append(f"It likes {cores} processor cores, this machine has {p['cores']}."); v = SLOW if v == GOOD else v
    if need.get('note') and v != BAD: why.append(need['note'])
    return BAD if full else v, why


if __name__ == '__main__' and '--probe' in sys.argv: probe()
