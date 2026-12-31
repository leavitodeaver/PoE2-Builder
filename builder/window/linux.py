"""The window on Linux: our page and the trade site's view, both in the system's WebKitGTK (builder/window/__init__.py).

Run by the system's own Python (3.10 or newer), whose `gi` and WebKitGTK come from the distribution: setup-linux.sh installs
them, nothing comes from PyPI. The trade site's view is a plain web view with a data folder of its own: no script of ours when a
page loads, no way for the page to reach this program, no header or cookie read here. WebKitGTK keeps cookies on the disk when it
is told in which file; the site's go in that data folder, for this user alone, or the user would have to pass the site's check
at each start (on Windows the browser part does the same by itself).
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import threading
import time
import webbrowser
from pathlib import Path

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1" if "4.1" in gi.Repository.get_default().enumerate_versions("WebKit2") else "4.0")
from gi.repository import Gdk, GLib, Gtk, WebKit2  # noqa: E402

from builder.window import place  # noqa: E402
from builder.window.lookup import (  # noqa: E402
    ANSWER_HEADERS, ASK, CLOSE_WORDS, GROUND, LOOK, ONLY_LOCAL, PASSED, STARTING, TRADE, UNANSWERED, state_of)

ICON = Path(__file__).resolve().parents[1] / "web" / "static" / "icon.png"
STYLE = b"""
.trade-bar { background: #1c1712; color: #e6d3a3; padding: 7px 8px; }
.trade-bar button { background: #1c1712; color: #e6d3a3; border: 1px solid #8a7440; border-radius: 3px; box-shadow: none; text-shadow: none; }
.trade-bar button:hover { background: #2c241a; }
"""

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


def web_view(folder: Path) -> WebKit2.WebView:
    """A web view that keeps what it keeps in this folder."""
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    data = WebKit2.WebsiteDataManager(base_data_directory=str(folder), base_cache_directory=str(folder / "cache"))
    if ONLY_LOCAL:  # (tests: every other address goes to a door on this PC that nobody opens)
        data.set_network_proxy_settings(WebKit2.NetworkProxyMode.CUSTOM, WebKit2.NetworkProxySettings.new("http://127.0.0.1:9", ["127.0.0.1"]))
    context = WebKit2.WebContext.new_with_website_data_manager(data)
    context.get_cookie_manager().set_persistent_storage(str(folder / "cookies.sqlite"), WebKit2.CookiePersistentStorage.SQLITE)
    return WebKit2.WebView.new_with_context(context)


def address_of(decision) -> str:
    return decision.get_navigation_action().get_request().get_uri() or ""


class TradeView:
    """The trade site: a bar with one sentence and the ways out, and the site below it."""

    def __init__(self, stack: Gtk.Stack, home: Path) -> None:
        self.stack = stack
        self.check_shown = self.failed = False
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        bar = Gtk.Box(spacing=14)
        bar.get_style_context().add_class("trade-bar")
        self.words = Gtk.Label(xalign=0, wrap=True)
        back, outside = Gtk.Button(label="Back to PoE2 Builder"), Gtk.Button(label="Open in my browser")
        back.connect("clicked", lambda *_: self.hide())
        outside.connect("clicked", lambda *_: self.outside())
        bar.pack_start(back, False, False, 0)
        bar.pack_start(self.words, True, True, 0)
        bar.pack_end(outside, False, False, 0)
        self.view = web_view(home / "trade-site")
        self.box.pack_start(bar, False, False, 0)
        self.box.pack_start(self.view, True, True, 0)
        self.box.show_all()
        stack.add_named(self.box, "trade")
        self.view.connect("load-changed", self.loaded)
        self.view.connect("load-failed", self.not_loaded)
        self.view.connect("web-process-terminated", lambda *_: say("trade", state="unreachable", status=None))
        self.view.connect("decide-policy", self.decide)

    def decide(self, _, decision, kind) -> bool:
        """A link that wants a new window opens here: there is one view."""
        if kind != WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION:
            return False
        address = address_of(decision)
        decision.ignore()
        self.view.load_uri(address)
        return True

    def not_loaded(self, _, __, ___, error) -> bool:
        # (a load that another one replaced, or a download, isn't a failure)
        self.failed = not (error.matches(WebKit2.network_error_quark(), WebKit2.NetworkError.CANCELLED)
                           or error.matches(WebKit2.policy_error_quark(), WebKit2.PolicyError.FRAME_LOAD_INTERRUPTED_BY_POLICY_CHANGE))
        return False

    def loaded(self, view, event) -> None:
        if event == WebKit2.LoadEvent.STARTED:
            self.failed = False
        if event != WebKit2.LoadEvent.FINISHED:
            return
        page = view.get_main_resource()
        answer = page.get_response() if page else None
        status = answer.get_status_code() if answer else 0
        state = state_of(view.get_uri() or "", status, not self.failed)
        if state == "check":
            self.check_shown = True
        elif state == "open" and self.check_shown:
            self.check_shown = False
            self.words.set_text(PASSED)
        say("trade", state=state, status=status)

    def show(self, words: str) -> None:
        self.words.set_text(words)
        self.stack.set_visible_child(self.box)

    def hide(self) -> None:
        self.stack.set_visible_child_name("page")

    def outside(self) -> None:
        """The page shown, in the user's own browser."""
        address = self.view.get_uri() or ""
        if address.startswith(("https://", "http://")):
            webbrowser.open(address)

    def forget(self) -> None:
        """Everything the site left in this view, a sign-in included; the browser part deletes it."""
        self.view.load_uri("about:blank")
        self.view.get_website_data_manager().clear(WebKit2.WebsiteDataTypes.ALL, 0, None, None)

    def run(self, script: str, then) -> None:
        """Run a script in the page shown; `then` gets its result, None when it failed."""
        new = hasattr(self.view, "evaluate_javascript")  # (WebKitGTK 2.40)

        def done(view, task) -> None:
            try:
                value = view.evaluate_javascript_finish(task) if new else view.run_javascript_finish(task).get_js_value()
                found = json.loads(value.to_json(0) or "null")
            except (GLib.Error, ValueError):
                found = None
            then(found)

        if new:
            self.view.evaluate_javascript(script, -1, None, None, None, done)
        else:
            self.view.run_javascript(script, None, done)


class Shell:
    """What the server may ask of the window: the do_... methods, all run on the window's own thread."""

    def __init__(self, home: Path) -> None:
        self.home, self.place = home, home / "place.json"
        self.trade: TradeView | None = None  # the trade site's view, made when it is first wanted
        self.leaving = self.told = False
        self.unanswered = 0  # the clock that closes the window when the server doesn't answer
        self.box = self.full = None
        self.window = Gtk.Window(title="PoE2 Builder")
        self.window.set_size_request(900, 600)
        shade = Gtk.CssProvider()
        shade.load_from_data(STYLE)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), shade, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.stack = Gtk.Stack()
        self.page = web_view(home / "page")
        ground = Gdk.RGBA()
        ground.parse(GROUND)
        self.page.set_background_color(ground)
        self.page.get_settings().set_javascript_can_access_clipboard(True)  # (the button that copies a build's code)
        self.page.connect("decide-policy", self.decide)
        self.page.connect("load-changed", self.loaded)
        self.stack.add_named(self.page, "page")
        self.window.add(self.stack)
        self.window.connect("configure-event", self.moved)
        self.window.connect("window-state-event", self.changed)
        self.window.connect("delete-event", self.closing)
        self.put()
        self.window.show_all()
        self.page.load_html(STARTING, None)

    def listen(self) -> None:
        """What the server says, line by line; when it ends, so does the window."""
        for line in sys.stdin:
            try:
                said = json.loads(line)
                handle = getattr(self, "do_" + str(said.pop("do", "")), None)
            except (ValueError, AttributeError):
                continue
            if handle:
                GLib.idle_add(self.handled, handle, said)
        GLib.idle_add(self.do_close)

    def handled(self, handle, said: dict) -> bool:
        try:
            handle(**said)
        except Exception as error:
            print(f"{handle.__name__}: {error}", file=sys.stderr)
            if "id" in said:
                say("answer", id=said["id"], error=f"the window couldn't do that ({error})")
        return False  # (once)

    # The window itself -----------------------------------------------------------------------------------------------

    def loaded(self, _, event) -> None:
        if event == WebKit2.LoadEvent.FINISHED and not self.told:
            self.told = True
            say("shown")

    def decide(self, _, decision, kind) -> bool:
        """A link of our page that wants a new window opens in the user's browser."""
        if kind != WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION:
            return False
        address = address_of(decision)
        decision.ignore()
        if address.startswith(("https://", "http://")):
            webbrowser.open(address)
        return True

    def put(self) -> None:
        """Where and as large as it was closed last, whole on a screen that is there now. (Wayland places windows itself.)"""
        last = place.read(self.place)
        screens = Gdk.Display.get_default()
        screen = (screens.get_monitor_at_point(*last["at"][:2]) if last else None) or screens.get_primary_monitor() or screens.get_monitor(0)
        area = screen.get_workarea()
        work = (area.x, area.y, area.x + area.width, area.y + area.height)
        if last:
            box = place.within(last["at"], work)
        else:
            left, top = (work[0] + work[2] - place.WIDE) // 2, (work[1] + work[3] - place.HIGH) // 2
            box = place.within((left, top, left + place.WIDE, top + place.HIGH), work)
        self.window.set_default_size(box[2] - box[0], box[3] - box[1])
        self.window.move(box[0], box[1])
        if last and last["full"]:
            self.window.maximize()
        self.box, self.full = box, bool(last and last["full"])

    def moved(self, *_) -> bool:
        if not self.full:
            (left, top), (wide, high) = self.window.get_position(), self.window.get_size()
            self.box = (left, top, left + wide, top + high)
        return False

    def changed(self, _, event) -> bool:
        self.full = bool(event.new_window_state & Gdk.WindowState.MAXIMIZED)
        return False

    def closing(self, *_) -> bool:
        """The X: the server says first whether a search runs."""
        if not self.unanswered:
            self.unanswered = GLib.timeout_add(int(UNANSWERED * 1000), self.do_close)
            say("closing")
        return True

    def answered(self) -> None:
        if self.unanswered:
            GLib.source_remove(self.unanswered)
            self.unanswered = 0

    def do_question(self) -> None:
        """A search runs: ask, and close only when the user says so. (Not ask.run(): that would hold the window open when the server ends.)"""
        self.answered()
        ask = Gtk.MessageDialog(transient_for=self.window, modal=True, message_type=Gtk.MessageType.QUESTION, text=CLOSE_WORDS)
        ask.set_title("PoE2 Builder")
        ask.add_button("Close anyway", Gtk.ResponseType.OK)
        ask.add_button("Keep it running", Gtk.ResponseType.CANCEL)
        ask.set_default_response(Gtk.ResponseType.CANCEL)

        def said(_, answer) -> None:
            ask.destroy()
            if answer == Gtk.ResponseType.OK:
                self.do_close()

        ask.connect("response", said)
        ask.show()

    def do_close(self) -> bool:
        self.answered()
        if not self.leaving:
            self.leaving = True
            self.place.write_text(json.dumps({"at": list(self.box), "full": self.full}), encoding="utf-8")
            self.window.destroy()
            Gtk.main_quit()
        return False

    def do_page(self, url: str) -> None:
        self.page.load_uri(url)

    def do_front(self) -> None:
        self.window.present()

    # The trade site's view -------------------------------------------------------------------------------------------

    def do_trade(self, words: str = "", path: str | None = None, show: bool = True) -> None:
        """Open a page of the trade site; `show` False: behind our page, to see whether the site lets us in."""
        if self.trade is None:
            self.trade = TradeView(self.stack, self.home)
        if show:
            self.trade.show(words)
            self.window.present()  # (the click may have come from our page in a browser)
        if path:
            self.trade.view.load_uri(TRADE + path)

    def do_home(self) -> None:
        if self.trade:
            self.trade.hide()

    def do_forget(self) -> None:
        """Delete what the site left in its view, a sign-in included."""
        if self.trade:
            self.trade.forget()
        else:
            shutil.rmtree(self.home / "trade-site", ignore_errors=True)
        say("trade", state="closed", status=None)

    def do_ask(self, id: int, method: str, path: str, body: dict | None = None) -> None:
        """One lookup, sent by the page the view shows; asks nothing when that isn't the trade site."""
        if self.trade is None:
            say("answer", id=id, error="the trade site isn't open in the window yet")
            return
        how: dict = {"method": method, "headers": {"Accept": "application/json"}}
        if body is not None:
            how["headers"]["Content-Type"] = "application/json"
            how["body"] = json.dumps(body)
        script = ASK % {"origin": json.dumps(TRADE), "path": json.dumps(path), "how": json.dumps(how),
                        "names": json.dumps(ANSWER_HEADERS), "id": id}
        until = time.monotonic() + 28

        def later(ms: int) -> None:
            GLib.timeout_add(ms, lambda: bool(self.trade.run(LOOK % {"id": id}, looked)))

        def asked(result) -> None:
            if result == "asked":
                later(100)
            else:
                say("answer", id=id, error="the window's second view isn't on the trade site")

        def looked(found) -> None:
            if found:
                say("answer", id=id, **found)
            elif time.monotonic() < until:
                later(60)
            else:
                say("answer", id=id, error="the trade site didn't answer in time")

        self.trade.run(script, asked)


def main() -> None:
    sys.stdout = sys.stderr  # (the pipe to the server carries our own lines, not a library's prints)
    home = Path(os.environ["POE2_WINDOW_DIR"])
    home.mkdir(parents=True, exist_ok=True)
    GLib.set_prgname("poe2-builder")  # (the task bar finds the entry of the applications menu by this name)
    try:
        if not Gtk.init_check(sys.argv)[0]:
            raise RuntimeError("there is no screen to open it on")
        try:
            Gtk.Window.set_default_icon_from_file(str(ICON))
        except GLib.Error as error:  # (a window without its picture is still a window)
            print(f"no icon: {error}", file=sys.stderr)
        shell = Shell(home)
    except Exception as error:
        say("failed", why=f"the window didn't start ({error})")
        raise
    threading.Thread(target=shell.listen, daemon=True).start()
    Gtk.main()
    say("closed")
    sys.stderr.flush()
    os._exit(0)  # (the listening thread still waits for the server's next line)


if __name__ == "__main__":
    main()
