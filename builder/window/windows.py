"""The window on Windows: our page by pywebview, the trade site beside it in a bare WebView2 (builder/window/__init__.py).

Why the trade site doesn't get a pywebview window: pywebview reads every request's and answer's headers, cookies among them, and
puts a script of its own into every page (6.2.1, platforms/edgechromium.py: on_web_resource_request, on_web_resource_response,
inject_pywebview). The trade site's view is a plain WebView2 control from the same Microsoft files: no script of ours when a
page loads, no way for the page to reach this program, and of an answer only the headers named in ANSWER_HEADERS are read.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

# What the tool reads of an answer besides its text: the site's pace and its refusals
ANSWER_HEADERS = ("Retry-After", "Cf-Mitigated", "X-Rate-Limit-Policy", "X-Rate-Limit-Rules",
                  *(f"X-Rate-Limit-{rule}{end}" for rule in ("Ip", "Account", "Client") for end in ("", "-State")))
TRADE = os.environ.get("POE2_TRADE_SITE", "https://www.pathofexile.com")  # (a stand-in's address in tests)
ONLY_LOCAL = os.environ.get("POE2_WINDOW_ONLY_LOCAL") == "1"  # tests: the trade site's view reaches 127.0.0.1 and nothing else
LOCAL_RULE = '--host-resolver-rules="MAP * ~NOTFOUND , EXCLUDE 127.0.0.1"'
GROUND = "#0e0c0a"
STARTING = f"""<!doctype html><meta charset="utf-8"><body style="margin:0;background:{GROUND};color:#c8b48a;
font:18px Georgia,serif;display:grid;place-items:center;height:100vh"><div>PoE2 Builder is starting…</div>"""

ASK = """(() => {
  if (location.origin !== %(origin)s) return "elsewhere";
  const box = (window.__poe2builder ||= {});
  fetch(%(path)s, %(how)s).then(async (r) => {
    const headers = {};
    for (const name of %(names)s) { const v = r.headers.get(name); if (v !== null) headers[name] = v; }
    box[%(id)d] = { status: r.status, headers, body: await r.text() };
  }).catch((e) => { box[%(id)d] = { error: "the trade site couldn't be reached (" + e.message + ")" }; });
  return "asked";
})()"""
LOOK = """(() => { const box = window.__poe2builder; if (!box || !box[%(id)d]) return null;
  const found = box[%(id)d]; delete box[%(id)d]; return found; })()"""

_out = sys.stdout
_out_lock = threading.Lock()


def say(what: str, **more) -> None:
    """One line to the server."""
    with _out_lock:
        try:
            _out.write(json.dumps({"is": what, **more}) + "\n")
            _out.flush()
        except (OSError, ValueError):  # the server is gone
            pass


class TradeView:
    """The trade site inside the window: a bar with one sentence and the way back, and the site below it."""

    def __init__(self, form, home: Path) -> None:
        import System.Windows.Forms as WinForms
        from Microsoft.Web.WebView2.WinForms import CoreWebView2CreationProperties, WebView2
        from System.Drawing import ColorTranslator, Font, Point
        from System.Threading.Tasks import TaskScheduler

        self.ready, self.waiting = False, None
        self.scheduler = TaskScheduler.FromCurrentSynchronizationContext()
        scale = form._scale
        self.panel = WinForms.Panel()
        self.panel.Dock = WinForms.DockStyle.Fill
        self.panel.Visible = False
        bar = WinForms.Panel()
        bar.Dock, bar.Height = WinForms.DockStyle.Top, int(46 * scale)
        bar.BackColor, bar.ForeColor = ColorTranslator.FromHtml("#1c1712"), ColorTranslator.FromHtml("#e6d3a3")
        back = WinForms.Button()
        back.Text, back.AutoSize, back.FlatStyle = "Back to PoE2 Builder", True, WinForms.FlatStyle.Flat
        back.Location = Point(int(10 * scale), int(8 * scale))
        back.Click += lambda *_: self.hide()
        self.words = WinForms.Label()
        self.words.AutoSize, self.words.Location = True, Point(int(190 * scale), int(14 * scale))
        self.words.Font = Font("Segoe UI", 10.0)
        bar.Controls.Add(back)
        bar.Controls.Add(self.words)
        self.view = WebView2()
        props = CoreWebView2CreationProperties()
        props.UserDataFolder = str(home / "trade-site")  # (its own: apart from our page's)
        if ONLY_LOCAL:
            props.AdditionalBrowserArguments = LOCAL_RULE
        self.view.CreationProperties = props
        self.view.Dock = WinForms.DockStyle.Fill
        self.panel.Controls.Add(self.view)
        self.panel.Controls.Add(bar)
        form.Controls.Add(self.panel)
        self.view.CoreWebView2InitializationCompleted += self._begun
        self.view.NavigationCompleted += self._arrived
        self.view.EnsureCoreWebView2Async(None)

    def _begun(self, _, args) -> None:
        if not args.IsSuccess:
            say("trade", state="failed", status=None)
            return
        settings = self.view.CoreWebView2.Settings  # (the browser's own name is left as it is)
        settings.IsWebMessageEnabled = False
        settings.AreHostObjectsAllowed = False
        settings.AreDevToolsEnabled = False
        self.ready = True
        if self.waiting:
            self.view.CoreWebView2.Navigate(self.waiting)
            self.waiting = None

    def _arrived(self, _, args) -> None:
        """A page of the view has loaded: the site itself, its check (403), or another page (a sign-in)."""
        where = urlsplit(str(self.view.Source))
        own = f"{where.scheme}://{where.netloc}" == TRADE
        status = int(args.HttpStatusCode)
        state = ("open" if own and args.IsSuccess and status == 200 else "check" if own and status == 403
                 else "elsewhere" if args.IsSuccess else "unreachable")
        say("trade", state=state, status=status)

    def show(self, words: str, path: str | None) -> None:
        self.words.Text = words
        self.panel.Visible = True
        self.panel.BringToFront()
        if path:
            self.go(TRADE + path)

    def go(self, address: str) -> None:
        if self.ready:
            self.view.CoreWebView2.Navigate(address)
        else:
            self.waiting = address

    def hide(self) -> None:
        self.panel.Visible = False
        self.panel.SendToBack()

    def run(self, script: str, then) -> None:
        """Run a script in the page shown; `then` gets its result, None when it failed."""
        from System import Action, String
        from System.Threading.Tasks import Task

        def done(task) -> None:
            try:
                found = json.loads(task.Result)
            except Exception:
                found = None
            then(found)

        self.view.ExecuteScriptAsync(script).ContinueWith(Action[Task[String]](done), self.scheduler)


class Shell:
    """What the server may ask of the window: the do_... methods."""

    def __init__(self, window, home: Path) -> None:
        self.window, self.home = window, home
        self.trade: TradeView | None = None

    def on_ui(self, work) -> None:
        """Run on the window's own thread."""
        from System import Action

        self.window.native.BeginInvoke(Action(work))

    def listen(self) -> None:
        """What the server says, line by line; when it ends, so does the window."""
        self.window.events.loaded.wait()  # (our starting page: the browser part works)
        self.on_ui(self.menus)
        say("shown")
        for line in sys.stdin:
            try:
                said = json.loads(line)
                handle = getattr(self, "do_" + str(said.pop("do", "")), None)
            except (ValueError, AttributeError):
                continue
            if handle:
                try:
                    handle(**said)
                except Exception as error:
                    print(f"{handle.__name__}: {error}", file=sys.stderr)
                    if "id" in said:
                        say("answer", id=said["id"], error=f"the window couldn't do that ({error})")
        self.window.destroy()

    def menus(self) -> None:
        """Right-click copy and paste on our page (pywebview gives them in its debug mode only)."""
        self.window.native.webview.CoreWebView2.Settings.AreDefaultContextMenusEnabled = True

    def do_page(self, url: str) -> None:
        self.window.load_url(url)

    def do_front(self) -> None:
        self.window.restore()
        self.window.show()

    def do_close(self) -> None:
        self.window.destroy()

    def do_trade(self, words: str = "", path: str | None = None) -> None:
        def work() -> None:
            if self.trade is None:
                self.trade = TradeView(self.window.native, self.home)
            self.trade.show(words, path)
        self.on_ui(work)

    def do_home(self) -> None:
        self.on_ui(lambda: self.trade and self.trade.hide())

    def do_ask(self, id: int, method: str, path: str, body: dict | None = None) -> None:
        """One lookup, sent by the page the view shows; asks nothing when that isn't the trade site."""
        if self.trade is None or not self.trade.ready:
            say("answer", id=id, error="the trade site isn't open in the window yet")
            return
        how: dict = {"method": method, "headers": {"Accept": "application/json"}}
        if body is not None:
            how["headers"]["Content-Type"] = "application/json"
            how["body"] = json.dumps(body)
        script = ASK % {"origin": json.dumps(TRADE), "path": json.dumps(path), "how": json.dumps(how),
                        "names": json.dumps(ANSWER_HEADERS), "id": id}
        until = time.monotonic() + 28

        def asked(result) -> None:
            if result == "asked":
                threading.Timer(0.1, again).start()
            else:
                say("answer", id=id, error="the window's second view isn't on the trade site")

        def again() -> None:
            self.on_ui(lambda: self.trade.run(LOOK % {"id": id}, looked))

        def looked(found) -> None:
            if found:
                say("answer", id=id, **found)
            elif time.monotonic() < until:
                threading.Timer(0.06, again).start()
            else:
                say("answer", id=id, error="the trade site didn't answer in time")

        self.on_ui(lambda: self.trade.run(script, asked))


def main() -> None:
    sys.stdout = sys.stderr  # (the pipe to the server carries our own lines, not a library's prints)
    home = Path(os.environ["POE2_WINDOW_DIR"])
    home.mkdir(parents=True, exist_ok=True)
    try:
        import webview

        if webview.initialize("edgechromium").renderer != "edgechromium":  # (it would take Internet Explorer's old engine)
            raise RuntimeError("Windows' own browser part, Microsoft Edge WebView2, isn't installed")
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
        window = webview.create_window("PoE2 Builder", html=STARTING, width=1480, height=940, min_size=(900, 600),
                                       background_color=GROUND, text_select=True)
        webview.start(Shell(window, home).listen, private_mode=False, storage_path=str(home / "page"))
    except Exception as error:
        say("failed", why=f"the window didn't start ({error})")
        raise
    say("closed")
    os._exit(0)  # (the listening thread still waits for the server's next line and would keep this program alive)


if __name__ == "__main__":
    main()
