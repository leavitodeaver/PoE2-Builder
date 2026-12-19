"""ROLES11 rows 2-3 (the manager 19 Dec ~06:40): the result notes carry no team tags (lane / job names, research ids,
probe ids, "THE USER"); the not-tried charm-charge rows fold into one line and say which of locked / your own /
required keeps the slot. Pure: no PoB."""
from types import SimpleNamespace

from builder.search import charm_feed
from builder.search.gear import OWNED


def test_plain_note_takes_the_team_tags_out():
    p = charm_feed.plain_note
    assert p("not tried (the line 0.1-0.2 a second would need that item changed) (ROLES8)") == \
        "not tried (the line 0.1-0.2 a second would need that item changed)"
    assert p("0 here (a charm regains charges only from kills, RESEARCH129; a mapping request counts its packs) "
             "(ROLES8)") == "0 here (a charm regains charges only from kills; a mapping request counts its packs)"
    assert p("scored by the whole build (a question for THE USER)") == "scored by the whole build (a question for you)"
    assert p("kept (POE2T34245, A67-441) ok") == "kept ok"
    # words that only look like tags stay: a DPS figure, a slot number, a bracketed share
    assert p("Charm 3 (98,881 DPS) up 33% (Lightning Coil, 50%)") == "Charm 3 (98,881 DPS) up 33% (Lightning Coil, 50%)"


def test_role_notes_keep_their_tags_and_the_page_drops_them():
    # (the manager's 19 Dec 10:03 DECISION: the stored notes keep their evidence tags; report.display drops them on show)
    from builder.report.display import for_display
    from builder.search.gems import Gems

    g = SimpleNamespace(charm_feed_rows=None, charm_advice_rows=None, weakness_rows=None, unfed_metas={},
                        role_candidates=lambda: [{"skills": ["Raise Shield"], "checked": ["its types"]}],
                        charge_source_rows=[{"source": "a belt prefix, Amanamu's", "where": "Belt", "kept": False,
                                             "why": "x (RESEARCH129, ROLES8)"}])
    notes = Gems.role_notes(g)
    assert any("ROLES8" in n for n in notes) and any("THE USER" in n for n in notes)
    shown = for_display({"notes": notes})["notes"]
    assert not any("ROLES" in n or "RESEARCH" in n or "THE USER" in n for n in shown)


def test_kept_why_names_which_reason():
    build = SimpleNamespace(locked_slots={"Helmet"})
    own = SimpleNamespace(confidence=OWNED, name="My Belt")
    req = SimpleNamespace(confidence="found", name="Zerphi's Genesis")
    request = SimpleNamespace(require=SimpleNamespace(uniques=["Zerphi's Genesis"]))
    assert charm_feed.kept_why(build, "Helmet", own, request) == "locked"
    assert charm_feed.kept_why(build, "Belt", own, request) == "your own item"
    assert charm_feed.kept_why(build, "Belt", req, request) == "required by your request"
    assert charm_feed.kept_why(build, "Belt", SimpleNamespace(confidence="found", name="x"), request) == ""


def test_the_not_tried_rows_fold_into_one_line():
    rows = [{"source": "an item for Helmet", "where": "Helmet", "kept": False, "not_tried": "no_item", "count": 3,
             "why": "none ..."},
            {"source": "an item for Amulet", "where": "Amulet", "kept": False, "not_tried": "no_item", "count": 21,
             "why": "none ..."},
            {"source": "a belt prefix, Amanamu's", "where": "Belt", "kept": False, "not_tried": "kept",
             "held": "your own item", "why": "your Belt is your own item: not tried"},
            {"source": "a Vaal-mutated Zerphi's Genesis", "where": "Belt", "kept": False, "not_tried": "kept",
             "held": "your own item", "why": "your Belt is your own item: not tried"},
            {"source": "Bounty", "where": "your main skill", "kept": False, "why": "a lone boss: 0 here"}]
    notes = charm_feed.source_notes(rows)
    folded = [n for n in notes if n.startswith("Charm charges not tried:")]
    assert len(folded) == 1
    assert "your Belt is your own item, so 2 line(s) for it weren't tried (a belt prefix, Amanamu's; a Vaal-mutated " \
           "Zerphi's Genesis)" in folded[0]
    assert "no Helmet / Amulet item within your budget carries a charm-charge line (3 / 21 looked at)" in folded[0]
    assert not any("your Belt is your own item: not tried" in n or "none ..." in n for n in notes)
    assert any("a lone boss: 0 here" in n for n in notes)  # (other rows without a try keep their own line)
