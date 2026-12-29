# The page a phone opens to give this box its key: a key has 93 letters, nobody wants to type that with a gamepad.
import html, secrets, socket, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from engine import PC, REPO, SyncError

OWNER, NAME = REPO.split('/')
MAKE = 'https://github.com/settings/personal-access-tokens/new?' + urllib.parse.urlencode(
    {'name': 'Rosenau Games Installer', 'description': 'Lets a Batocera box download finished game builds', 'target_name': OWNER, 'expires_in': 'none', 'contents': 'read'})
PAGE = '''<!doctype html><meta name=viewport content="width=device-width,initial-scale=1"><title>Rosenau Games Installer</title>
<style>body{font:18px/1.5 system-ui,sans-serif;background:#08090e;color:#e9edf6;max-width:34em;margin:auto;padding:1.2em}a{color:#68cede}
.b{display:block;width:100%%;box-sizing:border-box;padding:.8em;border:0;border-radius:.5em;background:#68cede;color:#141414;font:bold 1em system-ui;text-align:center;text-decoration:none}
textarea{width:100%%;box-sizing:border-box;height:6em;font:15px monospace;border-radius:.5em;padding:.6em;margin:.5em 0}li{margin:.7em 0}.m{color:#68cede;font-weight:bold}</style>
<h2>Give this WHERE its key</h2><p class=m>%s</p>%s'''
PAGE = PAGE.replace('WHERE', 'computer' if PC else 'box')
FORM = f'''<ol><li><a class=b target=_blank rel=noreferrer href="{html.escape(MAKE)}">Make a key on GitHub</a></li>
<li>Under <b>Repository access</b> choose <b>Only select repositories</b> and pick <b>{NAME}</b>.</li>
<li>Press <b>Generate token</b> and copy it. It can only download builds.</li>
<li>Paste it here:<form method=post><textarea name=key autocomplete=off autocapitalize=off spellcheck=false></textarea><button class=b>Send it</button></form></li></ol>'''


def my_address():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try: s.connect(('192.0.2.1', 9)); return s.getsockname()[0]     # sends nothing, only asks which network card would be used
    except OSError: return '127.0.0.1'
    finally: s.close()


class KeyPage:
    def __init__(self, sync, got):
        path = '/' + secrets.token_hex(3)                      # only somebody who sees the TV knows the address

        class H(BaseHTTPRequestHandler):
            def out(self, msg, body, code=200):
                b = (PAGE % (html.escape(msg), body)).encode()
                self.send_response(code); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
            def do_GET(self): self.out('', FORM) if self.path == path else self.out('Look at the TV for the right address.', '', 404)
            def do_POST(self):
                n = int(self.headers.get('Content-Length') or 0)
                if self.path != path or n > 4096: return self.out('Look at the TV for the right address.', '', 404)
                key = urllib.parse.parse_qs(self.rfile.read(n).decode('ascii', 'replace')).get('key', [''])[0]
                try: sync.set_key(key)
                except SyncError as e: return self.out(str(e), FORM)
                self.out('Done. Go back to the Rosenau Games Installer.', ''); got()
            def log_message(self, *a): pass
        self.srv = ThreadingHTTPServer(('127.0.0.1' if PC else '', 0), H); self.srv.daemon_threads = True
        self.url = f'http://{"127.0.0.1" if PC else my_address()}:{self.srv.server_port}{path}'
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self): threading.Thread(target=self.srv.shutdown, daemon=True).start()
