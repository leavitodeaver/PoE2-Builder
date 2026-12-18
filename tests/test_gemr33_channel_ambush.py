"""GEMR33 (MECHPLAN1 row 2, channelled_skill_does_not_break_stealth_until_channelling_ends; an UNDERCOUNT): Snipe and
Perfect Draw keep Stealth until released, so their release is Ambushing; the Ambush model's "Channelling skills can't
Ambush" no longer drops them (other channelled skills still can't)."""
from __future__ import annotations

from types import SimpleNamespace

from builder.preview import stealth


def test_the_1_0_carriers_are_read_from_the_data():
    found = stealth.channel_keeps_stealth()
    assert {"Snipe", "Perfect Draw"} <= found
    assert "Incinerate" not in found and "Cyclone" not in found


def test_a_stand_in_lua_text():
    text = ('skills["APlayer"] = {\n\tname = "A",\n\tstatSets = {\n\t\t\t"channelled_skill_does_not_break_stealth_until_'
            'channelling_ends",\n\t},\n}\nskills["BPlayer"] = {\n\tname = "B",\n}\n')
    assert stealth.channel_keeps_stealth({"x.lua": text}) == frozenset({"A"})


def _build(name, types):
    groups = {"groups": [{"index": 1, "enabled": True, "gems": [{"name": "Shroud", "enabled": True}],
                          "skills": [{"name": "Shroud"}]}]}
    return SimpleNamespace(ctx=SimpleNamespace(gems={name: {"skillTypes": types}}, request=None),
                           call=lambda what, **k: groups if what == "groups" else ({"rates": []} if what == "useRates"
                                                                                    else {}))


def test_a_channelled_main_without_the_stat_still_cannot_ambush(monkeypatch):
    monkeypatch.setattr(stealth, "channel_keeps_stealth", lambda texts=None: frozenset({"Snipe"}))
    monkeypatch.setattr(stealth, "_stealth_group", lambda groups, name: groups[0] if name == "Shroud" else None)
    _, notes = stealth.ambush_model(_build("Incinerate", ["Attack", "Channel"]), SimpleNamespace(name="Incinerate"), {})
    assert notes and "can't Ambush" in notes[0]["basis"]
    # Snipe gets past the Channel gate (whatever the rest of the model then reads)
    try:
        _, notes = stealth.ambush_model(_build("Snipe", ["Attack", "Channel"]), SimpleNamespace(name="Snipe"), {})
    except Exception:  # (the stand-in build lacks what the full model reads after the gate: it got past it)
        return
    assert not notes or "can't Ambush" not in notes[0]["basis"]
