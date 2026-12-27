"""Real items from the trade site for one build: asking and reading, no calculating (PRICE1, scratch/prices/DESIGN.md).

    ask.py    what each line is worth to the build -> questions a visitor who isn't signed in may ask, and the link that
              opens the fully ranked search in the user's own browser
    read.py   a listing -> what is kept of it: the game's own copy text, price, lines by the site's ids. Never the seller
    store.py  every listing seen, with its time and price (data/trade/seen.sqlite3)
    desk.py   how a search spends its requests: which question next, which ten items to read, is it still there

Every request goes through builder/data/trade.py's TradeClient, whose limits (HOUR_MAX, SEARCH_MAX) are THE USER's. Only on
the user's own action: their search, their click. No login, no cookie. Whoever calculates (builder/search/real_items.py)
hands in `Want`s and gets the kept items back.
"""

import os


def on() -> bool:
    """POE2_REAL_ITEMS=1: a build search asks for real items (off until the proof is in; the manager, 27 Dec 04:30)."""
    return os.environ.get("POE2_REAL_ITEMS", "0").strip() == "1"
