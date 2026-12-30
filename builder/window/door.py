"""The lookups' way through the window: the trade site's own page in it asks, as the user's browser would (WIN1).

The user passes the site's check there and signs in there, or doesn't. Where the check comes back, this shows it to them with
one sentence and stops; it is never answered, avoided or asked again by the program. The client (builder/data/trade.py) keeps
the pace; this only carries a question over and its answer back.
"""

from __future__ import annotations

import time
import urllib.parse
from collections.abc import Callable

from builder.data.trade import TradeError, TradeStopped
from builder.window.link import NoWindow, Window

ENTER = 25.0  # seconds for the trade site's page to load
CHECK_WORDS = "The trade site wants to see that you are a person. Pass its check here, then go back and click the price again."
CHECK = "The trade site shows its check for people. Pass it, then click again."
CHECK_JOB = "The trade site wants to see a person first: open it from Settings, pass its check, then start this again."
SIGN_IN_WORDS = "The trade site answers only when you are signed in. Sign in here, then go back and click the price again."
SIGN_IN = "The trade site answers only when you are signed in. Sign in there, then click again."
SIGN_IN_JOB = "The trade site answers only when you are signed in: open it from Settings and sign in, then start this again."


class Door:
    """`current`: the tool's window, or None when the page is in a browser."""

    def __init__(self, current: Callable[[], Window | None]) -> None:
        self.current = current
        self.page = "/trade2/search/poe2"

    @property
    def there(self) -> bool:
        shell = self.current()
        return bool(shell and shell.alive)

    def enter(self, league: str = "", show: bool = True) -> None:
        """Have the trade site open behind our page; `show`: the user clicked, so a check may be put before them."""
        shell = self._shell()
        if league:
            self.page = f"/trade2/search/poe2/{urllib.parse.quote(league)}"
        if shell.trade["state"] == "open":
            return
        shell.moved.clear()
        shell.tell(do="trade", path=self.page, show=False)
        until = time.monotonic() + ENTER
        while shell.alive and time.monotonic() < until:
            if not shell.moved.wait(min(1.0, until - time.monotonic())):
                continue
            shell.moved.clear()
            if (state := shell.trade["state"]) == "open":
                return
            if state == "check":
                self.check(show, there=True)
            if state in ("failed", "unreachable"):
                break
        raise TradeError("the trade site's page didn't open in the window; look whether the site works in your browser")

    def check(self, show: bool = True, there: bool = False) -> None:
        """Put the site's check before the user (`there`: the view is on it already), and stop."""
        shell = self._shell()
        shell.trade = {"state": "check", "status": 403}
        if show:
            shell.tell(do="trade", words=CHECK_WORDS, path=None if there else self.page, show=True)
        raise TradeStopped(CHECK if show else CHECK_JOB, kind="check")

    def sign_in(self, show: bool = True) -> None:
        """The site refused a visitor who isn't signed in (a 401): put it before the user, and stop."""
        if show:
            self._shell().tell(do="trade", words=SIGN_IN_WORDS, path=None, show=True)
        raise TradeStopped(SIGN_IN if show else SIGN_IN_JOB, kind="sign_in")

    def ask(self, method: str, path: str, body: dict | None) -> tuple[int, dict, str]:
        try:
            answer = self._shell().ask(method, path, body)
        except NoWindow as error:
            raise TradeError(str(error)) from None
        return answer["status"], answer["headers"], answer["body"]

    def _shell(self) -> Window:
        shell = self.current()
        if not (shell and shell.alive):
            raise TradeError("the window is closed")
        return shell
