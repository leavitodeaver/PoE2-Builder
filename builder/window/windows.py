"""The window on Windows: our page by pywebview, the trade site beside it in a bare WebView2 (builder/window/__init__.py).

Why the trade site doesn't get a pywebview window: pywebview reads every request's and answer's headers, cookies among them, and
puts a script of its own into every page (6.2.1, platforms/edgechromium.py: on_web_resource_request, on_web_resource_response,
inject_pywebview). The trade site's view (trade_view.py) is a plain WebView2 control from the same Microsoft files.
"""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import sys
import threading
import time
from pathlib import Path

from builder.window import place
from builder.window.lookup import ANSWER_HEADERS, ASK, LOOK, TRADE

ICON = Path(__file__).resolve().parents[1] / "web" / "static" / "icon.ico"
UNANSWERED = 3.0  # seconds the server has to say whether a search runs before the window closes anyway
GROUND = "#0e0c0a"
STARTING = f"""<!doctype html><meta charset="utf-8"><body style="margin:0;background:{GROUND};color:#c8b48a;
font:18px Georgia,serif;display:grid;place-items:center;height:100vh"><div>PoE2 Builder is starting…</div>"""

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


def keep_running(form) -> bool:
    """The question before a search is lost; "Keep it running" is what Enter, Escape and the X choose."""
    import System.Windows.Forms as WinForms
    from System.Drawing import ColorTranslator, Font, Point, Size

    scale = form._scale
    ask = WinForms.Form()
    ask.Text, ask.ClientSize = "PoE2 Builder", Size(int(440 * scale), int(122 * scale))
    ask.FormBorderStyle, ask.StartPosition = WinForms.FormBorderStyle.FixedDialog, WinForms.FormStartPosition.CenterParent
    ask.MinimizeBox = ask.MaximizeBox = ask.ShowInTaskbar = False
    ask.BackColor, ask.ForeColor = ColorTranslator.FromHtml("#1c1712"), ColorTranslator.FromHtml("#e4dccd")
    ask.Font = Font("Segoe UI", 10.0)
    words = WinForms.Label()
    words.Text = "A search is still running. Closing PoE2 Builder now stops it, and its result is lost."
    words.Location, words.Size = Point(int(18 * scale), int(16 * scale)), Size(int(404 * scale), int(48 * scale))
    ask.Controls.Add(words)
    for text, result, left in (("Keep it running", WinForms.DialogResult.Cancel, 172), ("Close anyway", WinForms.DialogResult.OK, 304)):
        button = WinForms.Button()
        button.Text, button.DialogResult, button.FlatStyle = text, result, WinForms.FlatStyle.Flat
        button.Location, button.Size = Point(int(left * scale), int(76 * scale)), Size(int(120 * scale), int(32 * scale))
        ask.Controls.Add(button)
        if result == WinForms.DialogResult.Cancel:
            ask.AcceptButton = ask.CancelButton = ask.ActiveControl = button
    return ask.ShowDialog(form) != WinForms.DialogResult.OK


class Shell:
    """What the server may ask of the window: the do_... methods."""

    def __init__(self, window, home: Path) -> None:
        self.window, self.home, self.place = window, home, home / "place.json"
        self.trade = None  # the trade site's view, made when it is first wanted
        self.leaving = False  # the window may close
        self.unanswered: threading.Timer | None = None

    def on_ui(self, work) -> None:
        """Run on the window's own thread."""
        from System import Action

        self.window.native.BeginInvoke(Action(work))

    def listen(self) -> None:
        """What the server says, line by line; when it ends, so does the window."""
        self.window.events.shown.wait()  # (made, not seen yet: create_window(hidden=True))
        self.on_ui(self.appear)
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
        self.do_close()

    # The window itself -----------------------------------------------------------------------------------------------

    def appear(self) -> None:
        form = self.window.native
        place.put(form.Handle.ToInt64(), place.read(self.place), form._scale)
        form.Show()
        form.Activate()
        form.FormClosing += self.closing

    def menus(self) -> None:
        """Right-click copy and paste on our page (pywebview gives them in its debug mode only)."""
        self.window.native.webview.CoreWebView2.Settings.AreDefaultContextMenusEnabled = True

    def closing(self, _, args) -> None:
        """The X and every other way to close: the server says first whether a search runs. A PC that shuts down isn't held up."""
        import System.Windows.Forms as WinForms

        if self.leaving or args.CloseReason == WinForms.CloseReason.WindowsShutDown:
            place.keep(self.window.native.Handle.ToInt64(), self.place)
            return
        args.Cancel = True
        if self.unanswered is None:
            self.unanswered = threading.Timer(UNANSWERED, self.do_close)
            self.unanswered.start()
            say("closing")

    def answered(self) -> None:
        if self.unanswered is not None:
            self.unanswered.cancel()
            self.unanswered = None

    def do_question(self) -> None:
        """A search runs: ask, and close only when the user says so."""
        self.answered()

        def work() -> None:
            if not keep_running(self.window.native):
                self.do_close()
        self.on_ui(work)

    def do_close(self) -> None:
        self.answered()
        self.leaving = True
        self.on_ui(lambda: self.window.native.Close())

    def do_page(self, url: str) -> None:
        self.window.load_url(url)

    def do_front(self) -> None:
        self.on_ui(lambda: place.front(self.window.native.Handle.ToInt64()))

    # The trade site's view -------------------------------------------------------------------------------------------

    def do_trade(self, words: str = "", path: str | None = None, show: bool = True) -> None:
        """Open a page of the trade site; `show` False: behind our page, to see whether the site lets us in."""
        def work() -> None:
            from builder.window.trade_view import TradeView

            if self.trade is None:
                self.trade = TradeView(self.window.native, self.home, say)
            if show:
                self.trade.show(words)
            if path:
                self.trade.go(TRADE + path)
        self.on_ui(work)

    def do_home(self) -> None:
        self.on_ui(lambda: self.trade and self.trade.hide())

    def do_forget(self) -> None:
        """Delete what the site left in its view, a sign-in included."""
        def work() -> None:
            if self.trade is not None:
                self.trade.forget()
            else:
                shutil.rmtree(self.home / "trade-site", ignore_errors=True)
            say("trade", state="closed", status=None)
        self.on_ui(work)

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
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PoE2Builder.Window")  # (its own place in the task bar)
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
        window = webview.create_window("PoE2 Builder", html=STARTING, width=place.WIDE, height=place.HIGH, min_size=(900, 600),
                                       hidden=True, background_color=GROUND, text_select=True)
        webview.start(Shell(window, home).listen, private_mode=False, storage_path=str(home / "page"), icon=str(ICON))
    except Exception as error:
        say("failed", why=f"the window didn't start ({error})")
        raise
    say("closed")
    sys.stderr.flush()
    os._exit(0)  # (the listening thread still waits for the server's next line and would keep this program alive)


if __name__ == "__main__":
    main()
