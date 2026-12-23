"""SEARCHB50, FRESH1's D96: a note the search wrote about something it repaired, or that nobody asked about, made a build that meets
every requirement read as "not met". The check of the delivered build decides."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from builder.search import verdict

BACK = "required Liminal Coil, Farrul's Rune of the Chase had gone during the search and went back in"
PASSIVE = "a required passive had gone from the tree during the search; it was put back"
SOCKET = "required unique Grand Spectrum is a Jewel, and no passive-tree socket is within 7 points that the request's banned passives leave open"


def row(label, ok):
    return {"label": label, "ok": ok}


def test_what_the_search_repaired_is_only_worth_knowing():
    checks = [row("Required uniques", True), row("Required augments", True), row("Required passives", True)]
    assert verdict.split([BACK, PASSIVE, SOCKET, BACK], checks) == ([], [BACK, PASSIVE, SOCKET])


def test_the_same_lines_are_reasons_while_the_build_misses_the_thing():
    checks = [row("Required uniques", False), row("Required augments", True), row("Required passives", True)]
    assert verdict.split([BACK, PASSIVE, SOCKET], checks) == ([BACK, SOCKET], [PASSIVE])


def test_notes_that_are_no_requirement():
    free = "your pasted Doom Loop (Ring 1) has no market price: counted free"
    used = "Lioneye's Glare is worn on weapon set 2 (Weapon 1 Swap); the build uses Barrage from that set"
    idle = ("Lioneye's Glare is worn on weapon set 2 (Weapon 1 Swap): it adds nothing to this build's damage, because no skill the "
            "build uses is on weapon set 2 (the main skill needs set 1's weapons; the search doesn't plan swap play around it yet)")
    assert verdict.split([free, used, idle], [row("Required uniques", True)]) == ([idle], [free, used])


def test_a_line_no_check_covers_stays_a_reason():
    short = "finalize left the build short of Spirit, which the search's build met; a finalize step outside the step guard did it"
    assert verdict.split([short, SOCKET], [row("Weapon type", True)]) == ([short, SOCKET], [])


def test_every_problem_line_the_search_writes_is_sorted_on_purpose():
    """A new `problems` line in the search has to be looked at here: decided by a check, or a reason by itself."""
    alone = ("past the ", "couldn't be built: ", "finalize left the build short of ", "adds nothing to this build's damage")
    root = Path(verdict.__file__).parent
    said = []
    for file, functions in (("gear.py", {"setup_owned", "setup_unique_picks"}), ("pins.py", {"place", "required_support_problems"}),
                            ("required_items.py", {"no_slot"}),
                            ("inner.py", {"ensure_required_items", "counted_charms", "ensure_picks", "place_required_augment",
                                          "add_required_mechanic", "place_required_jewel", "swap_notes"})):
        for node in ast.walk(ast.parse((root / file).read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef) and node.name in functions:
                for text in ast.walk(node):
                    if isinstance(text, ast.JoinedStr):
                        flat = "".join(v.value if isinstance(v, ast.Constant) else "Xy" for v in text.values)
                        if re.match(r"(required (unique|passive|support|augment|mechanic|Xy) ?|pinned |your |Xy is worn)", flat):
                            said.append(flat)
    assert len(said) >= 18, said
    odd = [s for s in said if not any(re.search(says, s) for says, _ in verdict.DECIDED_BY) and not any(a in s for a in alone)]
    assert not odd, odd
