"""MECHBB7 (real PoB): AUDIT70 A67-85, a MAIN Spear of Solaris on its Pulse part: PoB counts 5 pulses a second all
fight with no Duration; lingering_main_model cuts it to the beam's 4 s uptime x the boss's stay."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import bosses, models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_a_main_spear_of_solaris_pulse_takes_its_uptime_and_stay(engine):
    main = "Spear of Solaris"
    payload = make_payload(BuildRequest(main_skill=main, level=90))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle_still()
    build = search.build
    group = build.main_group()
    own = [m for m in search.assumptions.mods if m.get("skill") != main] + models.trigger_rate(main, 0.05)
    build.set_group(index=group["index"], mainActiveSkill=1, statSet=2)  # (the Pulse)
    stats = build.call("setAssumptions", mods=own, fields=["TotalDPS", "Speed", "HitTime", "Duration",
                                                            "AverageDamage"])["stats"]
    sets = build.call("setRates", index=group["index"], active=1).get("sets") or []
    print("PROBE solaris pulse", stats, [s_.get("label") for s_ in sets])
    # (POE2T14459: PoB's Pulse at 5 pulses a second whatever the uses, no Duration)
    assert models.number(stats.get("Duration")) == 0 and stats.get("HitTime") == pytest.approx(0.2)
    assert stats["TotalDPS"] == pytest.approx(5 * stats["AverageDamage"], rel=1e-3)
    boss = {"_boss": bosses.DEFAULT}
    mods, notes = models.lingering_main_model(models.Skill(main, group=group["index"]), {**stats, **boss}, set(), sets)
    stay = bosses.stay_share(boss, 2.0, 4.0)[0]
    assert stay < 1 and mods[0]["value"] == pytest.approx(100 * (0.05 * 4.0 * stay - 1), abs=1e-3)
    assert [n["value"] for n in notes] == ["x0.200", f"x{stay:.3f}"]


def test_a_side_volcanos_presses_pay_their_mana_in_the_cost_cap(engine):
    from builder.request.schema import Choices

    main, side = "Spark", "Volcano"
    payload = make_payload(BuildRequest(main_skill=main, level=90, require=Choices(skills=[side])))
    skeleton = enumerate_skeletons(Context(payload), [main, side])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0, full=True)
    search.setup(quests=False)
    search.resolve()
    search.settle_still()
    build = search.build
    for g in build.groups():
        if any(x.get("name") == side for x in g.get("skills") or []):
            build.set_group(index=g["index"], enabled=True, fullDPS=True)
    search.settle_still()
    search.settle_still()
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    spend, how = search.assumptions.press_mana(next(s for s in found if s.name == main), found)
    presses = models.number((getattr(build, "linger_presses", None) or {}).get(side))
    note = next(n for n in search.assumptions.active if "Mana paid a second" in str(n.get("label")))
    print("PROBE side volcano mana", spend, how, presses, note["value"])
    # (POE2T14461: 73 Mana x 0.125 presses/s = 9.1 off the 17.6 regenerated; the cap reads x0.162 with it)
    # (TRAIN191, for roles-17: d39d3631f, 595a4baad; AUDIT110, real PoB POE2T37347 / 37348) Two things changed. A press
    # costs its 73 Mana up front AND 43 a second while it's channelled (1.24 s), 126.3 in all: 73 alone was an undercharge.
    # And where the Mana runs short the presses MADE are fewer than those ASKED (0.056 against 0.125), so the Mana asked is
    # held against the uses asked, and the presses made are the uses asked x the share the Mana pays
    from builder.search import assumptions as assumptions_mod

    group = next(g for g in build.groups() if any(x.get("name") == side for x in g.get("skills") or []))
    rate = next(r for r in build.call("useRates", indices=[group["index"]])["rates"] if r["name"] == side)
    upfront, a_second = models.number(rate["manaCost"]), models.number(rate[assumptions_mod.SIDE_PER_SECOND["manaCost"]])
    assert upfront == pytest.approx(73.0, rel=0.05) and a_second == pytest.approx(43.0, rel=0.05)
    at = [n for n, _ in build.press_mana_rows].index(side)
    asked_mana, asked_uses = build.press_mana_rows[at][1], build.press_mana_uses[at]
    print("PROBE side volcano asked", asked_mana, asked_uses, build.press_mana_held)
    assert asked_uses > 0 and asked_mana / asked_uses == pytest.approx(upfront + a_second * models.press_action(rate), rel=0.01)
    assert spend == pytest.approx(asked_mana)
    held = models.number(build.press_mana_held.get(side, 1.0))
    assert 0 < held < 1 and presses == pytest.approx(asked_uses * held, rel=0.01)
    assert "presses PoB doesn't charge" in note["basis"]
    # (R104-13: the sprays' reach is PoB's Eruption-set secondary radius, 3 m base, the build's area modifiers in)
    group = next(g for g in build.groups() if any(x.get("name") == side for x in g.get("skills") or []))
    sets = build.call("setRates", index=group["index"], active=1).get("sets") or []
    eruption = next(x for x in sets if x.get("label") == "Eruption")
    reach, base, how = models.volcano_spray_reach(sets, 1.0)
    print("PROBE volcano reach", eruption.get("AreaOfEffectRadiusSecondary"), eruption.get("AreaOfEffectRadius"), reach)
    assert models.number(eruption.get("AreaOfEffectRadiusSecondary")) >= 30 and base == pytest.approx(
        models.number(eruption["AreaOfEffectRadiusSecondary"]) / 10) and "R104-13" in how


def test_a_plague_bearer_main_stores_its_side_skills_poison(engine):
    from builder.request.schema import Choices

    main, side = "Plague Bearer", "Poisonburst Arrow"
    payload = make_payload(BuildRequest(main_skill=main, level=90, require=Choices(skills=[side])))
    skeleton = enumerate_skeletons(Context(payload), [main, side])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0, full=True)
    search.setup(quests=False)
    search.resolve()
    search.settle_still()
    build = search.build
    for g in build.groups():
        if any(x.get("name") == side for x in g.get("skills") or []):
            build.set_group(index=g["index"], enabled=True, fullDPS=True)
    search.settle_still()
    search.settle_still()
    best, total, how = search.assumptions.plague_other_poison()
    note = next(n for n in search.assumptions.active if "Plague Bearer's nova" in str(n.get("label")))
    added = [m for m in search.assumptions.mods if m.get("kind") == "Derived" and "Plague" in str(m.get("name"))]
    print("PROBE plague main", best, total, how, note["value"], added)
    # (POE2T14466: Poisonburst Arrow's Poison Burst set 61.1 x its 0.412 press scale = 25.2 stored from; before, 0)
    assert best > 0 and "Poison Burst" in how and "nothing stored" not in note["value"]
    assert "Plague Bearer" not in how and total == pytest.approx(best)  # (its nova's Poisons not stored, R105-1)
    assert added and "fixed" in added[0]["args"] and added[0]["value"] > 0


@pytest.mark.parametrize("side", ["Frost Wall", "Orb of Storms"])
def test_a_pressed_side_spells_mana_reaches_the_cost_cap(engine, side):
    """(MECHD33; the manager 10 Dec 06:33 / 06:52, AUDIT71 via MECHBB7: before, only a side Volcano's and Death From
    Above's Mana reached the cap) a Spark main with a costly side spell: press_mana charges the side group's useRates
    manaCost x its uses a second (the ledger's granted presses, else skill_use_rate), and the cap's basis names it."""
    from builder.request.schema import Choices
    from builder.search import assumptions as assumptions_mod, conditions

    main = "Spark"
    payload = make_payload(BuildRequest(main_skill=main, level=90, require=Choices(skills=[side])))
    skeletons = enumerate_skeletons(Context(payload), [main, side])
    if not skeletons or not skeletons[0]:
        pytest.skip(f"no skeleton places {side} beside {main}")
    search = Search(engine, None, payload, skeletons[0][0].as_dict(), 0, full=True)
    search.setup(quests=False)
    search.resolve()
    search.settle_still()
    build = search.build
    group = next((g for g in build.groups() if any(x.get("name") == side for x in g.get("skills") or [])), None)
    assert group is not None
    build.set_group(index=group["index"], enabled=True, fullDPS=True)
    search.settle_still()
    search.settle_still()
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    spend, how = search.assumptions.press_mana(next(s for s in found if s.name == main), found)
    row = next(iter(r for r in build.call("useRates", indices=[group["index"]])["rates"] if r.get("name") == side), {})
    granted = ((getattr(build, "player_time_shares", None) or {}).get("uses") or {}).get(
        models.press_uses_key(group["index"], side))
    uses = models.number(granted) if granted is not None else conditions.skill_use_rate(
        row, models.press_choices(build))[0]
    note = next((n for n in search.assumptions.active if n.get("label") == models.MANA_CAP_LABEL), None)
    print(f"PROBE {side}: manaCost {row.get('manaCost')} x {uses:.4f}/s (granted {granted}); press_mana {spend:.2f} "
          f"({how}); cap {note and note.get('value')}")
    cost = models.number(row.get("manaCost"))
    if cost <= 0 or uses <= 0:
        pytest.skip(f"{side} costs {cost} Mana at {uses} uses/s here: nothing to charge")
    assert side in how and spend >= cost * uses * 0.999
    if note is not None:
        assert "presses PoB doesn't charge" in note["basis"] and side in note["basis"]


def test_kelaris_beetle_command_is_pressed_and_charged(engine):
    """(MECHD33; AUDIT72 A67-92) a Spark main with a side Kelari's Malediction: the beetles' Command presses go on
    build.item_presses at kelari_command_presses' rate and press_mana charges their Mana (COMMAND_MANA)."""
    from builder.request.schema import Choices

    main, side = "Spark", models.KELARI
    payload = make_payload(BuildRequest(main_skill=main, level=90, require=Choices(skills=[side])))
    skeletons = enumerate_skeletons(Context(payload), [main, side])
    if not skeletons or not skeletons[0]:
        pytest.skip(f"no skeleton places {side} beside {main}")
    search = Search(engine, None, payload, skeletons[0][0].as_dict(), 0, full=True)
    search.setup(quests=False)
    search.resolve()
    search.settle_still()
    build = search.build
    if not any(x.get("name") == side for g in build.groups() for x in g.get("gems") or []):
        build.set_group(gems=[{"name": side, "level": 20}], fullDPS=True)  # (the skeleton may leave it out)
    search.settle_still()
    search.settle_still()
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    beetle = next((s for s in found if s.name == side), None)
    assert beetle is not None
    stats = build.stats or {}
    rate, play = models.kelari_command_presses(beetle, {**stats, "_skills": found})
    recorded = (getattr(build, models.ITEM_PRESSES, None) or {}).get(f"Command: {side}")
    spend, how = search.assumptions.press_mana(next(s for s in found if s.name == main), found)
    print(f"PROBE kelari: rate {rate:.4f} ({play}); recorded {recorded}; press_mana {spend:.2f} ({how})")
    if rate <= 0:
        assert recorded is None
        pytest.skip("no corpse source here: no beetle presses (0, the no-source rule)")
    assert recorded is not None and recorded[0] == pytest.approx(rate, rel=0.05)
    assert side in how and spend >= models.command_mana(side, beetle.level) * recorded[0] * 0.999
