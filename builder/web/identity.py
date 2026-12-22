"""Which PoE2 Builder a running page is: its folder, passive tree and rules.

(UI10, FRESH_AUDIT A5, 21 Dec 2026) "PoE2 Builder (0.5).bat" opened the 1.0 page when that was already running: the launcher
took any PoE2 Builder on the port for its own. The page now says what it is (/api/identity) and the launcher compares.
Light on purpose: the launcher reads it before the page's data loads.
"""

from __future__ import annotations

import os
from pathlib import Path

from builder import rules10


def identity() -> dict:
    """What makes two running pages the same one to a launcher (their environment's settings, not their code's age: the page
    you left open keeps its search)."""
    from builder.data import tree_switch

    return {"app": "PoE2 Builder", "folder": os.path.normcase(str(Path(__file__).resolve().parents[2])),
            "tree": os.environ.get("POE2_TREE_FILE") or tree_switch() or "0.5", "rules": "1.0" if rules10.on() else "0.5"}


def described(who: dict) -> str:
    return f"{who.get('tree')} tree, {who.get('rules')} rules, in {who.get('folder')}"
