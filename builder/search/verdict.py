"""(SEARCHB50, FRESH1's D96) Which of a search's own problem lines say the delivered build misses the request, and which are only
worth knowing.

A search writes every trouble it meets into one list (Search.problems), saved with the build from its set-up on: a required unique
that found no slot yet, a required rune a gear round dropped and the next step put back, a pasted item with no market price. Each
line used to be a reason the result was "not met", also when the finished build has the thing: "required X had gone during the
search and went back in" made a build that meets everything read as infeasible.

So the check of the delivered build decides (request.constraints: it reads the finished build itself). A line about something such
a check covers is a reason while that check fails, and worth knowing once it passes. A line no check covers stays a reason.
"""

from __future__ import annotations

import re

# (what a line starts with or says, the final checks that decide it by the start of their label; () = never a miss by itself)
DECIDED_BY: tuple[tuple[str, tuple[str, ...]], ...] = (
    (r"^your pasted .+ has no market price: counted free$", ()),
    # (the manager, 27 Nov 15:38: a required item worn on weapon set 2 MEETS the requirement; the line that says no skill uses
    # that set is a different one and stays a reason)
    (r" is worn on weapon set 2 \([^)]*\); the build uses .+ from that set$", ()),
    (r"^required .+ had gone during the search and went back in$", ("Required ", "Supports pinned to", "Your slot picks", "Weapon")),
    (r"^a required passive had gone from the tree during the search; it was put back$", ("Required passives",)),
    (r"^required passive ", ("Required passives",)),
    (r"^required support ", ("Required supports",)),
    (r"^pinned support ", ("Supports pinned to",)),
    (r"^required unique ", ("Required uniques", "Required copies", "Weapon")),
    (r"^required augment ", ("Required augments",)),
    (r"^required mechanic ", ("Required mechanics",)),
    (r"^your pick |^your .+ pick for ", ("Your slot picks",)),
    (r"^your .+ (?:needs .+, which this skeleton doesn't have|doesn't fit this skeleton's )", ("Your own items",)),
)
NOT_ITS = {"Weapon": ("Weapon type", "Weapon swap")}  # labels that start alike and check something else


def deciding(line: str, checks: list[dict]) -> list[dict] | None:
    """The final checks that decide `line`; [] when it is never a miss by itself, None when no check covers it."""
    for says, labels in DECIDED_BY:
        if re.search(says, line):
            if not labels:
                return []
            found = [c for c in checks for label in labels
                     if str(c["label"]).startswith(label) and c["label"] not in NOT_ITS.get(label, ())]
            return found or None
    return None


def split(problems: list[str], checks: list[dict]) -> tuple[list[str], list[str]]:
    """(the lines that are reasons the delivered build misses the request, those only worth knowing), each once, in order.
    `checks`: the result's rows about the delivered build (label, ok)."""
    unmet, worth = [], []
    for line in dict.fromkeys(problems):
        by = deciding(line, checks)
        (unmet if by is None or any(c["ok"] is False for c in by) else worth).append(line)
    return unmet, worth
