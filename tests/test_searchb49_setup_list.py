"""SEARCHB49 (POE2T37322): THE USER's own request spent 207 of its 600 s building the list of setups to screen, reading the ledger for the
same few required uniques at every setup of every skill (Context.corrected_raw). Each text is worked out once. No PoB."""
from __future__ import annotations

from builder.request.schema import BuildRequest
from builder.search import context as context_module
from builder.search.context import Context, make_payload


def test_a_uniques_text_is_corrected_once_and_versions_stay_apart(monkeypatch):
    ctx = Context(make_payload(BuildRequest(main_skill="Spark")))
    unique = next(u for u in ctx.data.uniques if u["name"] == "Benevolence")
    asked = []
    real = context_module.unique_ledger_lines
    monkeypatch.setattr(context_module, "unique_ledger_lines", lambda name, raw, *more: asked.append(raw) or real(name, raw, *more))
    first = ctx.corrected_raw("Benevolence", unique["raw"])
    assert ctx.corrected_raw("Benevolence", unique["raw"]) == first and len(asked) == 1
    other = ctx.corrected_raw("Benevolence", unique["raw"] + "\nCorrupted")  # (another copy of the item: its own text)
    assert other != first and "Corrupted" in other.split("\n") and len(asked) == 2
    options = [ctx.unique_option("Benevolence") for _ in range(5)]
    assert all(o == options[0] for o in options) and len(asked) <= 3
    # another search's context (its own request) starts afresh
    Context(make_payload(BuildRequest(main_skill="Spark"))).corrected_raw("Benevolence", unique["raw"])
    assert len(asked) <= 4 and asked[-1] == unique["raw"]


def test_cyclones_setups_hold_only_weapons_it_can_use():
    """AUDIT110 A67-570: 81 of its 135 setups paired a One Hand Sword with a Shield, Focus or Sceptre, where it can't be used."""
    from builder.request.schema import Offhand
    from builder.search import skeletons

    ctx = Context(make_payload(BuildRequest(main_skill="Cyclone")))
    pairs, problems = skeletons.weapon_archetypes(ctx, "Cyclone")
    assert {(w, off) for w, _, off in pairs} == {("Two Hand Sword", None), ("One Hand Sword", "One Hand Sword")} and problems == []
    found, _ = skeletons.enumerate_skeletons(ctx, ["Cyclone"])
    assert found and {(s.weapon, s.offhand) for s in found} <= {(w, off) for w, _, off in pairs} | {("Two Hand Sword", "Shield")}
    gem = ctx.gems["Cyclone"]
    assert skeletons.usable_with(gem, "One Hand Sword", ("One Hand Sword",)) and skeletons.usable_with(gem, "Two Hand Sword", ())
    assert not skeletons.usable_with(gem, "One Hand Sword", ("Shield",)) and not skeletons.usable_with(gem, "One Hand Sword", ())
    assert skeletons.usable_with(gem, "One Hand Sword")  # (nothing said about the off hand)
    # asked for beside a Shield, it says why there is no setup
    shield = Context(make_payload(BuildRequest(main_skill="Cyclone", weapon_type="One Hand Sword", offhand=Offhand.SHIELD)))
    pairs, problems = skeletons.weapon_archetypes(shield, "Cyclone")
    assert pairs == [] and problems == ["Cyclone needs Two Hand Sword or One Hand Sword + One Hand Sword, and no weapon setup the request allows holds that"]


def test_a_skill_without_such_a_rule_keeps_every_pair():
    from builder.preview import weapon_rule
    from builder.search import skeletons

    ctx = Context(make_payload(BuildRequest(main_skill="Spark")))
    assert weapon_rule.rule_of("Spark") == () and len({off for _, _, off in skeletons.weapon_archetypes(ctx, "Spark")[0]}) > 1
