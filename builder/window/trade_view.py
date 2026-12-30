"""The trade site inside the window on Windows: a bar with one sentence and the ways out, and the site below it.

A plain WebView2 control: no script of ours when a page loads, no way for the page to reach this program, no header or cookie read
here. Its data folder is its own; what the site keeps there (a sign-in, the passed check) stays with the browser part.
"""

from __future__ import annotations

import json
import webbrowser
from pathlib import Path

import System.Windows.Forms as WinForms
from Microsoft.Web.WebView2.WinForms import CoreWebView2CreationProperties, WebView2
from System import Action, String
from System.Drawing import ColorTranslator, ContentAlignment, Font
from System.Threading.Tasks import Task, TaskScheduler

from builder.window.lookup import ONLY_LOCAL, state_of

LOCAL_RULE = '--host-resolver-rules="MAP * ~NOTFOUND , EXCLUDE 127.0.0.1"'
PASSED = "The trade site is open. Go back and click the price again."


class TradeView:
    """Made on the window's own thread. `say`: a line to the server."""

    def __init__(self, form, home: Path, say) -> None:
        self.say = say
        self.ready, self.waiting, self.check_shown = False, None, False
        self.scheduler = TaskScheduler.FromCurrentSynchronizationContext()
        scale = form._scale
        self.panel = WinForms.Panel()
        self.panel.Dock, self.panel.Visible = WinForms.DockStyle.Fill, False
        bar = WinForms.Panel()
        bar.Dock, bar.Height = WinForms.DockStyle.Top, int(46 * scale)
        bar.BackColor, bar.ForeColor = ColorTranslator.FromHtml("#1c1712"), ColorTranslator.FromHtml("#e6d3a3")
        bar.Padding = WinForms.Padding(int(8 * scale), int(7 * scale), int(8 * scale), int(7 * scale))
        bar.Font = Font("Segoe UI", 9.75)
        self.words = WinForms.Label()
        self.words.Dock, self.words.TextAlign = WinForms.DockStyle.Fill, ContentAlignment.MiddleLeft
        self.words.Padding = WinForms.Padding(int(14 * scale), 0, int(14 * scale), 0)
        bar.Controls.Add(self.words)
        for text, side, do in (("Back to PoE2 Builder", WinForms.DockStyle.Left, self.hide),
                               ("Open in my browser", WinForms.DockStyle.Right, self.outside)):
            button = WinForms.Button()
            button.Text, button.Dock, button.Width = text, side, int(170 * scale)
            button.FlatStyle = WinForms.FlatStyle.Flat
            button.Click += lambda *_, do=do: do()
            bar.Controls.Add(button)
        self.view = WebView2()
        props = CoreWebView2CreationProperties()
        props.UserDataFolder = str(home / "trade-site")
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
            self.say("trade", state="failed", status=None)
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
        """A page of the view has loaded."""
        status = int(args.HttpStatusCode)
        state = state_of(str(self.view.Source), status, bool(args.IsSuccess))
        if state == "check":
            self.check_shown = True
        elif state == "open" and self.check_shown:
            self.check_shown, self.words.Text = False, PASSED
        self.say("trade", state=state, status=status)

    def show(self, words: str) -> None:
        self.words.Text = words
        self.panel.Visible = True
        self.panel.BringToFront()

    def hide(self) -> None:
        self.panel.Visible = False
        self.panel.SendToBack()

    def go(self, address: str) -> None:
        if self.ready:
            self.view.CoreWebView2.Navigate(address)
        else:
            self.waiting = address

    def outside(self) -> None:
        """The page shown, in the user's own browser."""
        address = str(self.view.Source)
        if address.startswith(("https://", "http://")):
            webbrowser.open(address)

    def forget(self) -> None:
        """Everything the site left in this view, a sign-in included; the browser part deletes it."""
        if self.ready:
            self.view.CoreWebView2.Profile.ClearBrowsingDataAsync()
            self.view.CoreWebView2.Navigate("about:blank")

    def run(self, script: str, then) -> None:
        """Run a script in the page shown; `then` gets its result, None when it failed."""
        def done(task) -> None:
            try:
                found = json.loads(task.Result)
            except Exception:
                found = None
            then(found)

        self.view.ExecuteScriptAsync(script).ContinueWith(Action[Task[String]](done), self.scheduler)
