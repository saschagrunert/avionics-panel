"""The live panel (sim/live.py) in the browser: serves the 3D view (viewer/) with the panel playable in it, and an
API for it. Python's standard library only.

    python3 -m sim.page [--keyboard | --family NAME] [--uhid | --vjoy | --sendinput] [--port N] [--host ADDR]
                        [--open]

prints the page's URL (http://127.0.0.1:8000/?sim): the ?sim makes the viewer play the panel (viewer/sim.js).
With --uhid the reports also go to a Linux HID device, as with `python3 -m sim.uhid`; with --vjoy to vJoy's
devices 1 and 2 on Windows, as with `python -m sim.vjoy`. --keyboard runs the keyboard mode (keys.py), whose
keystrokes --sendinput gives to the window in front on Windows (sim/sendinput.py). --family names a profile
(mobiflight.families.FAMILIES), and the page then shows what each joystick button does in it (legend()); the
keyboard mode has no joystick buttons, so it takes none. --open opens the page in the default browser once it is
served.

The API, under /sim/:

- GET events: one Server-Sent Events stream per page. `hello` first, with the page's client ID (a secret: only
  the page can read it), the build (build(): a page that reconnects to a program serving other files reloads),
  the version (version(): the commit of the files, which the page shows; null in a git checkout), the firmware
  names of the caps and knobs geometry.js draws (inputs()), the legend of --family's profile (null without one)
  and the numbers the page keeps to (the detents of a knob's turn, TURN_MAX, ACTS_MAX, WAIT_MAX_MS and BEAT_S in
  ms), then `state` whenever the lights, the unit, the FREQ mode or the buttons change (the lights are read every
  POLL_S, so the FREQ light's 60 ms flashes and the SHIFT light's 125 ms pulse reach the page; in keyboard mode
  the buttons are the keyboard's, with the shortcut), and `fault` for an error in code.py's loop, which then
  reloads (not `error`: EventSource has an event of that name).
- POST act?client=ID: actions, one per line, run in order and at once, together but for a `wait MS` between them:
  `press NAME`, `release NAME` (a key, push or RANGE switch) and `turn RING DETENTS` (all in the same ms,
  sim.live.TURN_MAX at most). `wait MS` (WAIT_MAX_MS at most) starts the next action MS after this page's last one, or
  at once if that has passed: actions made one after another that come late together, as after a network stall, stay
  as far apart as they were made, or two taps would be a chord. All waits together keep the panel WAIT_MAX_MS behind
  at most (sim.live.Live.apart). Nothing else paces the actions. An empty request only says that the page is still
  there. 204, or 400 with the reason (nothing runs), 409 for a client that has gone, 411 for a body without a
  Content-Length (chunked), 413 for a body over BODY_MAX, 503 once the panel has stopped.

Any other GET is for a file of viewer/: 200, or 404 for one that is not there and for a folder, which has no
listing (a folder named without its trailing slash first gets http.server's 301 to it), but / goes to /?sim (302),
and so does the page with play and without sim in its query (/?play, /index.html?play), the view's link to the
panel that plays in the browser alone (viewer/play.js): here it plays with the program.
HEAD answers as GET does, without the body (the stream's opens no stream). A POST to another path gets 404, any
other method 501, and a request http.server cannot read its 400, 414, 431 or 505.

A page that goes lets go of what it holds, unless another page holds it too: when its stream closes, and when it
has not posted for LEASE_S (a tablet that drops off the network closes nothing; the page posts every BEAT_S).
A browser asks before it reuses a file it has kept (Cache-Control: no-cache) and always gets the file, never a
304, so the page it shows is the one this program serves; an open page that reconnects to another build of it
reloads. A connection that stalls for TIMEOUT_S is closed.
Only this server's own page drives the panel: a request with a Host other than an IP address or localhost with
the server's port (DNS rebinding), from another Origin, or from another site (Sec-Fetch-Site) gets 403, except a
link to the page itself from another site; no other site may frame the page (clickjacking), and none can read a
client ID.

A fatal error of the live panel ends the program with its traceback; the page then says it is disconnected.
"""
import argparse
import contextlib
import errno
import hashlib
import ipaddress
import json
import os
import re
import secrets
import selectors
import socket
import sys
import threading
import time
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from sim import FREQ_NAMES, LIGHTS, TILT, buttons_in, function_in, key_name
from sim.hardware import VERSION_PY, load, make_keys
from sim.live import DETENTS, TURN_MAX, USAGE, Live, parse
from sim.sendinput import SendInput
from sim.uhid import Uhid
from sim.vjoy import VJoy

VIEWER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "viewer")
GEOMETRY = os.path.join(VIEWER, "geometry.js")
POLL_S = 0.01        # the stream reads the lights and the reports this often
LEASE_S = 3          # a page that has not posted for this long has gone ...
BEAT_S = 1           # ... so it posts this often, an empty request if it has nothing else
TIMEOUT_S = 10       # a request or a stream's event that takes longer ends its connection
BODY_MAX = 65536     # bytes of an act request at most
ACTS_MAX = 64        # actions in one request at most: a page sends a few, so none can queue minutes of changes
WAIT_MAX_MS = 2000   # a wait between them, and how far all waits keep the panel behind, at most: as long as the page
                     # waits for a request's answer (sim.js: two beats), so what is made meanwhile keeps its times
ACTS = {"press": USAGE["press"], "release": USAGE["release"], "turn": "turn RING DETENTS",    # what act takes
        "wait": USAGE["wait"]}
WSAEACCES = 10013    # OSError.winerror (with errno 13) for a port Windows gives to no one: another program has it
                     # to itself, or it lies in a range that Windows keeps, as for Hyper-V and WSL
PORT_MAX = 65535
NOTHING = "nothing"  # the legend of a button the profile leaves unmapped, with the profile's reason after it


def port(text):
    """--port's value: 0, for any free port, to PORT_MAX"""
    number = int(text)
    if not 0 <= number <= PORT_MAX:
        raise ValueError(text)
    return number


def build(directory=VIEWER):
    """The build of the page: a hash of the files under directory, by their paths and contents"""
    digest = hashlib.sha256()
    for top, dirs, files in os.walk(directory):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(top, name)
            with open(path, "rb") as f:
                data = f.read()
            digest.update(f"{os.path.relpath(path, directory)}\0{len(data)}\0".encode() + data)
    return digest.hexdigest()[:16]


def version(path=VERSION_PY):
    """The commit of the files as firmware/version.py names it ("2026-11-14, 5d1c305"), which git archive (a
    release's source code) and windows/make_zip.py fill in; None in a git checkout, which keeps the placeholder"""
    text = str(getattr(load(path), "VERSION", "$")) if os.path.isfile(path) else "$"
    return None if text.startswith("$") else text


VERSION = version()


def inputs(path=GEOMETRY):
    """The firmware's input names of the caps and knobs geometry.js draws: {"keys": {cap legend: switch},
    "knobs": {knob: {"outer", "inner" or "ring": its ring, "push": switch, RANGE's "tilt": {way: switch}}}}"""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    geometry = json.loads(text[text.index("{"):text.rindex("}") + 1])
    keys = {label: key_name(label) for row in geometry["key_legends"] for label, _ in row}
    knobs = {}
    for knob in geometry["knobs"]:
        if knob == "RANGE":      # its centre push closes the tilt's "com" alone, a tilt closes it and a direction
            knobs[knob] = {"ring": "RANGE", "push": "RANGE_COM", "tilt": TILT}
        else:
            knobs[knob] = {"outer": f"{knob}_OUTER", "inner": f"{knob}_INNER", "push": f"{knob}_PUSH"}
    return {"keys": keys, "knobs": knobs}


def legend(family):
    """What each joystick button does in a profile of FAMILIES: {device: {button: what}}, what being the events and
    variables its codes set, as MobiFlight's list names them (mobiflight.profile.label()), or NOTHING and the
    profile's reason for a button it leaves unmapped"""
    # imported here and in main(), the program's start: a module that imports sim.page needs no profiles
    from mobiflight.families import FAMILIES
    from mobiflight.profile import actions as codes
    from mobiflight.profile import label

    profile, out = FAMILIES[family], {}
    for device in (1, 2):
        table = profile.DEVICE[device]
        out[device] = {button: label(" ".join(codes(entry).values())) for button, entry in table.items()}
        out[device].update({button: f"{NOTHING} ({why})" for button, why in profile.UNMAPPED[device].items()})
    return out


def actions(body):
    """[(action, arguments)] of an act request's lines (ACTS), ACTS_MAX at most with the waits; ValueError for a
    wrong one"""
    lines = list(filter(None, (parse(line, ACTS) for line in body.splitlines())))
    if len(lines) > ACTS_MAX:
        raise ValueError(f"{ACTS_MAX} actions in one request at most")
    if any(action == "wait" and not 0 <= args[0] <= WAIT_MAX_MS for action, args in lines):
        raise ValueError(f"usage: {ACTS['wait']} (0 to {WAIT_MAX_MS})")
    return [(action, args + [0] if action == "turn" else args) for action, args in lines]


def local(host, port):
    """Is a Host header this server's own: an IP address or localhost, with the server's port (a browser leaves
    out port 80)? Another name could be one that a site has pointed at this machine."""
    match = re.fullmatch(r"(\[[0-9A-Fa-f:.]+\]|[^:\[\]]+)(?::([0-9]+))?", host)
    if not match or int(match[2] or 80) != port:
        return False
    with contextlib.suppress(ValueError):
        ipaddress.ip_address(match[1].strip("[]"))
        return True
    return match[1] == "localhost"


def lan_address():
    """This computer's address on its network, as a tablet beside it reaches it (127.0.0.1 without one). Connecting
    a UDP socket only picks the route: nothing is sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))        # TEST-NET-1, never routed anywhere
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def firewall(host, platform=sys.platform, python=sys.executable):
    """What to do when a tablet cannot open the page: Windows' firewall lets nothing in for python.exe on a network
    marked public, nor where its user did not allow it (windows/firewall.bat). None on loopback, off Windows, and
    for a Python other than the zip's, which firewall.bat beside its python folder lets through."""
    bat = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(python))), "firewall.bat")
    if platform == "win32" and not ipaddress.ip_address(host).is_loopback and os.path.isfile(bat):
        return ("If a tablet cannot open it, run the zip's firewall.bat as administrator (right-click it, Run as "
                "administrator): it lets the simulator through Windows' firewall on private networks, from this "
                "PC's own subnet.")
    return None


class Page(ThreadingHTTPServer):
    daemon_threads = True
    # Windows' SO_REUSEADDR lets a second server bind a port that another one listens on, and either then gets
    # the connections: there the port must be free
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, live, address=("127.0.0.1", 0), forward=None, family=None):
        """Serves the page for a Live, not started yet: start it with output as its output. forward(device,
        report) gets every report too (Uhid.send). family: the profile of the page's legend (legend()), or None."""
        super().__init__(address, partial(Handler, directory=VIEWER))
        self.live, self.forward, self.inputs, self.build = live, forward, inputs(), build()
        self.legend = legend(family) if family else None
        self.reports = {}                      # the last report of each device
        self.held, self.seen = {}, {}          # each client's switches held, and when it last posted
        self.lock, self.closing = threading.Lock(), threading.Event()

    @property
    def url(self):
        host, port = self.server_address[:2]
        if host == "0.0.0.0":                  # on every interface: the address a tablet opens
            host = lan_address()
        return f"http://{host}:{port}/?sim"

    def output(self, device, report):
        self.reports[device] = report
        if self.forward:
            self.forward(device, report)

    def state(self):
        """The lights (their duty as a share of full on: 1, or 0.25 for SHIFT's dim pulse or blink), the unit and
        the FREQ mode (the panel's: the FREQ light also blinks for ADF and counts with short flashes) and each
        device's buttons by name; in keyboard mode the keyboard's ("keyboard") function with its shortcut and unit.
        code.py's thread and the output change them meanwhile, so code.py's globals and the reports are read once
        each. A reload starts the globals anew, without LED_DUTY until code.py has set it: the lights are off
        until then."""
        live, lights, reports = self.live, {}, dict(self.reports)
        code = live.code or {}
        full = code.get("LED_DUTY")
        for i, name in enumerate(LIGHTS):
            duty = live.light(name)
            lights[name] = round(duty / full[i], 3) if duty and full else 0
        if live.keyboard:
            buttons = {}
            if 1 in reports:
                report = reports[1]
                dev, name = function_in(report)
                unit = " (unit 2)" if dev == 2 else ""
                buttons["keyboard"] = [f"{name}{unit} {make_keys.shortcut_name(report[0], report[2])}"] if dev else []
        else:
            buttons = {device: buttons_in(device, report) for device, report in sorted(reports.items())}
        panel = code.get("panel")
        return {"lights": lights, "unit": panel.unit if panel else 1,
                "freq": FREQ_NAMES[panel.freq_mode if panel else 0], "buttons": buttons}

    def connect(self):
        client = secrets.token_urlsafe(16)
        with self.lock:
            self.held[client], self.seen[client] = set(), time.monotonic()
        return client

    def act(self, client, actions):
        """Runs actions (actions()) for a client. KeyError for a client that has gone, RuntimeError once the panel
        has stopped."""
        with self.lock:                        # all or nothing against disconnect(): nothing stays held
            if client not in self.held:
                raise KeyError(client)
            self.seen[client] = time.monotonic()
            for action, args in actions:
                if action == "wait":
                    self.live.apart(*args, WAIT_MAX_MS, client)
                    continue
                if action == "turn":
                    self.live.act(action, *args)
                    self.live.mark(client)
                    continue
                name, mine = args[0], self.held[client]
                if not self.elsewhere(client, name):      # a switch another page holds stays as it is
                    self.live.act(action, name)
                self.live.mark(client)
                (mine.add if action == "press" else mine.discard)(name)

    def elsewhere(self, client, name):
        return any(name in held for other, held in self.held.items() if other != client)

    def gone(self, client):
        return time.monotonic() - self.seen[client] > LEASE_S

    def disconnect(self, client):
        """Lets go of what the client holds, but not of what another one holds too"""
        with self.lock:
            del self.seen[client]
            for name in sorted(self.held.pop(client)):
                if not self.elsewhere(client, name):
                    self.live.act("release", name)
            self.live.forget(client)

    def stop(self):
        self.closing.set()
        self.shutdown()
        self.server_close()

    def handle_error(self, request, client_address):
        # a request the page gave up on (a stall of this program): its answer finds the connection closed
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


class Handler(SimpleHTTPRequestHandler):
    timeout = TIMEOUT_S
    # the types of the viewer's files, fixed: left to mimetypes, Windows' registry can name .js text/plain, which a
    # browser refuses as a script under nosniff (end_headers)
    extensions_map = {".html": "text/html", ".js": "text/javascript", ".ttf": "font/ttf", ".txt": "text/plain",
                      ".png": "image/png", ".json": "application/json", ".css": "text/css"}

    def log_request(self, *args):
        pass

    def log_error(self, format, *args):
        # no news: a connection closed after TIMEOUT_S, and a page that has gone (a tablet back from its sleep), which
        # it says itself and then reloads
        if not format.startswith("Request timed out") and not (format.startswith("code %d") and args[:1] == (409,)):
            super().log_error(format, *args)

    def list_directory(self, path):
        """No listing of the viewer's folders: only its files are the page's"""
        self.send_error(404)

    def end_headers(self):
        self.send_header("X-Frame-Options", "DENY")              # no other site frames the page (clickjacking)
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")    # each file is only what its type says
        # a browser asks before it reuses a file. Left to itself it reuses one for a tenth of its age, which is days
        # for the files of a zip (they have the commit's time): an older simulator's page against this program
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def send_head(self):
        # a browser that asks gets the file, never a 304: the copy it has kept can be another simulator's and
        # still be the newer one by its time (an older zip unpacked after a newer one, a zip after a checkout)
        del self.headers["If-Modified-Since"]
        return super().send_head()

    def foreign(self):
        """Sends 403 to a request that does not come from this server's own page. Another site may link to the
        page (a top-level navigation; framing it is refused by end_headers()), but not use the API or load the
        page's files into its own."""
        h = self.headers
        host, origin, path = h.get("Host", ""), h.get("Origin"), urlsplit(self.path).path
        link = h.get("Sec-Fetch-Mode") == "navigate" and h.get("Sec-Fetch-Dest") == "document" \
            and not path.startswith("/sim/")
        if (local(host, self.server.server_address[1]) and origin in (None, f"http://{host}")
                and (link or h.get("Sec-Fetch-Site") not in ("cross-site", "same-site"))):
            return False
        self.send_error(403, explain="open the page by this computer's IP address or localhost, as the simulator "
                                     "prints it")
        return True

    def do_HEAD(self):
        self.do_GET(head=True)

    def do_GET(self, head=False):
        """A GET, or with head the same answer without its body (HEAD)"""
        path = urlsplit(self.path)
        if self.foreign():
            return
        query = parse_qs(path.query, keep_blank_values=True)
        if ((path.path == "/" and not path.query)        # the panel, not the plain 3D view or play.js's
                or (path.path in ("/", "/index.html") and "play" in query and "sim" not in query)):
            self.send_response(302)
            self.send_header("Location", "/?sim")
            self.end_headers()
        elif path.path == "/sim/events":
            self.stream_head()
            if not head:
                self.events()
        elif head:
            super().do_HEAD()
        else:
            super().do_GET()

    def do_POST(self):
        path = urlsplit(self.path)
        if self.foreign():
            return
        if path.path != "/sim/act":
            return self.send_error(404)
        client, length = parse_qs(path.query).get("client", [None])[0], self.headers.get("Content-Length", "0")
        if "Transfer-Encoding" in self.headers:                 # a body this server would not read: not empty
            return self.send_error(411, explain="a Content-Length, not a chunked body")
        if client is None or not length.isdecimal():
            return self.send_error(400, explain="act?client=ID, with a Content-Length")
        if int(length) > BODY_MAX:
            return self.send_error(413)
        try:
            self.server.act(client, actions(self.rfile.read(int(length)).decode(errors="replace")))
        except ValueError as e:
            return self.send_error(400, explain=str(e))
        except KeyError:
            return self.send_error(409, explain="this page has gone: reload it")
        except RuntimeError as e:
            return self.send_error(503, explain=str(e))
        self.send_response(204)
        self.end_headers()

    def event(self, name, data):
        self.wfile.write(f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode())

    def stream_head(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.end_headers()

    def events(self):
        """The event stream, after stream_head()"""
        page, live = self.server, self.server.live
        # the page has gone when its end of the connection has closed (it sends nothing else). A selector, not
        # select.select(), which takes no socket numbered 1024 or more on Linux (a program with many files open)
        hangup = selectors.DefaultSelector()
        client, state, error = page.connect(), None, live.printed[-1] if live.printed else None
        try:
            hangup.register(self.connection, selectors.EVENT_READ)
            self.wfile.write(b"retry: 1000\n\n")
            self.event("hello", {"client": client, "build": page.build, "version": VERSION, "inputs": page.inputs,
                                 "legend": page.legend, "detents": DETENTS, "turn_max": TURN_MAX, "acts_max": ACTS_MAX,
                                 "wait_max": WAIT_MAX_MS, "beat_ms": 1000 * BEAT_S})
            while not page.closing.is_set() and live.thread.is_alive() and not page.gone(client):
                if (new := page.state()) != state:
                    self.event("state", state := new)
                if live.printed and live.printed[-1] is not error:
                    error = live.printed[-1]
                    self.event("fault", {"message": f"{type(error).__name__}: {error}"})
                if hangup.select(POLL_S) and not self.connection.recv(4096):
                    break
        except OSError:                        # the page went while an event was on its way
            pass
        finally:
            hangup.close()
            with contextlib.suppress(RuntimeError):     # the panel has stopped: nothing is held any more
                page.disconnect(client)


def main(argv=None):
    # --family's names
    from mobiflight.families import FAMILIES

    parser = argparse.ArgumentParser(prog="python3 -m sim.page", description=__doc__.split("\n\n")[0])
    parser.add_argument("--port", type=port, default=8000, help="the port to serve on (default 8000)")
    parser.add_argument("--host", default="127.0.0.1",
                        help="the address to serve on (default 127.0.0.1; 0.0.0.0 for a tablet on the network)")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--keyboard", action="store_true", help="the keyboard mode: a keyboard, no joysticks")
    modes.add_argument("--family", choices=FAMILIES, metavar="NAME",
                       help="show what each joystick button does in this profile: " + ", ".join(FAMILIES))
    outputs = parser.add_mutually_exclusive_group()
    outputs.add_argument("--uhid", action="store_true", help="also feed a Linux HID device (sim.uhid)")
    outputs.add_argument("--vjoy", action="store_true", help="also feed vJoy devices 1 and 2 on Windows (sim.vjoy)")
    outputs.add_argument("--sendinput", action="store_true",
                         help="with --keyboard: also type the keys into the window in front on Windows")
    parser.add_argument("--open", action="store_true", help="open the page in the default browser")
    args = parser.parse_args(argv)
    live, out = Live(keyboard=args.keyboard), None
    try:
        if args.uhid or args.vjoy or args.sendinput:
            out = Uhid(live) if args.uhid else VJoy(live) if args.vjoy else SendInput(live)
        page = Page(live, (args.host, args.port), out.send if out else None, args.family)
    except OSError as e:
        if out:
            out.close()
        if e.errno == errno.EADDRINUSE:
            other = args.port + 1 if args.port < PORT_MAX else args.port - 1
            sys.exit(f"sim.page: port {args.port} is in use: close the other simulator window, or add --port {other}")
        if getattr(e, "winerror", None) == WSAEACCES:
            sys.exit(f"sim.page: Windows gives port {args.port} to no one: another program has it to itself, or it "
                     "is in a range that Windows keeps, as for Hyper-V and WSL (netsh interface ipv4 show "
                     "excludedportrange protocol=tcp lists them). Close that program, or add --port with a port "
                     "outside those ranges")
        sys.exit(f"sim.page: {e}")
    on = f" ({out.name}{' on uhid' if args.uhid else ''})" if out else ""
    mode = " in keyboard mode" if args.keyboard else ""
    if args.family:
        mode = f" with the {FAMILIES[args.family].NAME} profile's legend"
    # before code.py starts, whose first lines would land in the middle of these (the socket already listens)
    print(f"The panel{mode}{on}: {page.url} (Ctrl-C ends it)", flush=True)
    if hint := firewall(page.server_address[0]):
        print(hint, flush=True)
    live.start(page.output)
    threading.Thread(target=page.serve_forever, name="page", daemon=True).start()
    if args.open:
        webbrowser.open(page.url)
    try:
        while live.thread.is_alive():
            live.thread.join(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        try:                                   # (a second Ctrl-C while one stops still stops the others)
            page.stop()
        finally:
            try:
                live.stop()                    # raises the live panel's fatal error, with its traceback
            finally:
                if out:                        # after the panel, which sends nothing more
                    out.close()


if __name__ == "__main__":
    main()
