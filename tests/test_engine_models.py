"""Custom models through a real engine (PoB alone vs PoB with the model). Boots one PoB engine for
the module (a few seconds) and needs the game-data dump."""

from __future__ import annotations

import faulthandler
from dataclasses import replace

import pytest

from builder import clock
from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search import gems as gems_module
from builder.search import models
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

FIELDS = ["CombinedDPS", "PhysicalMinBase", "PhysicalDamageReduction", "Armour"]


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


def iron_ward(engine, forbid: list[str]) -> Search:
    payload = make_payload(BuildRequest(main_skill="Iron Ward", ascendancies=["Titan"], forbid_ledger_entries=forbid))
    skeleton = enumerate_skeletons(Context(payload), ["Iron Ward"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def test_iron_ward_nova_deals_its_store_and_armour_speeds_it_up(engine):
    off = iron_ward(engine, ["iron-ward-store"]).build
    assert off.call("stats", fields=FIELDS)["CombinedDPS"] == 0  # PoB alone: the nova has no base damage
    search = iron_ward(engine, [])
    build = search.build
    stats = build.call("stats", fields=FIELDS)
    assert stats["PhysicalMinBase"] == 22886 and stats["CombinedDPS"] > 0  # the gem's level 20 store
    assert build.main_group()["mainActiveSkill"] == 2  # the nova, not the buff
    ctx = build.ctx
    base = next(b for b in ctx.data.bases if b["type"] == "Body Armour" and not b.get("hidden")
                and (b.get("armour") or {}).get("Armour") and not (b.get("armour") or {}).get("Evasion")
                and not (b.get("armour") or {}).get("EnergyShield") and not b["name"].startswith("Runeforged"))
    plate = f"Rarity: Rare\nTest Plate\n{base['name']}\nItem Level: 82\nImplicits: 0\n+1500 to Armour"
    (_, what_if), = build.item_deltas([{"slot": "Body Armour", "raw": plate}])
    assert what_if["CombinedDPS"] > 2 * stats["CombinedDPS"]  # the what-if sees the faster store
    build.call("equip", slot="Body Armour", raw=plate, fields=[])
    search.resolve()
    after = build.call("stats", fields=FIELDS)
    assert after["PhysicalDamageReduction"] > stats["PhysicalDamageReduction"]
    assert after["CombinedDPS"] > 2 * stats["CombinedDPS"]


# (MECHD24; the manager's 06:52 ruling) A skill you use yourself is now scored at the share of its casts its pools pay
# (Assumptions.mana_cap; before, only triggered skills). The tests of OTHER mechanics on bare builds mean "a build that
# pays": this gives them the Mana, from a test amulet's regeneration line (its named source), so they test what they meant.
PAY_AMULET = chr(10).join(["Rarity: Rare", "Test Mana Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0",
                           "Regenerate 5000 Mana per second"])


def pay_mana(search) -> None:
    """The regeneration line added to the amulet `search`'s build wears (PAY_AMULET when none), then resolved, so its
    casts are paid (the cost cut is off) and nothing else about the build moves."""
    worn = (getattr(search.build, "equipped", None) or {}).get("Amulet")
    raw = getattr(worn, "raw", None)
    raw = (raw.rstrip() + chr(10) + "Regenerate 5000 Mana per second") if raw else PAY_AMULET
    search.build.call("equip", slot="Amulet", raw=raw, fields=[])
    from dataclasses import replace as _replace

    from builder.search.context import ItemOption
    # (the search's own record too, as the Uhtred's Chalice test does, so a resolve that re-applies gear keeps it)
    search.build.equipped["Amulet"] = (_replace(worn, raw=raw) if raw is not PAY_AMULET and worn is not None else
                                       ItemOption("Test Mana Amulet", "Gold Amulet", "Amulet", None, raw, False, None,
                                                  "found", 82))
    search.build.refresh()  # (resolve alone keeps the committed stats when nothing it tracks moved: POE2T16830)
    search.resolve()


def spark_with(engine, forbid: list[str]) -> Search:
    from builder.request.schema import Choices

    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"],
                                        require=Choices(skills=["Mana Tempest"]), forbid_ledger_entries=forbid))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def test_mana_tempest_gem_stat_reaches_pob(engine):
    """PoB never reads Mana Tempest's gain-as-Lightning stat; the gem_stat entry gives it to spells, at the uptime the build's
    own Mana allows (the bare skeleton can't even pay for its spell: 0%, and the guide says why)."""
    search = spark_with(engine, [])
    build = search.build
    bare = build.call("stats", fields=FIELDS)["CombinedDPS"]
    note = next(n for n in search.assumptions.active if n.get("entry") == "gem-mana-tempest-lightning")
    assert note["value"].startswith("not counted") and "regenerated" in note["basis"]
    amulet = "\n".join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0", "+1000 to maximum Mana",
                        "Regenerate 400 Mana per second"])
    build.call("equip", slot="Amulet", raw=amulet, fields=[])
    search.resolve()
    rich = build.call("stats", fields=FIELDS)["CombinedDPS"]
    note = next(n for n in search.assumptions.active if n.get("entry") == "gem-mana-tempest-lightning")
    assert "uptime 100%" in note["basis"] and rich > 1.5 * bare


def test_a_builds_coverage_blind_spots(engine):
    """What finalize_task adds to a result's not-modeled list, on a real build: the calls it makes, and gem stats PoB never reads."""
    from builder.ledger.coverage import build_blind_spots
    from builder.ledger.parse_audit import GATED_FIELDS

    search = spark_with(engine, [])
    build = search.build
    groups = build.groups()
    found = build_blind_spots(build.call("sourceLines")["lines"], [g["name"] for group in groups for g in group["gems"] if g.get("name")],
                              config_on=set(search.conditions.active), stats=build.call("stats", fields=GATED_FIELDS))
    assert isinstance(found, list) and all({"source", "line", "kind", "reason"} <= set(b) for b in found)
    assert not any(b["source"] == "gem: Mana Tempest" for b in found)  # its unread stat is counted by a gem_stat entry


def test_flasks_do_not_recover_life_blocks_life_flask_recovery(engine):
    """PoB ignores "Flasks do not recover Life" (Sanguine Tides, UniqueLifeFlaskNoRecovery1); the bridge flags it, so the
    sustain floor's Life flask share is 0 (an overcount before: a Blood Mage passed its Life floor on flasks)."""
    from builder.search.flasks import Charges

    build = spark_with(engine, []).build
    assert Charges.from_bridge(build.call("chargeGain")).life_flask_blocked is False
    amulet = "\n".join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0", "Flasks do not recover Life"])
    build.call("equip", slot="Amulet", raw=amulet, fields=[])
    assert Charges.from_bridge(build.call("chargeGain")).life_flask_blocked is True


def test_a_switched_off_charm_gives_the_models_no_lines(engine):
    """MECHC4 (COVD5): a flask or charm slot switched off (under flasks.ACTIVE_UPTIME) gives no lines to sourceLines;
    before, The Fall of the Axe's "Grants Onslaught during effect" reached the Onslaught model from a switched-off charm
    and counted full-time. chargeGain also carries what fills and drains Life and Mana (flasks.full_pool_cap)."""
    from builder.search.flasks import Charges

    build = spark_with(engine, []).build
    charm = chr(10).join(["Rarity: Magic", "Thawing Charm", "Item Level: 82", "Implicits: 0", "Grants Onslaught during effect"])
    texts = lambda: [line["text"] for line in build.call("sourceLines")["lines"] if line["source"] == "item:Charm 1"]
    build.call("equip", slot="Charm 1", raw=charm, active=True, fields=[])
    assert "Grants Onslaught during effect" in texts()
    build.call("equip", slot="Charm 1", raw=charm, active=False, fields=[])
    assert texts() == []
    gain = Charges.from_bridge(build.call("chargeGain"))
    assert gain.taken_hit > 0 and gain.mana_cost > 0 and gain.life_effect_kept is False
    # (MECHC17) and the Ailment Threshold and avoidance the boss's ailment rates read (charms "Used when you become ...")
    data = build.call("chargeGain")
    assert data["ailmentThreshold"] > 0 and set(data["ailmentAvoid"]) == {"Ignite", "Shock", "Freeze", "Bleed", "Poison", "Chill"}
    rates = {a: r for a, r, _ in gain.ailments}
    # (MECHC18) plus a "Slow" row where the boss has a Cold hit or a Slow skill (boss_hits.slow_rate)
    assert set(rates) - {"Slow"} == {"Ignite", "Shock", "Freeze", "Bleed", "Poison"} and rates["Poison"] == 0.0
    # (MECHC19, AUDIT29 A29-1) on the default worst case each is the lowest real boss's: the Arbiter of Divinity deals no Fire
    hows = {a: h for a, _, h in gain.ailments}
    assert rates["Ignite"] == 0.0 and "lowest real boss" in hows["Ignite"] and rates.get("Slow", 0.0) >= 0.0


def test_meta_round_keeps_no_group_whose_spell_never_fires(engine):
    """A bare Boneshatter crits too rarely to feed Cast on Critical: every trial is turned down (no trigger once per 30 s),
    so nothing PoB counts of the spell besides its damage (a buff at full) can make the group pay. Cast on Dodge, which
    any build feeds (dodge rolls), is banned here to keep the test on Cast on Critical."""
    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"],
                                        forbid={"skills": ["Cast on Dodge"]}))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    before = [[g["name"] for g in group["gems"]] for group in search.build.groups()]
    tried = []
    trial = search.gems.trial_meta
    search.gems.trial_meta = lambda gems: tried.append(trial(gems)) or tried[-1]
    assert search.gems.meta_round(clock.now() + 60) is False
    assert tried and all(score is None for score in tried)  # Cast on Critical was screened in and tried for real
    assert [[g["name"] for g in group["gems"]] for group in search.build.groups()] == before


def test_meta_round_ranks_energy_at_the_builds_own_boss_power(engine, monkeypatch):
    """(SEARCH18; MECH67's note) the meta round's Energy ranking read a flat 20 Power: with the build's "Enemies in your
    Presence count as having double Power" line it reads boss_power's doubled Power, as Assumptions.models does."""
    from builder.search import models

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    powers = []
    gain = models.energy_gain
    monkeypatch.setattr(models, "energy_gain", lambda meta, stats, *a: powers.append(models.power_of(stats)) or gain(meta, stats, *a))
    search.gems.trial_meta = lambda gems: None  # (only the ranking is under test)
    search.gems.meta_round(clock.now() + 60)
    assert powers and set(powers) == {float(models.BOSS_POWER)}  # (no Power line: 20)
    call = search.build.call

    def with_line(name, **kw):
        out = call(name, **kw)
        if name == "sourceLines":
            out = {**out, "lines": [*out["lines"], {"text": "Enemies in your Presence count as having double Power"}]}
        if name == "getConfig":  # (the boss 1 m away: inside any Presence)
            out = {**out, "input": {**out["input"], "enemyDistance": 10}}
        return out
    monkeypatch.setattr(search.build, "call", with_line)
    powers.clear()
    search.gems.meta_round(clock.now() + 60)
    assert powers and set(powers) == {2.0 * models.BOSS_POWER}


def test_a_build_that_counts_on_cast_on_dodge_loses_its_rolling_time(engine):
    """The user, 7 Nov: a build whose damage counts on Cast on Dodge loses the time its rolls take (0.75 s per roll, one
    per 2 s: 37.5%) from its main skill; PoB applies the line to that skill's speed."""
    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build

    def red_flash() -> float:
        """The red-flash row's Speed factor (1.0 with no row)."""
        import re

        row = next((n for n in search.assumptions.active
                    if n["label"].startswith("Time spent moving out of the boss's red-flash")), None)
        found = re.search(r"Speed x([\d.]+)", str(row and row.get("value")))
        return float(found.group(1)) if found else 1.0

    before, flash_before = build.call("stats", fields=["Speed"])["Speed"], red_flash()
    build.set_group(gems=[{"name": "Cast on Dodge", "level": 20, "quality": 0},
                          {"name": "Fireball", "level": 20, "quality": 0}], label="meta", fullDPS=True)
    search.resolve()
    after, flash_after = build.call("stats", fields=["Speed"])["Speed"], red_flash()
    # (TRAIN176G, the manager 06:58) MODEL15 ed4ec1436: the rolls also carry the build out of the boss's red flashes,
    # so the red-flash cut the bare build pays (x0.865 here) is not paid twice: the 37.5% is measured against the
    # Speed without that cut. This bare build rolls more often than it has red flashes to dodge: none left to pay.
    assert flash_before < 1.0 and flash_after == pytest.approx(1.0), (flash_before, flash_after)
    assert after == pytest.approx(before / flash_before * flash_after * 0.625, rel=0.02)
    assert any("Time spent dodge rolling" in n["label"] for n in search.assumptions.active)


def test_a_triggered_summon_counts_the_minions_alive_not_one_casting_nonstop(engine):
    """MECH15: Wardbound Minions in Cast on Dodge (2b75b's Absent Amulet) summons a Temporary caster per use, 15 s and at
    most 6 casts each; PoB counts one caster casting nonstop. The model counts the trigger rate times each one's life."""
    from builder.search import models

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.set_group(gems=[{"name": "Cast on Dodge", "level": 20, "quality": 0},
                          {"name": "Wardbound Minions", "level": 20, "quality": 0}], label="meta", fullDPS=True)
    skill = next(models.Skill.of(s) for s in build.call("activeSkills")["skills"] if s["name"] == "Wardbound Minions")
    assert skill.minion["duration"] == pytest.approx(15.0) and skill.minion["maxCasts"] == 6
    assert skill.minion["castTime"] == 1 and skill.minion["limit"] >= 1
    count, basis = models.minion_count(skill, 0.1)
    assert count == pytest.approx(0.1 * 6 / skill.minion["speed"]) and "6 casts" in basis
    search.resolve()
    alive = lambda: next(n for n in search.assumptions.active if "minions alive on average" in n["label"])["value"]  # noqa: E731
    assert alive() == 0  # (each use costs 59 Runic Ward and this build has none: never used, so none alive)
    ward = "\n".join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0", "+300 to maximum Runic Ward"])
    build.call("equip", slot="Amulet", raw=ward, fields=[])
    build.refresh()
    search.resolve()
    search.resolve()  # (the Ward's income is read a round behind)
    # one roll per 2 s pays for a use every 12 s, each minion lives 6 s: half a minion, up to three times that by the Ward that is left over
    assert 0 < alive() <= 1.51


def test_pob_gives_every_input_of_the_recovery_report(engine):
    """Recovery against a boss reads PoB's outputs by name: on a real build the boss's hits land and the build regenerates."""
    from builder.search.objective import RECOVERY_INPUTS, boss_recovery

    search = spark_with(engine, [])
    build = search.build
    amulet = "\n".join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0",
                        "Regenerate 100 Life per second"])
    build.call("equip", slot="Amulet", raw=amulet, fields=[])
    stats = build.call("stats", fields=RECOVERY_INPUTS)
    r = boss_recovery(stats)
    assert r["incoming"] > 0 and r["parts"]["Life"] >= 100 * 0.99


def test_supports_round_fills_the_meta_group(engine):
    """Slice 2 of the meta plan: the supports sweep runs on the meta group too. Its candidates are PoB's for the group (they
    support the triggered spell), it keeps the levels the meta gem and spell were set at, and the main group is untouched."""
    from builder.search.gems import META_LABEL

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build, gems = search.build, search.gems
    build.objective.base_full = True
    main_before = [[g["name"] for g in group["gems"]] for group in build.groups() if group["main"]]
    build.set_group(gems=[{"name": "Cast on Dodge", "level": 12, "quality": 0}, {"name": "Fireball", "level": 9, "quality": 0}],
                    label=META_LABEL, fullDPS=True)
    search.resolve()
    # (MECHD22) the round's baseline is read at rest, as the search's own steps leave it: one resolve after a new group
    # isn't (the player-time ledger reads the time lines a round behind: with MECHD20's melee catch-up beside Cast on
    # Dodge's rolls, Boneshatter has two, so the ledger's sum starts a round late and every trial met a stale baseline,
    # POE2T16804; settled, the round keeps a support with the catch-up on and off, POE2T16805)
    search.settle_still()
    group = gems.supports_group(build.groups(), meta=True)
    candidates = set(gems.candidates(group["index"], build.groups()))
    assert candidates and gems.meta_shortlist is None
    gems.supports_round(full_sweep=True, meta=True)
    assert gems.meta_shortlist and set(gems.meta_shortlist) <= candidates
    group = gems.supports_group(build.groups(), meta=True)
    actives = {g["name"]: g["level"] for g in group["gems"] if not g["support"]}
    assert actives == {"Cast on Dodge": 12, "Fireball": 9}
    assert all(g["name"] in candidates for g in group["gems"] if g["support"])
    assert [[g["name"] for g in group["gems"]] for group in build.groups() if group["main"]] == main_before


def test_meta_spell_round_keeps_a_second_spell_only_if_it_pays(engine):
    """Slice 3: meta_spell_round tries a second spell for real (the Energy model halves the first's rate) and keeps it only
    if the build scores better; either way the group's first spell and levels stay, and the socket cap holds."""
    from builder.search.context import SUPPORT_SLOTS
    from builder.search.gems import META_LABEL

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    pay_mana(search)  # (MECHD24)
    build, gems = search.build, search.gems
    build.objective.base_full = True
    build.set_group(gems=[{"name": "Cast on Dodge", "level": 12, "quality": 0}, {"name": "Fireball", "level": 9, "quality": 0}],
                    label=META_LABEL, fullDPS=True)
    search.resolve()
    before = build.score
    tried = []
    trial = gems.trial_meta_spell
    gems.trial_meta_spell = lambda *a: tried.append(trial(*a)) or tried[-1]
    kept = gems.meta_spell_round(clock.now() + 120)
    assert tried  # spells were tried for real
    group = gems.supports_group(build.groups(), meta=True)
    actives = [(g["name"], g["level"]) for g in group["gems"] if not g["support"]]
    assert actives[:2] == [("Cast on Dodge", 12), ("Fireball", 9)] and len(group["gems"]) - 1 <= SUPPORT_SLOTS
    assert (len(actives) == 3) == kept and (build.score > before) == kept


def test_invocations_are_offered_only_while_the_button_cap_has_room(engine):
    """Slice 4: an Invocation is a button. With Boneshatter alone and a cap of 1, Elemental and Barrier Invocation are left
    out with the reason; with a cap of 2 they are meta candidates, and adding one counts as a button."""
    from builder.search.gems import META_LABEL

    def search_with(cap: int) -> Search:
        payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"], max_buttons=cap))
        skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
        search = Search(engine, None, payload, skeleton.as_dict(), 0)
        search.setup(quests=False)
        return search

    full = search_with(1)
    assert full.gems.buttons() == ["Boneshatter"]
    candidates = full.gems.meta_candidates()
    assert "Elemental Invocation" not in candidates and "Barrier Invocation" not in candidates
    assert "buttons are all taken" in full.gems.left_out["Elemental Invocation"]
    assert "Cast on Critical" in candidates  # a meta that triggers by itself is no button

    room = search_with(2)
    candidates = room.gems.meta_candidates()
    assert {"Elemental Invocation", "Barrier Invocation"} <= set(candidates)
    assert "Elemental Invocation" not in room.gems.left_out
    room.build.set_group(gems=[{"name": "Elemental Invocation"}, {"name": "Fireball"}], label=META_LABEL, fullDPS=True)
    assert room.gems.buttons() == ["Boneshatter", "Elemental Invocation"]


def test_a_spell_totem_without_charges_deals_nothing(engine):
    """Slice 5: PoB counts one Spell Totem casting the spell at 25% less cast speed whatever charges the build makes. With
    no charges made, no totem goes up: the model takes its damage away, and the totem round doesn't propose it."""
    payload = make_payload(BuildRequest(main_skill="Fireball", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    assert build.call("stats", fields=["FullDPS"])["FullDPS"] > 0
    assert not search.gems.totem_round(float("inf"))
    assert "Spell Totem" in search.gems.left_out
    main = build.main_group()
    old = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in main["gems"]]
    build.set_group(index=main["index"], gems=[{"name": "Spell Totem", "level": 20, "quality": 0}, *old])
    search.resolve()
    # (MECHC39) the spell the totem casts as the main skill: with the boss's Freeze, Spell Totem's own active no longer
    # fails the Mana sustain floor and ties at 0 DPS, and the tie-break may pick it (POE2T3723); from there Full DPS
    # counts the totem's Fireball with no charge check (routed to MECH-B)
    build.set_group(index=main["index"], mainActiveSkill=2)
    search.settle()
    assert build.call("stats", fields=["FullDPS"])["FullDPS"] == pytest.approx(0, abs=1e-6)
    assert any(n["label"].startswith("Spell Totems up") and n["value"] == 0 for n in search.assumptions.active)
    assert search.gems.buttons() == ["Spell Totem"]  # you press the totem, not the spell it casts


def test_a_spell_totem_as_the_main_active_still_needs_charges(engine):
    """MECHB39 (an OVERCOUNT MECHC39 found, REAL POE2T3715): with Spell Totem's own active as the group's main skill,
    Full DPS counted the totem's Fireball (103) with no charge check; totem_model now reads the socketed spell."""
    payload = make_payload(BuildRequest(main_skill="Fireball", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    main = build.main_group()
    old = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in main["gems"]]
    build.set_group(index=main["index"], gems=[{"name": "Spell Totem", "level": 20, "quality": 0}, *old],
                    mainActiveSkill=1)
    search.settle()  # (not resolve(): it would choose the main active again, and Fireball outscores the totem here)
    group = build.main_group()
    assert group["skills"][group["mainActiveSkill"] - 1]["name"] == "Spell Totem"
    assert build.call("stats", fields=["FullDPS"])["FullDPS"] == pytest.approx(0, abs=1e-6)
    assert any(n["label"] == "Spell Totems up on average (Fireball)" and n["value"] == 0 for n in search.assumptions.active)


def test_tawhoa_vengeance_deals_its_share_of_totem_life_at_the_totems_deaths(engine):
    """MECHB40 (an UNDERCOUNT: PoB scored it 0, probe POE2T3395): Shockwave Totem with Tawhoa's Tending: each totem death
    (totem_deaths, its own duration) sets off a blast of 20% of the totem's Life (useRates totemLife on the summoning
    skill, with the support's 25% more) as base Physical, which PoB scores in Full DPS."""
    payload = make_payload(BuildRequest(main_skill="Shockwave Totem", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Shockwave Totem"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    group = build.main_group()
    gems = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in group["gems"]]
    before = build.call("stats", fields=["FullDPS"])["FullDPS"]
    build.set_group(index=group["index"], gems=gems + [{"name": "Tawhoa's Tending", "level": 1, "quality": 0}])
    search.settle()
    group = build.main_group()
    rows = build.call("useRates", indices=[group["index"]], actives=[1])["rates"]
    assert rows[0]["name"] == "Shockwave Totem" and rows[0]["totemLife"] > 0
    note = next(n for n in search.assumptions.active if n["label"].startswith(models.TAWHOA))
    assert f"{0.2 * rows[0]['totemLife']:,.0f} base Physical" in note["value"]
    full = build.call("stats", fields=["FullDPS", "SkillDPS"])
    assert any(d["name"] == models.TAWHOA and d["dps"] > 0 for d in full["SkillDPS"])
    assert full["FullDPS"] > before


def test_echoing_cry_empowers_at_its_warcrys_halved_power(engine):
    """MECHB40 (an OVERCOUNT): PoB gives Infernal Cry floor(20 / 10) = 2 Empowered attacks with or without Echoing Cry's
    50% less Power; the model takes it to floor(10 / 10) = 1 (InfernalEmpoweredAttacks BASE -1)."""
    payload = make_payload(BuildRequest(main_skill="Boneshatter", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    group = build.set_group(gems=[{"name": "Infernal Cry", "level": 20, "quality": 0}])
    search.settle()
    row = build.call("useRates", indices=[group["index"]])["rates"][0]
    assert row["name"] == "Infernal Cry" and row["warcryEmpowers"] == 2 and row["warcryPowerPer"] == 10
    build.set_group(index=group["index"], gems=[{"name": "Infernal Cry", "level": 20, "quality": 0},
                                                {"name": "Echoing Cry", "level": 1, "quality": 0}])
    search.settle()
    row = build.call("useRates", indices=[group["index"]])["rates"][0]
    # (MECHB42, R33-13: its 2 Echoes Empower too, each resetting to its own 1: 1 + 2 x min(1, attacks/s x 1.3 s))
    speed = build.call("stats", fields=["Speed"])["Speed"]
    assert row["warcryEmpowers"] == pytest.approx(1 + 2 * min(1.0, speed * 1.3), rel=1e-3)
    assert any(n["label"] == "Infernal Cry: Echoing Cry's 50% less Power and its Echoes" for n in search.assumptions.active)


def test_a_chance_not_to_count_an_empowered_attack_raises_pobs_warcry_count(engine):
    """MECHB41 (an UNDERCOUNT): Serle's Grit's "Skills which Empower an Attack have 20% chance to not count that Attack"
    (PoB: unparsed) goes to PoB as ExtraEmpoweredAttacks MORE 25%: Infernal Cry's 2 Empowered attacks become 2.5."""
    payload = make_payload(BuildRequest(main_skill="Boneshatter", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    group = build.set_group(gems=[{"name": "Infernal Cry", "level": 20, "quality": 0}])
    search.settle()
    assert build.call("useRates", indices=[group["index"]])["rates"][0]["warcryEmpowers"] == 2
    raw = chr(10).join(["Rarity: RARE", "Probe Charm", "Gold Amulet", "Item Level: 80", "Implicits: 0",
                     "Skills which Empower an Attack have 20% chance to not count that Attack"])
    build.call("equip", slot="Amulet", raw=raw, fields=["FullDPS"])
    search.settle()
    assert build.call("useRates", indices=[group["index"]])["rates"][0]["warcryEmpowers"] == pytest.approx(2.5)
    assert any(n["label"].startswith("Empowering skills: chance not to count") for n in search.assumptions.active)


def test_living_lightning_counts_three_zaps_a_minion_not_pobs_minion_attacking_all_fight(engine, monkeypatch):
    """MECHB42 (an OVERCOUNT in Full DPS): PoB scores Living Lightning as one minion Zapping every 0.14 s all fight (304
    DPS on a 61-DPS Lightning Arrow, probe POE2T4627); the game's minions disperse after 3 Attacks, one per Lightning hit
    of the supported skill. The model counts that and takes PoB's own entry out of Full DPS. (MODEL15: the 0.5 rules;
    1.0 reworked it, tests/test_model15_living_lightning_engine.py)"""
    from builder.pob import data10

    # (FIXUP11: this is the 0.5 rules' model on PoB's 0.5 data; over the approved 1.0 data overlay the engine holds 1.0's
    # reworked gem, "Living Lightning I", whose model and engine test is tests/test_model15_living_lightning_engine.py.
    # Under POE2_RULES=0.5 on 1.0 data the 0.5 model reads 0 (POE2T32450): a mix no build runs)
    if data10.active():
        pytest.skip("0.5-rules model on 0.5 data; 1.0's is tests/test_model15_living_lightning_engine.py")
    support = "Living Lightning"
    monkeypatch.setenv("POE2_RULES", "0.5")
    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    main = build.main_group()
    gems = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in main["gems"]]
    build.set_group(index=main["index"], gems=gems + [{"name": support, "level": 1, "quality": 0}], fullDPS=True)
    search.settle()
    entry = sum(e["dps"] for e in build.call("stats", fields=["SkillDPS"])["SkillDPS"] if e["name"] == "Living Lightning")
    note = next(n for n in search.assumptions.active if n["label"].startswith("Living Lightning: 3 Zaps"))
    modelled = float(note["value"].split()[0].replace(",", ""))
    assert 0 < modelled < entry / 3 and build.objective.entry_scales.get("Living Lightning") == 0.0
    # (MECHB44: an Attack's per-hand hit reaches models.ll_hits_a_use, which read 1 hit a use on every Attack before)
    row = build.call("useRates", indices=[main["index"]])["rates"][0]
    assert (row.get("AverageHit") or row.get("MainHand.AverageHit") or 0) > 0


def test_dark_effigy_fires_a_projectile_per_chaos_dot_debuff_not_one_more(engine):
    """MECHB43 (R34-7, an OVERCOUNT): PoB's Vile Effusion fires 1 + its ChaosDebuff count a volley (2 with Essence Drain:
    probe POE2T4635); the game one per debuff type on the boss. With the model, the volley is Essence Drain's uptime."""
    payload = make_payload(BuildRequest(main_skill="Essence Drain", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Essence Drain"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    group = build.set_group(gems=[{"name": "Dark Effigy", "level": 20, "quality": 0}], fullDPS=True)
    search.settle()
    skills = next(g for g in build.groups() if g["index"] == group["index"])["skills"]
    n = next(i for i, x in enumerate(skills, 1) if x["name"] == "Vile Effusion")
    row = build.call("useRates", indices=[group["index"]], actives=[n])["rates"][0]
    volley = row["TotalDPS"] / (row["AverageHit"] * row["speed"])
    note = next(x for x in search.assumptions.active if x["label"].startswith("Dark Effigy"))
    assert 0 < volley <= 1.0 + 1e-6 and "not PoB's 2" in note["value"]


def test_full_salvo_counts_the_ammunition_types_the_build_fires(engine):
    """MECHB43 (an UNDERCOUNT: PoB's DifferentAmmoFired only by config, so 0): the main ammo skill fires its type, so
    Full Salvo's line gives its 25% at least once."""
    payload = make_payload(BuildRequest(main_skill="Permafrost Bolts", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Permafrost Bolts"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    before = build.call("stats", fields=["TotalDPS"])["TotalDPS"]
    raw = chr(10).join(["Rarity: RARE", "Probe Charm", "Gold Amulet", "Item Level: 80", "Implicits: 0",
                     "25% increased Damage with Crossbows for each type of Ammunition fired in the past 10 seconds"])
    build.call("equip", slot="Amulet", raw=raw, fields=["TotalDPS"])
    search.settle()
    note = next(x for x in search.assumptions.active if x["label"].startswith("Types of ammunition fired"))
    assert note["value"] >= 1 and build.call("stats", fields=["TotalDPS"])["TotalDPS"] > before * 1.05
    # (MECHB44, an OVERCOUNT before: PoB's config placeholder counted 1 more, x1.50 at one type, POE2T4652): PoB's
    # total is now the note's count, so one type gives the line's 25% once
    if note["value"] == 1:
        assert build.call("stats", fields=["TotalDPS"])["TotalDPS"] == pytest.approx(before * 1.25, rel=0.01)


def test_verisium_manifestations_minion_is_scored_by_pob(engine):
    """MECHB42 (R33-10, an UNDERCOUNT: PoB had no minion for Manifest Rune): the bridge adds the Verisium Manifestation
    and its projectile attack, so PoB scores one, at minion level 2 x the gem's (probe POE2T4636)."""
    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    group = build.set_group(gems=[{"name": "Verisium Manifestations", "level": 20, "quality": 0}], fullDPS=True)
    skills = next(g for g in build.groups() if g["index"] == group["index"])["skills"]
    n = next(i for i, x in enumerate(skills, 1) if x["name"] == "Manifest Rune")
    hit = build.call("minionSkillHit", index=group["index"], active=n, skill="MPAKalguuranManifestation")
    assert hit["level"] == 40 and hit["AverageDamage"] > 0 and hit["name"] == "Manifestation Attack"


def test_electrocuting_arrows_rod_stats_scale_with_a_raw_effect_mod(engine):
    """MECH40: PoB counts Electrocuting Arrow's Rod quality stats always on (a Buff: extra Lightning on debuffed targets);
    models.rod_model scales them with a Raw BuffEffect / DebuffEffect MORE on the skill, which must reach PoB."""
    payload = make_payload(BuildRequest(main_skill="Electrocuting Arrow", ascendancies=["Deadeye"]))
    skeleton = enumerate_skeletons(Context(payload), ["Electrocuting Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.set_group(gems=[{"name": "Electrocuting Arrow", "level": 20, "quality": 20}], label="rod")
    cut = [models.raw_mod("BuffEffect", "MORE", -100, "Electrocuting Arrow"),
           models.raw_mod("DebuffEffect", "MORE", -100, "Electrocuting Arrow")]
    build.call("setAssumptions", mods=cut, fields=build.objective.fields)
    without = build.call("stats", fields=["CombinedDPS"])["CombinedDPS"]
    half = [{**m, "value": -50} for m in cut]
    build.call("setAssumptions", mods=half, fields=build.objective.fields)
    halfway = build.call("stats", fields=["CombinedDPS"])["CombinedDPS"]
    build.call("setAssumptions", mods=[], fields=build.objective.fields)
    full = build.call("stats", fields=["CombinedDPS"])["CombinedDPS"]
    assert full > halfway > without > 0  # the quality Buff, always on in PoB, scaled by the Raw mods


def test_a_snipers_marks_extra_crit_damage_is_scaled_to_the_crits_it_lands_on(engine):
    """Slice 6: PoB counts Sniper's Mark's extra crit damage on every crit. The model scales the Mark's effect to one crit
    per Mark (a skill-scoped "more Effect of your Curses" line, which PoB must apply to the Mark) and takes its casts out
    of the main skill's time."""
    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", ascendancies=["Deadeye"]))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    parsed = build.call("parseLines", lines=["1% more Effect of your Curses"])["results"][0]
    assert parsed["supported"]
    # (MECHC38: read with no assumptions, as the -100% check below sets only its own line: the boss's Chill on you,
    # an ActionSpeed assumption since MECHC38, moves FullDPS)
    build.call("setAssumptions", mods=[], fields=build.objective.fields)
    without = build.call("stats", fields=["FullDPS", "CritChance"])
    assert without["CritChance"] > 0
    build.set_group(gems=[{"name": "Sniper's Mark", "level": 20, "quality": 0}], label="mark")
    build.call("setAssumptions", mods=[], fields=build.objective.fields)
    raw = build.call("stats", fields=["FullDPS"])["FullDPS"]
    search.assumptions.mods = None
    search.assumptions.apply()
    modelled = build.call("stats", fields=["FullDPS"])["FullDPS"]
    note = next(n for n in search.assumptions.active if n["label"].startswith("Sniper's Mark"))
    assert raw > without["FullDPS"]  # PoB's always-up Mark
    assert modelled < raw
    assert "takes" in note["basis"]
    # the scaling line reaches the Mark: at -100% its effect is gone
    build.call("setAssumptions", mods=[models.line("1% more Effect of your Curses", -100, skill="Sniper's Mark")],
               fields=build.objective.fields)
    assert build.call("stats", fields=["FullDPS"])["FullDPS"] == pytest.approx(without["FullDPS"], rel=1e-6)
    # MECH32: an EnemyModifier line ("Enemies you Mark take ...", a LIST holding one nested mod) is scaled too, so the
    # Marked share's correction line cancels the line it scales (the model's -X x (1 - marked))
    taken = "Enemies you Mark take 1% increased Damage"
    def dps(*scales):
        build.call("setAssumptions", mods=[models.line(taken, k) for k in scales], fields=build.objective.fields)
        return build.call("stats", fields=["FullDPS"])["FullDPS"]
    assert dps(50) > dps(1) > raw
    assert dps(50, -50) == pytest.approx(raw, rel=1e-6)
    # MECH62 (AUDIT27 A27-2): the bridge gives the Mark its own duration with the build's Mark duration lines
    def mark_duration(*mods):
        build.call("setAssumptions", mods=list(mods), fields=build.objective.fields)
        found = [s for s in build.call("activeSkills")["skills"] if s["name"] == "Sniper's Mark"]
        return models.Skill.of(found[0]).mark_duration
    assert mark_duration() == pytest.approx(8.0)
    assert mark_duration(models.line("Mark Skills have 1% increased Skill Effect Duration", 25)) == pytest.approx(10.0)
    # MECH63 (AUDIT27 A27-1): Eternal Mark in the Mark's group reaches its supportStats, read by mark_model
    build.call("setAssumptions", mods=[], fields=build.objective.fields)
    plain = models.Skill.of(next(s for s in build.call("activeSkills")["skills"] if s["name"] == "Sniper's Mark"))
    assert not plain.support_stats.get(models.ETERNAL_MARK_STAT)
    build.set_group(index=plain.group, gems=[{"name": "Sniper's Mark", "level": 20, "quality": 0},
                                             {"name": "Eternal Mark", "level": 1, "quality": 0}])
    found = [s for s in build.call("activeSkills")["skills"] if s["name"] == "Sniper's Mark"]
    assert models.Skill.of(found[0]).support_stats.get(models.ETERNAL_MARK_STAT) == 1
    assert found[0]["markLevel"] == 20  # (MECH63: its level for Charged Mark's radius, with +level lines)


def test_the_mark_round_adds_a_mark_only_when_it_pays_and_fits_the_button_cap(engine):
    """Slice 6: the search proposes a Mark (cast by you, or in Pounce / Hand of Chayula), priced by mark_model. A cold spell
    that freezes the boss often (every 14 s: the buff is up 71% of the fight, +15% DPS) pays for Freezing Mark's casts. A bare
    one hardly ever freezes it, so the buff is never up (MISSING4 U18: PoB, and we until then, counted its 30% all fight long;
    probe POE2T38287: at a freeze each 69 s, 15% up, the casts cost more than it gives). A 5% crit bow gains less from Sniper's
    Mark than its casts cost. With one button allowed (the main skill), nothing pressed can come in."""
    freezing = "Adds 60000 to 80000 Cold Damage to Spells\n6000% increased Freeze Buildup"

    def round_on(skill, ascendancy, cap, mods=""):
        payload = make_payload(BuildRequest(main_skill=skill, ascendancies=[ascendancy], max_buttons=cap))
        skeleton = enumerate_skeletons(Context(payload), [skill])[0][0]
        search = Search(engine, None, payload, skeleton.as_dict(), 0)
        search.setup(quests=False)
        pay_mana(search)  # (MECHD24)
        if mods:
            search.build.call("setConfig", vars={"customMods": mods}, fields=[])
            search.build.refresh()
            search.resolve()
        before = search.build.score
        added = search.gems.mark_round(float("inf"))
        names = {g["name"] for grp in search.build.groups() for g in grp["gems"]}
        return search, before, added, names & set(models.MARKS)

    search, before, added, marks = round_on("Ice Nova", "Stormweaver", None, freezing)
    uptime = [n for n in search.assumptions.active if n["label"] == "Freezing Mark: buff uptime"]
    print("PROBE mark round", before, search.build.score, marks, search.gems.buttons(), [(n["value"], n["basis"][:200]) for n in uptime])
    assert added and marks == {"Freezing Mark"} and search.build.score > before
    # (one button more: the Mark's own; MISSING11 U167: Pounce and Hand of Chayula aren't offered without their weapon)
    assert uptime and uptime[0]["value"] > 0.5 and len(search.gems.buttons()) == 2
    search, before, added, marks = round_on("Ice Nova", "Stormweaver", None)
    assert not added and not marks and search.build.score == pytest.approx(before)
    search, before, added, marks = round_on("Ice Nova", "Stormweaver", 1, freezing)
    assert not added and not marks and search.build.score == pytest.approx(before)
    assert search.gems.buttons() == ["Ice Nova"]
    search, before, added, marks = round_on("Lightning Arrow", "Deadeye", None)
    assert not added and not marks and search.build.score == pytest.approx(before)
    assert search.gems.left_out["Sniper's Mark"].startswith("tried")
    assert "Bloodhound's Mark" in search.gems.left_out


def test_the_spirit_step_puts_a_curse_in_blasphemy(engine, monkeypatch):
    """Slice 7: the search never proposed Curses. The Spirit step now offers the best Curse in Blasphemy (an aura: no
    button, always on the boss; PoB prices its 60 Spirit and its less Curse effect, as the game files). Taking it out
    removes the whole group, never leaving the Curse as a button."""
    from builder.search.gems import BLASPHEMY_LABEL

    from builder.request.schema import Choices

    # (SEARCH6: fresh builds now face the boss preset, not PoB's 50% placeholder resistances. Elemental Conflux and
    # Archmage then outscore Blasphemy + Elemental Weakness for the same 100 Spirit, against the Arbiter of Ash's -15%
    # Cold and Olroth's 45% alike (POE2T753-755), as the search should find; the test bans both to keep checking the
    # Blasphemy step. TRAIN 170: with BEAST11's af8df321 (a tamed beast's helper monsters grown to its level) the
    # persistent step below keeps a Tamed Companion, whose Spirit leaves Blasphemy's 60 short (probe POE2T15641: 26 left,
    # -29 with Blasphemy); banned too, for the same reason)
    payload = make_payload(BuildRequest(main_skill="Ice Nova", ascendancies=["Stormweaver"],
                                        forbid=Choices(skills=["Elemental Conflux", "Archmage", "Tamed Companion"])))
    skeleton = enumerate_skeletons(Context(payload), ["Ice Nova"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup()
    build = search.build
    print("PROBE", build.stats.get("Spirit"), build.stats.get("SpiritUnreserved"), build.stats.get("Int"))
    before, start = build.score, build.snapshot()
    present = {g["name"] for grp in build.groups() for g in grp["gems"]}
    # (TRAIN176C: CURSE_REACH is ON by default since SEARCH63, the manager's 5 Dec ruling: this bare build's capped curse
    # can't reach the level-82 boss (MECH100 below), so the screen offers none; the rest checks the what-if with it off)
    if gems_module.CURSE_REACH:
        assert search.gems.blasphemy_option(present, search.gems.budget_left(), 0) is None
        monkeypatch.setattr(gems_module, "CURSE_REACH", False)
    option = search.gems.blasphemy_option(present, search.gems.budget_left(), 0)
    print("PROBE", option, before)
    assert option is not None and option[0] > before
    # MECH100: this bare build's 25 Intelligence holds the curse at a low gem level, whose level cap (under 18) is below
    # the level-82 boss's: never on the boss (PoB applies it anyway; probe POE2T6418: Elemental Weakness level 4, cap 29).
    # The what-if above reads no cap; the full rescore gives the capped curse nothing (POE2T6419), so the persistent step
    # doesn't keep it to take Spirit (SEARCH36, the manager's 08:45)
    while search.gems.persistent_round():
        pass
    assert not [g for g in build.groups() if g["label"] == BLASPHEMY_LABEL]
    # MECH33: the Aura reaches the boss only inside your Presence, so a caster at range gains once it stands close
    # (checked with the level cap off, as for a curse at gem level 18 or more; the Blasphemy group the trial found put in
    # by hand, as the persistent step keeps it only once it pays)
    # (TRAIN195) into the build as it stood: the persistent step tries more offers a round now (SEARCHB49, PERSISTENT_TRIES) and keeps a second
    # skill here, Mana Remnants, whose Spirit leaves Blasphemy 5 short (probes POE2T38636, 38637)
    build.restore(start)
    monkeypatch.setattr(models, "curse_level_capped", lambda use, stats, **_: use)  # (GEMR35: item=)
    build.set_group(gems=search.gems.blasphemy_gems(option[1]), label=BLASPHEMY_LABEL)
    search.resolve()
    cursed = [g for g in build.groups() if g["label"] == BLASPHEMY_LABEL]
    assert len(cursed) == 1 and [g["name"] for g in cursed[0]["gems"]][0] == "Blasphemy"
    search.choose_distance()
    assert search.conditions.distance and search.conditions.distance[0] <= 2.0
    assert build.score > before
    assert search.gems.buttons() == ["Ice Nova"]


def test_the_mirage_round_gives_a_bow_build_a_mirage_archer(engine):
    """Slice 7: PoB counts an Attack in Mirage Archer as always on at 30% less damage; the mirage model scales it to one
    Mirage per 10 s (5 s + 50 ms per gem level and quality %), and its group counts in the score. Persistent: no
    button."""
    from builder.search.gems import MIRAGE_LABEL

    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", ascendancies=["Deadeye"]))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup()
    build = search.build
    before = build.score
    assert search.gems.mirage_round(float("inf"))
    mirage = [g for g in build.groups() if g["label"] == MIRAGE_LABEL]
    # (FIXUP11: 1.0's name is "Projected Mirage", renames_1_0.yaml; the round offers the gem the data in use names)
    name = next(n for n in models.MIRAGE_ARCHER_NAMES if n in search.ctx.gems)
    assert len(mirage) == 1 and mirage[0]["gems"][0]["name"] == name
    notes = [n for n in search.assumptions.active if n["label"].startswith(f"{name}: share")]
    print("PROBE", before, build.score, [g["name"] for g in mirage[0]["gems"]], notes)
    archer = mirage[0]["gems"][0]
    share = models.mirage_duration(name, archer["level"], archer["quality"]) / models.MIRAGE_COOLDOWN
    assert build.score > before and notes and notes[0]["value"] == round(share, 2)
    assert name not in search.gems.buttons()
    assert not search.gems.mirage_round(float("inf"))  # (it has its Attack)


def test_the_roar_round_gives_an_attack_build_ferocious_roar(engine):
    """Slice 7: PoB reads none of Ferocious Roar's own stats. The roar round adds it to a Bear Attack build: its average
    Rage counts as more Attack damage (roar_model), and at gem level 20 its two Empowered hits (6147 each) Fully Break
    the boss's Armour (PoB's Pinnacle preset), switched on as a condition. It's a button.
    (MECHC89) The main is Pounce, a Talisman attack that spends no Rage: since the roar became a source in MECH-C's Rage
    model (conditions.ROAR_RAGE), a Rage SPENDER's roar Rage is counted once, by its spender (Furious Slam's Enraged
    share, GEM61), not again as the roar's held Rage (the old 25.0 here was that double count), and on the bare Furious
    Slam build the roar no longer pays for its time (POE2T11610). The held Rage now comes from the Rage model."""
    from builder.search.gems import ROAR_LABEL

    payload = make_payload(BuildRequest(main_skill="Pounce"))
    skeleton = enumerate_skeletons(Context(payload), ["Pounce"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup()
    build = search.build
    before = build.score
    assert search.gems.roar_round(float("inf"))
    roar = [g for g in build.groups() if g["label"] == ROAR_LABEL]
    rage = [n for n in search.assumptions.active if n["label"] == "Ferocious Roar: average Rage"]
    print("PROBE roar rage", rage)
    assert build.score > before and len(roar) == 1 and rage and rage[0]["value"] > 0
    assert "Ferocious Roar" in search.gems.buttons()
    assert not search.gems.roar_round(float("inf"))
    build.set_group(index=roar[0]["index"], gems=[{"name": "Ferocious Roar", "level": 20, "quality": 0}])
    search.gems.resolve()
    broken = search.conditions.active.get("conditionEnemyArmourBroken")
    print("PROBE", before, build.score, broken)
    # (FIXUP11: 1.0 Ferocious Roar Breaks 3,996 Armour a hit at level 20, overlay act_str.lua
    # warcry_grant_break_X_armour_on_hit; models.roar_break reads the level stat, so its two hits no longer Fully Break
    # the preset boss over the approved 1.0 data overlay: no condition, by design)
    from builder.pob import data10

    if data10.active():
        assert not broken
    else:
        assert broken and "6,147" in broken["evidence"]


def test_gems_the_search_added_are_raised_as_the_attributes_allow(engine, monkeypatch):
    """Task 0 (MECH8): every skill and meta gem the search adds goes in at the level usable then and is raised later, as
    persistent skills were: a roar left at gem level 1 comes back up to the highest level the build can use.
    (RECHECK2, 12 Dec, TRAIN176G's placement on RECHECK1B 8794baf93) On this bare build the roar's level moves nothing
    real: PoB's Ferocious Roar levels 1-3 change only its Mana cost (paid here, no deficit at any level) and its Armour
    Break per hit; its Rage (200 centirage per Power) is the same, and PoB's own DPS is the same at 1-3 (47.88, probe
    POE2T20818). The 1.0 weapon row moved the slam's speed so the Rage model's held Rage (round-behind noise, 0.61 vs
    0.43) sits on PoB's 2-decimal rounding of the MORE Damage product (ModList.MoreInternal round(modResult, 2)): +1%
    at level 1, +0% at 3, a log(1.01) score step, past the relevel's log1p(0.001) noise. Not the cost cap. The test
    keeps its subject (the relevel raises the roar) with a tolerance of one such step; the rounding itself is the
    manager's open question (RECHECK2 report, turn 6)."""
    import math

    from builder.search import gems as gems_mod
    from builder.search.gems import ROAR_LABEL

    monkeypatch.setattr(gems_mod, "RELEVEL_TOLERANCE", math.log1p(0.011))  # (one PoB MORE-rounding step, above)

    payload = make_payload(BuildRequest(main_skill="Furious Slam"))
    skeleton = enumerate_skeletons(Context(payload), ["Furious Slam"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup()
    pay_mana(search)  # (MECHD24)
    build = search.build
    # (MECHC89) placed as the roar round places it: on this bare Furious Slam build the round no longer keeps the roar
    # (its Rage counted once, by the slams' Enraged share; test_the_roar_round_gives_an_attack_build_ferocious_roar)
    usable = search.gems.usable_level("Ferocious Roar")
    build.set_group(gems=[{"name": "Ferocious Roar", "level": usable or 1, "quality": 0}], label=ROAR_LABEL)
    search.gems.resolve()
    roar = next(g for g in build.groups() if g["label"] == ROAR_LABEL)
    assert usable and usable > 1
    build.set_group(index=roar["index"], gems=[{"name": "Ferocious Roar", "level": 1, "quality": 0}])
    search.gems.resolve()
    search.gems.relevel_added()
    roar = next(g for g in build.groups() if g["label"] == ROAR_LABEL)
    assert roar["gems"][0]["level"] == usable
    assert not search.gems.relevel_added()  # nothing left to raise


def test_ascendancy_round_takes_a_meta_granting_notable_with_its_group_filled(engine):
    """Slice 8 (MECH8): a notable granting a meta skill adds nothing until its group holds what it uses, so the ascendancy
    round tries it with the group filled (tree.granted_trial, gems.fill_granted). On a bare Deadeye Lightning Arrow build,
    Mirage Deadeye with a ranged Attack in it beats the best allocation without it. Called Shots' group (PoB gives it a
    source, so it reads as fromItem) takes a Mark from the marks round, priced at one per 5 s and no button (PoB doesn't
    flag it triggered: models.mark_use looks for Called Shots in the group)."""
    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", ascendancies=["Deadeye"]))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup()
    pay_mana(search)  # (MECHD24)
    build = search.build
    before = build.score
    assert search.tree.ascendancy_round()
    deadeye = next(g for g in build.groups() if g["gems"] and g["gems"][0]["name"] == "Mirage Deadeye")
    assert build.score > before and len(deadeye["gems"]) == 2 and deadeye["fromItem"]
    called = next(i for i, n in search.ctx.nodes.items() if n.get("name") == "Called Shots" and n.get("ascendancy"))
    build.allocate(add=[called])
    search.gems.resolve()
    assert search.gems.mark_round(float("inf"))
    group = next(g for g in build.groups() if g["gems"] and g["gems"][0]["name"] == "Called Shots")
    assert [g["name"] for g in group["gems"]][1:] == ["Sniper's Mark"]
    note = next(n for n in search.assumptions.active if n["label"].startswith("Sniper's Mark"))
    assert "Called Shots applies it every 5 s" in note["basis"] and "takes" not in note["basis"]  # (no button, no time)
    assert "Sniper's Mark" not in search.gems.buttons()


# (TRAIN 168, MECH-B 7638115e's MELEE_HIT_THRESHOLD: Thundergod's Wrath / Fire Spell on Hit gain Energy "modified by the
# percentage of the enemy's Ailment Threshold the Hit will deal") A bare Boneshatter hits for a few hundred against the
# boss's ~71,303 threshold: under 1% of its Power, so its granted spell group can't pay (POE2T11910 / 11913-11915). The two
# meta-fill tests below give the build hits past the threshold (a custom Added Physical line, ~218,000 a hit: POE2T11918)
# so they test the fill, and each checks the threshold reading itself on the bare build first.
PAST_THRESHOLD = "Adds 60000 to 80000 Physical Damage to Attacks"
MELEE_ENERGY_FIELDS = (["Speed", "HitChance", "CritChance", "EnemyAilmentThreshold"]
                       + [f"{h}.{t}{k}Average" for h in ("MainHand", "OffHand") for t in models.DAMAGE_TYPES
                          for k in ("Hit", "Crit")]
                       + [f"{t}{k}Average" for t in models.DAMAGE_TYPES for k in ("Hit", "Crit")])


def melee_energy(build, monkeypatch, meta: str) -> dict[bool, float]:
    """{MELEE_HIT_THRESHOLD on / off: the Energy a second `meta` gains from the build's Boneshatter hits}."""
    stats = build.call("stats", fields=MELEE_ENERGY_FIELDS)
    stats = stats.get("stats", stats)
    out = {}
    for flag in (True, False):
        monkeypatch.setattr(models, "MELEE_HIT_THRESHOLD", flag)
        out[flag] = models.energy_gain(meta, stats, "Boneshatter")[0]
    monkeypatch.setattr(models, "MELEE_HIT_THRESHOLD", True)
    return out


def hits_past_the_threshold(search) -> None:
    search.build.call("setConfig", vars={"customMods": PAST_THRESHOLD}, fields=[])
    search.gems.resolve()


def test_heat_of_the_forge_fills_fire_spell_on_hit_and_prices_it_at_its_level(engine, monkeypatch):
    """Slice 8 (MECH10): Smith of Kitava's Heat of the Forge grants Fire Spell on Hit (PoB: Fire Spell on Melee Hit), priced
    as Thundergod's Wrath (game files). The notable's trial fills its group with a spell through the granted-meta round
    (gems.fill_granted), and the trigger rate reads the meta's own level from the bridge (models.gem_energy)."""
    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Smith of Kitava"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup()
    build = search.build
    bare = melee_energy(build, monkeypatch, "Fire Spell on Melee Hit")  # (TRAIN 168: the threshold reading, bare)
    assert 0 < bare[True] < bare[False] * 0.05
    hits_past_the_threshold(search)
    try:
        heat = next(i for i, n in search.ctx.nodes.items() if n.get("name") == "Heat of the Forge" and n.get("ascendancy"))
        build.allocate(add=[heat])
        search.gems.resolve()
        assert search.gems.fill_granted("Fire Spell on Hit")
        group = next(g for g in build.groups() if g["gems"] and g["gems"][0]["name"] == "Fire Spell on Hit")  # (the skill is Fire Spell on Melee Hit)
        assert group["fromItem"] and not group["gems"][1]["support"]
        meta = next(s for s in build.call("activeSkills")["skills"] if s["name"] == "Fire Spell on Melee Hit")
        assert meta["level"] >= 1
        note = next(n for n in search.assumptions.active if n["label"].startswith("Fire Spell on Melee Hit triggers"))
        assert f"at level {meta['level']}" in note["basis"] and note["value"] > 0
        assert "Ailment Threshold" in note["basis"]  # (TRAIN 168: priced by its hits' share of the threshold)
    finally:
        build.call("setConfig", vars={"customMods": "nil"}, fields=[])


def test_a_variant_base_gets_one_variant_per_rare(engine):
    """Absent Amulet's implicit is one of 7 granted skills. PoB grants none while the text carries every {variant:n} line,
    so a plain rare carries none (context.implicit_variant); the granted-meta trials build a rare per variant granting
    an Energy meta (gear.build_rare(variant=...)), and PoB grants that one."""
    payload = make_payload(BuildRequest(main_skill="Boneshatter"))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup()
    gear = search.gear
    base = next(o for o in gear.options("Amulet") if o.base == "Absent Amulet")
    assert "Grants Skill" not in base.raw and "{variant" not in base.raw
    rare = gear.build_rare("Amulet", float("inf"), base_name="Absent Amulet", variant=2)
    assert "Cast on Critical" in rare.raw and "Cast on Dodge" not in rare.raw and "{variant" not in rare.raw
    gear.put("Amulet", rare)
    gear.settle()
    assert [g["gems"][0]["name"] for g in search.gems.granted_meta_groups()] == ["Cast on Critical"]


def test_a_variant_base_keeps_its_affix_limits_and_its_non_meta_variants_are_ranked(engine, monkeypatch):
    """GEAR3: an Absent Amulet's rare holds 2 prefixes and 2 suffixes (its "-1 ... Modifier allowed" lines; the rare
    builder had made 3 and 3), the three variant amulets don't take the amulet places of the plain bases (Solar Amulet's
    Spirit was never offered; every amulet base is now kept), and with the variant trials on, the non-meta variants (Archmage, heralds, banners, ...)
    are ranked by what their bare item adds and the best VARIANT_TRIALS tried for real."""
    from builder.search import gear as gear_module
    from builder.search.gear import GRANTS_META, affix_limits

    assert affix_limits({"implicit": "-1 Prefix Modifier allowed\n-1 Suffix Modifier allowed"}) == {"Prefix": 2, "Suffix": 2}
    assert affix_limits({"implicit": "+1 Prefix Modifier allowed\n-1 Suffix Modifier allowed"}) == {"Prefix": 4, "Suffix": 2}
    assert affix_limits({"implicit": "+(10-15) to Spirit"}) == {"Prefix": 3, "Suffix": 3}
    payload = make_payload(BuildRequest(main_skill="Boneshatter"))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup()
    build, gear = search.build, search.gear
    bases = {o.base for o in gear.options("Amulet") if not o.unique}
    assert {"Absent Amulet", "Lament Amulet", "Portent Amulet", "Solar Amulet"} <= bases
    # The bare build is short of its floors (score about -63, probe POE2T611), so no skill moves it: the what-if is
    # made to pay for Herald of Ash alone, and Lament Amulet's variant for it is the one built
    real = build.gem_deltas
    asked = []

    def deltas(cases, skip_ehp=True):
        asked.extend(c["newGroup"][0] for c in cases)
        return [(build.score + (1.0 if c["newGroup"][0] == "Herald of Ash" else 0.0), {}) for c in cases]

    monkeypatch.setattr(build, "gem_deltas", deltas)
    found = gear.variant_options("Amulet", build.equipped.get("Amulet"), float("inf"))
    monkeypatch.setattr(build, "gem_deltas", real)
    assert "Archmage" in asked and "Blink" in asked and "Cast on Dodge" not in asked and "Boneshatter" not in asked
    assert len(found) == 1
    option, key = found[0]
    assert option.base == "Lament Amulet" and key[1] == "Lament Amulet" and "Herald of Ash" in key[2]
    assert option.raw.count("Grants Skill") == 1 and "Herald of Ash" in option.raw and not GRANTS_META.search(option.raw)
    monkeypatch.setattr(gear_module, "VARIANT_META_TRIALS", True)
    before = build.score
    gear.granted_meta_trials(float("inf"))
    assert build.score >= before - 1e-9


@pytest.mark.own_pob_engine  # its PoB calls differ run to run (PERF6, POE2T2622 against POE2T2623)
def test_the_reverse_meta_trial_takes_a_meta_granting_item_off_when_the_build_does_better(engine):
    """MECH15: 2b75b kept a rare Absent Amulet's Cast on Dodge and its main group was left 2-3 supports. The reverse trial
    puts the best plain rare in its place, refills the main group and keeps that if better: on Boneshatter, Cast on Dodge's
    rolls cost 37.5% of its speed."""
    from builder.search.context import implicit_variants
    from builder.search.gear import GRANTS_META

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build, gear = search.build, search.gear
    implicit = gear.ctx.bases_by_name["Absent Amulet"]["implicit"]
    dodge = next(v for v, text in implicit_variants(implicit) if "Cast on Dodge" in text)
    gear.put("Amulet", gear.build_rare("Amulet", float("inf"), base_name="Absent Amulet", variant=dodge))
    gear.settle()
    search.gems.granted_meta_round(float("inf"))
    assert "Cast on Dodge" in build.equipped["Amulet"].raw
    before = build.score
    assert gear.reverse_meta_trial("Amulet", float("inf"))
    assert not GRANTS_META.search(build.equipped["Amulet"].raw) and build.score > before


def test_an_item_granted_meta_gets_a_spell_and_a_unique_granting_one_is_tried(engine, monkeypatch):
    """Slice 8 (MECH8): Mjolner's Thundergod's Wrath triggers nothing until a spell is socketed in it, so the granted metas
    step fills it (gems.granted_meta_round: PoB's what-if ranks spells only once the group counts in Full DPS). The gear
    round tries each meta-granting unique for real with its group filled, supports included (gear.granted_meta_trials); on a bare
    Boneshatter mace and shield build Svalinn's Cast on Block pays."""
    payload = make_payload(BuildRequest(main_skill="Boneshatter", weapon_unique="Mjolner"))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup()
    build = search.build
    bare = melee_energy(build, monkeypatch, "Thundergod's Wrath")  # (TRAIN 168: the threshold reading, bare)
    assert 0 < bare[True] < bare[False] * 0.05
    hits_past_the_threshold(search)
    try:
        past = melee_energy(build, monkeypatch, "Thundergod's Wrath")
        assert past[True] > bare[True] * 100  # (past the threshold: its hits give their Power)
        before = build.score
        assert search.gems.granted_meta_round(float("inf"))
        group = next(g for g in build.groups() if g["gems"] and g["gems"][0]["name"] == "Thundergod's Wrath")
        assert build.score > before and len([g for g in group["gems"] if not g["support"]]) == 2 and group["fullDPS"]
        assert any(g["support"] for g in group["gems"])  # its spell's supports chosen too (fill_granted_supports)
        assert not search.gems.granted_meta_groups() and search.gems.filled_granted_groups() == [group]
    finally:
        build.call("setConfig", vars={"customMods": "nil"}, fields=[])

    payload = make_payload(BuildRequest(main_skill="Boneshatter"))
    payload["unique_prices"] = {"Svalinn": [2.0, 50]}
    skeleton = next(s for s in enumerate_skeletons(Context(payload), ["Boneshatter"])[0]
                    if "Shield" in s.label and "One Hand Mace" in s.label)
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup()
    build = search.build
    before = build.score
    assert search.gear.granted_meta_trials(float("inf"))
    assert build.equipped["Weapon 2"].name == "Svalinn" and build.score > before
    group = next(g for g in build.groups() if g["gems"] and g["gems"][0]["name"] == "Cast on Block")
    assert len([g for g in group["gems"] if not g["support"]]) == 2


def test_a_spell_that_needs_corpses_counts_nothing_without_a_corpse_source(engine):
    """Nothing dies on a single boss, so Detonate Dead (the game types it TargetsDestructibleCorpses) has no corpse to
    explode unless the build makes its own, and no 0.5 player skill does: 0 uses per second as the main skill and in a
    meta group, said in the guide, and the meta round doesn't propose it."""
    payload = make_payload(BuildRequest(main_skill="Detonate Dead", ascendancies=["Infernalist"]))
    skeleton = enumerate_skeletons(Context(payload), ["Detonate Dead"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    assert any(s["name"] == "Detonate Dead" and s.get("corpses") for s in build.call("activeSkills")["skills"])
    assert build.call("stats", fields=["FullDPS"])["FullDPS"] < 1  # (a hundredth of a point from elsewhere)
    note = next(n for n in search.assumptions.active if n["label"].startswith("Corpses per second"))
    assert note["value"] == 0 and "no corpse source" in note["basis"]
    assert "Detonate Dead" not in search.gems.meta_spells(set(), float("inf"), None)
    assert "Fireball" in search.gems.meta_spells(set(), float("inf"), None)


def test_hollow_form_takes_the_main_melee_attack_as_a_button_and_is_undone_without_power_charges(engine, monkeypatch):
    """Slice 8 (MECH11): Martial Artist's Hollow Form Technique grants Hollow Form (a group PoB gives a source: fromItem).
    With the main melee Attack moved into it you press Hollow Form, not the Attack, at 30% less attack speed (PoB's
    SupportHollowFormPlayer), and models.hollow_model counts the images. A bare build makes no Power Charges: one image
    per use at the penalties scores worse, so the round puts the build back as it was."""
    # (MECHC50: this test pins the 0.7 x attack-speed ratio; the boss's time cuts, red-flash moves and Light Stuns, which
    # move with the build's own Stun Threshold, are off here)
    from builder.search import assumptions as _assumptions
    monkeypatch.setattr(_assumptions, "BOSS_TIME_CUTS", False)
    payload = make_payload(BuildRequest(main_skill="Falling Thunder", ascendancies=["Martial Artist"]))
    skeleton = enumerate_skeletons(Context(payload), ["Falling Thunder"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup()
    pay_mana(search)  # (MECHD24)
    build = search.build
    node = next(i for i, n in search.ctx.nodes.items() if n.get("name") == "Hollow Form Technique" and n.get("ascendancy"))
    build.allocate(add=[node])
    search.gems.resolve()
    before, speed, snap = build.score, build.stats.get("Speed"), build.snapshot()
    main = build.main_group()
    hollow = next(g for g in build.groups() if g["gems"] and g["gems"][0]["name"] == "Hollow Form")
    assert hollow["fromItem"] and search.gems.buttons() == ["Falling Thunder"]
    build.set_group(index=main["index"], enabled=False)
    build.set_group(index=hollow["index"], gems=[{"name": "Hollow Form", "level": 20, "quality": 0},
                                                 {"name": "Falling Thunder", "level": 20, "quality": 0}],
                    main=True, mainActiveSkill=2)
    search.gems.resolve()
    assert search.gems.buttons() == ["Hollow Form"]
    assert build.stats.get("Speed") == pytest.approx(0.7 * speed, rel=1e-3)
    note = next(n for n in search.assumptions.active if n["label"] == "Hollow Form: images per use (Falling Thunder)")
    assert note["value"] == 1 and "no Power Charges" in note["basis"]
    # (COVC5, the manager's ruling) the moved Attack gets support rounds: the granted group is the one a round fills,
    # and the Attack counts against Hollow Form's sockets like a totem's spell (UNVERIFIED, the cautious reading)
    gems = search.gems
    assert gems.supports_group(build.groups(), False)["index"] == hollow["index"]
    assert gems.supports_round() and len(build.main_group()["gems"]) == 3
    assert build.main_group()["gems"][2]["support"]
    build.restore(snap)
    gems.resolve()
    assert not gems.hollow_round(float("inf"))
    assert build.score == pytest.approx(before) and build.main_group()["index"] == main["index"]
    assert gems.left_out["Hollow Form"].startswith("tried")
    # (COVC5) after the move the round chooses the Attack's part and stat set again, in the Hollow Form group, before it
    # compares scores (with the resolver off, so only that call can choose)
    resolve, gems.resolve, calls = gems.resolve, None, []
    choose = gems.choose_active_skill
    gems.choose_active_skill = lambda *a, **k: (calls.append(build.main_group()["index"]), choose(*a, **k))[1]
    try:
        gems.hollow_round(float("inf"))
    finally:
        gems.resolve = resolve
        del gems.choose_active_skill
        build.restore(snap)
        gems.resolve()
    assert calls == [hollow["index"]]


def test_a_rare_dueling_wand_is_tried_for_its_spellslinger(engine):
    """Slice 8 (MECH11): a Dueling Wand's implicit grants Spellslinger, worth nothing until a spell is socketed in it, so
    the rare builder's base ranking never picks the base. The granted-meta trials build a rare on it and try it with its
    group filled; Spellslinger is an Invocation, so it's a button. Rares share one name ("Rare Wand"): the trial tells
    them apart by base.

    (FIX186D, TRAIN186 A67-468) The trials walk every slot, and this skeleton leaves the Amulet EMPTY: any rare amulet
    the variant trials build (Absent / Lament / Portent Amulet, one per meta-granting variant) lifts the score ~17 on its
    own lines, so one is kept beside the wand. Which variant is kept is a near tie between metas the build can't feed
    (Barrier Invocation: 0 Energy Shield lost; Cast on Minion Death: no minions; Reaper's Invocation: no kills; all read
    0 Energy, POE2T34221): main 670dd6f9a kept Cast on Minion Death (no button) by 0.005 from an unsettled fill
    (POE2T34213); since SETTLE1 (settled incumbent, d58802efc) and mech-r1 the fills read 0 and the first variant tried,
    Barrier Invocation (an Invocation: a button), stays (POE2T34211). What this test pins is the wand: Spellslinger is a
    button; any other button is the meta of an item-granted group in ANOTHER slot that the same trials filled."""
    payload = make_payload(BuildRequest(main_skill="Spark"))
    skeleton = next(s for s in enumerate_skeletons(Context(payload), ["Spark"])[0] if "Wand" in s.label)
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup()
    build, gear = search.build, search.gear
    other = next(o.base for o in gear.options("Weapon 1") if not o.unique and o.base != "Dueling Wand")
    gear.put("Weapon 1", gear.build_rare("Weapon 1", float("inf"), base_name=other))
    gear.settle()
    before = build.score
    assert search.gems.buttons() == ["Spark"]
    assert gear.granted_meta_trials(float("inf"))
    wand = build.equipped["Weapon 1"]
    assert wand.base == "Dueling Wand" and wand.rare and build.score > before
    group = next(g for g in build.groups() if g["gems"] and g["gems"][0]["name"] == "Spellslinger")
    assert group["fromItem"] and len([g for g in group["gems"] if not g["support"]]) == 2
    buttons = search.gems.buttons()
    assert buttons[:2] == ["Spark", "Spellslinger"]
    other_metas = {g["gems"][0]["name"] for g in build.groups()
                   if g["fromItem"] and g["gems"] and g.get("slot") not in (None, "Weapon 1")}
    assert set(buttons[2:]) <= other_metas, (buttons, other_metas)


def test_bijouborne_is_tried_and_its_cast_on_charm_use_gets_no_spell_without_charm_uses(engine):
    """Slice 8 (MECH11): Bijouborne grants Cast on Charm Use, priced from the charm charges the build spends against a
    boss (flasks.charm_charges_used). On a bare Spark build no charm is equipped, so nothing triggers the meta.

    (ROLES6, TRAIN185's push blocker: this test pinned the old "no spell goes into its group"; ROLES1 8cc3f967f changed
    that on purpose, THE USER 15 Dec: no skill is pure utility, "cast on charm use can [add to DPS] as well, it entirely
    depends on what skill you socket into it") An unfed granted meta now holds the spell that fits best, with its
    supports, so a later round can see what feeding it is worth (Gems.seed_unfed_spell). It counts at the build's own
    trigger rate: 0 here (no flat rate), with a note naming how to feed it. The name is kept for the train's records; what
    it checks now: the spell is there, triggered 0 times, from 0 charm charges, and said so. (Checked on the candidate
    t185 3ae52f080, real PoB, data185: POE2T32900 / 32901, Lightning Warp at rate 0.0, charges 0.0.)"""
    from builder.search.gear import GRANTS_META

    payload = make_payload(BuildRequest(main_skill="Spark"))
    payload["unique_prices"] = {"Bijouborne": [1.0, 50]}
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup()
    build = search.build
    belt = next(o for o in search.gear.candidates("Belt") if o.unique and o.name == "Bijouborne")
    assert GRANTS_META.search(belt.raw)
    search.gear.put("Belt", belt)
    search.gear.settle()
    search.gems.granted_meta_round(float("inf"))
    group = next(g for g in build.groups() if g["gems"] and g["gems"][0]["name"] == "Cast on Charm Use")
    from builder.search.assumptions import charm_stats
    assert charm_stats(build)["_charm_charges"] == 0
    spells = [g["name"] for g in group["gems"][1:] if not g["support"]]
    if not gems_module.ROLE_SEED_SPELL:  # (POE2_SEARCH_ROLE_SEED_SPELL=0: the meta left empty, as before ROLES1)
        assert len(group["gems"]) == 1
        return
    assert len(spells) == 1  # (the seeded spell; its supports fill the rest)
    unfed = search.gems.unfed_metas.get(group["index"])
    assert unfed and unfed["meta"] == "Cast on Charm Use" and unfed["spell"] == spells[0]
    assert (getattr(build, "trigger_rates", None) or {}).get(spells[0], 0.0) == 0.0  # (no charm use: it never fires)
    assert any(spells[0] in n and "triggers 0 times" in n for n in search.gems.role_notes())


def test_a_meta_kick_takes_the_meta_group_out_and_the_meta_steps_rechoose_it_in_the_same_pass(engine):
    """Slice 9: the meta round adds a group only when the build has none, so without this kick a meta chosen early (or
    a seed's) stayed for the whole search. A required meta, or one an item grants, is never kicked."""
    from builder.search.gems import META_LABEL

    def boneshatter(**body) -> Search:
        payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"], **body))
        skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
        search = Search(engine, None, payload, skeleton.as_dict(), 0)
        search.setup(quests=False)
        search.build.set_group(gems=[{"name": "Cast on Dodge", "level": 20, "quality": 0},
                                     {"name": "Fireball", "level": 20, "quality": 0}], label=META_LABEL, fullDPS=True)
        return search

    search = boneshatter()
    assert search.meta_kickable()
    count = len(search.build.groups())
    search.kick_meta()
    assert len(search.build.groups()) == count - 1 and not search.meta_kickable()
    assert search.build.main_group()["gems"][0]["name"] == "Boneshatter"

    phases = []
    search.step = lambda phase, fn, *args: phases.append(phase) or False
    search.passes = search.line_passes = 1  # not a sweep pass (M1 counts the line's passes)
    search.kicked = {"meta"}
    search.blocks(clock.now() + 60)
    assert "meta gems" in phases and "meta spells" in phases and "totems" not in phases
    phases.clear()
    search.blocks(clock.now() + 60)  # the next pass between sweeps skips them again
    assert "meta gems" not in phases

    assert not boneshatter(require={"skills": ["Cast on Dodge"]}).meta_kickable()


def test_spirit_vessel_gets_the_best_shapeshift_skills_then_supports(engine, monkeypatch):
    """gems.spirit_vessel_round: Forgotten Warden's empty Spirit Vessel group is a granted group the granted metas step
    fills, with Bear, Werewolf or Wyvern skills one at a time while the score rises, then supports; the group counts in
    Full DPS, and the skills its companion uses aren't buttons.
    (SEARCH71) Pinned to POE2_SEARCH_NAMED_MAIN_SHARE off: the request NAMES Boneshatter, and the companion's damage isn't
    Boneshatter's, so under THE USER's named-main rule (9 Dec) a companion outdamaging the bare main is refused; this test
    reads the vessel's mechanics, not that rule (POE2T16949 on 39cc2c893: the round kept nothing)."""
    from builder.search import involvement
    from builder.search.models import SPIRIT_VESSEL, SPIRIT_VESSEL_TYPES

    monkeypatch.setattr(involvement, "NAMED_MAIN_SHARE", False)

    payload = make_payload(BuildRequest(main_skill="Boneshatter"))
    payload["unique_prices"] = {"Forgotten Warden": [2.0, 50]}
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup()
    build = search.build
    option = next(o for o in search.gear.options("Body Armour") if o.unique and o.name == "Forgotten Warden")
    search.gear.put("Body Armour", option)
    search.gear.settle()
    assert [g["gems"][0]["name"] for g in search.gems.granted_meta_groups()] == [SPIRIT_VESSEL]
    before = build.score
    assert search.gems.granted_meta_round(float("inf"))
    group = next(g for g in build.groups() if g["gems"] and g["gems"][0]["name"] == SPIRIT_VESSEL)
    skills = [g["name"] for g in group["gems"][1:] if not g["support"]]
    assert build.score > before and skills and group["fullDPS"]
    assert all(SPIRIT_VESSEL_TYPES & set(search.ctx.gems[n]["skillTypes"]) for n in skills)
    assert search.gems.filled_granted_groups() == [group] and not set(skills) & set(search.gems.buttons())


def test_spirit_vessel_is_a_minion_using_the_socketed_shapeshift_skills_which_you_cant_use(engine):
    """engine/bridge.lua installSpiritVessel: Forgotten Warden's companion (game-file monster numbers), 20% more damage
    per different socketed skill, nothing when empty, and the socketed skills disabled for the player."""
    import json
    from builder import ROOT

    uniques = json.loads(next((ROOT / "data").glob("pob-*/uniques.json")).read_text(encoding="utf-8"))["uniques"]
    raw = next(u["raw"] for u in uniques if u["name"] == "Forgotten Warden")
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Body Armour", raw=raw, fields=[])
    vessel = next(g for g in engine.call("groups")["groups"] if any(x["name"] == "Spirit Vessel" for x in g["gems"]))
    fields = ["Minion.TotalDPS", "Minion.AverageDamage", "FullDPS"]

    def socket(*names):
        gems = [{"name": "Spirit Vessel", "level": 16, "quality": 0}] + [{"name": n, "level": 20, "quality": 0} for n in names]
        engine.call("setGroup", index=vessel["index"], gems=gems, main=True, fullDPS=True, fields=[])
        return engine.call("stats", fields=fields)

    assert not socket()["Minion.TotalDPS"]  # PoB would otherwise give an empty vessel a melee hit
    one = socket("Cross Slash")
    assert one["Minion.TotalDPS"] > 0 and one["FullDPS"] == pytest.approx(one["Minion.TotalDPS"])
    skills = {s["name"]: s["disabled"] for s in engine.call("activeSkills")["skills"]}
    assert skills == {"Spirit Vessel": False, "Cross Slash": True}
    two = socket("Cross Slash", "Maul")  # the companion still uses Cross Slash first: 1.4 / 1.2 more (and Maul's buffs)
    assert two["Minion.AverageDamage"] / one["Minion.AverageDamage"] == pytest.approx(1.4 / 1.2, rel=0.03)
    engine.call("newBuild")


def test_presence_lines_need_the_boss_inside_the_presence_radius(engine):
    """'while a Rare or Unique Enemy is in your Presence' needs PoB's EnemyInPresence too (bridge), and the resolver sets
    the boss's distance by play style: 5 m for a bow skill, outside the default 4 m Presence; 2 m for a melee one."""
    line = "4% increased Attack Speed while a Rare or Unique Enemy is in your Presence"
    tags = engine.call("parseLines", lines=[line])["results"][0]["parsed"][0]["tags"]
    assert "Condition:EnemyInPresence" in tags
    combined = engine.call("parseLines", lines=["10% chance to Aggravate Bleeding on targets you Hit with Attacks " + line])
    gated = ["Condition:EnemyInPresence" in mod["tags"] for mod in combined["results"][0]["parsed"]]
    assert gated.count(True) == 1 or not combined["results"][0]["supported"]
    for skill, ascendancy, metres in (("Lightning Arrow", "Deadeye", 5.0), ("Boneshatter", "Titan", 2.0)):
        payload = make_payload(BuildRequest(main_skill=skill, ascendancies=[ascendancy]))
        skeleton = enumerate_skeletons(Context(payload), [skill])[0][0]
        search = Search(engine, None, payload, skeleton.as_dict(), 0)
        search.setup(quests=False)
        active = search.conditions.active["enemyDistance"]
        assert active["value"] == metres * 10
        assert ("so the boss is outside it" in active["evidence"]) == (metres > 4)
        assert engine.call("getConfig")["input"]["enemyDistance"] == metres * 10


def test_main_sweep_moves_a_support_another_group_holds_only_if_it_pays(engine, monkeypatch):
    """A lineage support is socketed once per character, so one in another group never reaches the main group's
    candidates. A full sweep of the main group offers it; the trial moves it out of the other group and stays only if
    the build's score doesn't drop."""
    from builder.search.gems import META_LABEL

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build, gems = search.build, search.gems
    build.set_group(gems=[{"name": "Cast on Dodge", "level": 12, "quality": 0}, {"name": "Fireball", "level": 9, "quality": 0}],
                    label=META_LABEL, fullDPS=True)
    main = gems.supports_group(build.groups(), meta=False)
    meta = gems.supports_group(build.groups(), meta=True)
    in_main = {g["name"] for g in main["gems"]}
    both = sorted(set(build.call("supportCandidates", group=main["index"])["names"])
                  & set(build.call("supportCandidates", group=meta["index"])["names"]) - in_main)
    gem = next(n for n in both if gems.ctx.allowed_gem(n) and gems.usable(n) and gems.ctx.gem_price(n) is not None)
    limit = gems.copies_allowed
    monkeypatch.setattr(gems, "copies_allowed", lambda name: 1 if name == gem else limit(name))  # as a lineage support
    build.set_group(index=meta["index"], gems=[*({"name": g["name"], "level": g["level"], "quality": g["quality"]}
                                                 for g in meta["gems"]), {"name": gem}])
    assert gem not in gems.candidates(main["index"], build.groups())

    def names(meta_group: bool) -> list[str]:
        return [g["name"] for g in gems.supports_group(build.groups(), meta=meta_group)["gems"]]

    # (SEARCH69: this test stubs the score so a real trial can't move it; SCOUT_REAL would read discover's scouts as lost
    # and rank them on that reading, so the test pins the old ranking it was written for)
    monkeypatch.setenv("POE2_SEARCH_SCOUT_REAL", "0")
    # (SEARCH70: it also fakes "kept" through worse() while the real score can't rise; SUPPORT_STRICT asks a move into an
    # empty socket for a real gain, so the test pins the old keep rule it was written for)
    monkeypatch.setenv("POE2_SEARCH_SUPPORT_STRICT", "0")
    monkeypatch.setattr(build, "gem_deltas", lambda cases, **kw: [(build.score + (1.0 if c["gem"] == gem else 0.0), {})
                                                                   for c in cases])
    monkeypatch.setattr(build, "worse", lambda before: True)
    before = (names(False), names(True))
    gems.supports_round(full_sweep=True)
    assert (names(False), names(True)) == before  # not kept: both groups as they were
    monkeypatch.setattr(build, "worse", lambda before: False)
    gems.failed.clear()  # (as if the build had changed: a move that failed on the same build isn't tried again)
    gems.supports_round(full_sweep=True)
    assert gem in names(False) and gem not in names(True)
    assert "Fireball" in names(True)


def test_a_support_whose_trial_fails_lets_the_next_one_be_tried_and_is_not_tried_again(engine, monkeypatch):
    """The what-if doesn't resolve conditions, so a support can rank first and lose in its trial every round (Exploit
    Weakness took away the armour break it counted, 2b75d, POE2T351). The next moves get a trial (MAIN_TRIALS), and a move
    that failed on the same build isn't tried again."""
    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build, gems = search.build, search.gems
    main = gems.supports_group(build.groups(), meta=False)
    held = {g["name"] for g in main["gems"]}
    offered = [n for n in gems.candidates(main["index"], build.groups()) if n not in held and gems.usable(n)]
    taken = set().union(*(gems.families(n) for n in held))
    bad, good = [n for n in offered if not gems.families(n) & taken][:2]
    # (SEARCH69: this test stubs the score so a real trial can't move it; SCOUT_REAL would read discover's scouts as lost
    # and rank them on that reading, so the test pins the old ranking it was written for)
    monkeypatch.setenv("POE2_SEARCH_SCOUT_REAL", "0")
    gains = {bad: 1.0, good: 0.5}
    monkeypatch.setattr(build, "gem_deltas", lambda cases, **kw: [(build.score + gains.get(c["gem"], 0.0), {}) for c in cases])
    tried = []
    monkeypatch.setattr(gems, "commit", lambda index, names, group=None: tried.append(
        next((n for n in names if n not in held), None)))
    judged = []  # the trials (discover's own measuring commits aren't judged)
    monkeypatch.setattr(build, "worse", lambda before: judged.append(tried[-1]) or tried[-1] == bad)
    monkeypatch.setattr(gems, "take_back", lambda *a, **kw: None)
    gems.supports_round(full_sweep=True)
    assert judged == [bad, good]  # the failed first move didn't use up the round
    gains.pop(good)
    judged.clear()
    gems.supports_round(full_sweep=True)
    assert bad not in judged  # nothing changed since it failed
    build.score += gems_module.RETRY_MOVE / 2
    gems.supports_round(full_sweep=True)
    assert bad not in judged  # other steps moved the score a little: still remembered (Deliberation, POE2T358)
    build.score += gems_module.RETRY_MOVE
    gems.supports_round(full_sweep=True)
    assert bad in judged  # the build grew enough since: tried again


def test_a_kept_support_move_is_where_the_hard_stop_goes_back_to(engine, monkeypatch):
    """A probe's supports step cut by the hard stop went back to the step's start: gate 4's 2b75d had two of five probe
    lines at 897 DPS with no support in the main group (POE2T358). Each kept round marks a checkpoint, as the tree's do."""
    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    gems = search.gems
    assert gems.checkpoint == search.checkpoint
    rounds = iter([True, True, False])
    monkeypatch.setattr(gems, "supports_round", lambda **kw: next(rounds, False))
    marks, kept = [], []
    gems.checkpoint = lambda: marks.append(1)
    # (TRAIN195, POE2T38574) SEARCHB49's first fill comes before the rounds and marks the set it keeps: one mark more, this one its own
    first_fill = gems_module.Gems.first_fill
    monkeypatch.setattr(gems_module.Gems, "first_fill", lambda self, *a, **kw: kept.append((first_fill(self, *a, **kw), len(marks))) or kept[-1][0])
    gems.optimize_supports(float("inf"), rounds=3)
    assert kept == [(True, 1)]
    assert len(marks) == 1 + 2


def test_a_support_a_sweep_move_takes_out_joins_the_shortlist(engine, monkeypatch):
    """The support a sweep's move replaces was never ranked (it was in the group), so later weakest-slot rounds couldn't
    put it back in another slot: 2b75d's finalize swapped Exploit Weakness for Deadly Resolve and stopped there (POE2T285)."""
    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build, gems = search.build, search.gems
    main = gems.supports_group(build.groups(), meta=False)
    offered = [c for c in gems.candidates(main["index"], build.groups()) if gems.usable(c)]
    out, into = offered[0], next(c for c in offered[1:] if not gems.families(c) & gems.families(offered[0]))
    gems.commit(main["index"], ["Boneshatter", out])
    # (TRAIN176C: since SEARCH69's SCOUT_REAL, on by default, a condition source discover() scouts is read for REAL and
    # that reading replaces its what-if; the what-ifs below are mocked, a real scout isn't, so no scout here)
    monkeypatch.setattr(gems, "discover", lambda *a, **kw: [])
    monkeypatch.setattr(build, "gem_deltas", lambda cases, **kw: [
        (build.score + (1.0 if (c["slot"], c["gem"]) == (2, into) else -0.001 * i), {}) for i, c in enumerate(cases)])
    monkeypatch.setattr(build, "worse", lambda before: False)
    gems.supports_round(full_sweep=True)
    names = [g["name"] for g in gems.supports_group(build.groups(), meta=False)["gems"]]
    assert names == ["Boneshatter", into]
    assert out in gems.shortlist


def test_mana_flare_rate_is_capped_by_crits_and_its_damage_by_the_mana_it_finds(engine):
    """Mana Flare fires on the supported spell's Critical Hits, once per 1 s cooldown at most, and takes 25% of current
    mana (game files). PoB gives it no rate and full mana; the cooldown fallback assumed one per second."""
    rate, share, _ = models.mana_flare({"Speed": 2.0, "HitChance": 100, "CritChance": 20, "Mana": 1000,
                                        "ManaRegenRecovery": 50, "ManaPerSecondCost": 30}, 1.0, 1.0)
    assert rate == pytest.approx(0.4) and share == pytest.approx(20 / (0.25 * 0.4) / 1000)
    rate, share, _ = models.mana_flare({"Speed": 3.0, "CritChance": 100, "Mana": 100, "ManaRegenRecovery": 50}, 1.0, 1.0)
    assert rate == pytest.approx(1.0) and share == 1.0
    assert models.mana_flare({"Speed": 3.0, "CritChance": 50, "Mana": 100, "ManaRegenRecovery": 5,
                              "ManaPerSecondCost": 9}, 1.0, 1.0)[1] == 0.0

    payload = make_payload(BuildRequest(main_skill="Fireball"))
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build, gems = search.build, search.gems
    main = build.main_group()
    gems.commit(main["index"], ["Fireball", "Mana Flare"])
    build.set_group(index=main["index"], mainActiveSkill=2)
    assert search.assumptions.main_skill() == "Mana Flare"
    mods, notes = search.assumptions.wanted()
    note = next(n for n in notes if n["label"].startswith("Mana Flare uses per second"))
    print(note["label"], note["value"], "|", note["basis"], "|", [m for m in mods if m.get("skill") == "Mana Flare"])
    assert "Fireball" in note["label"] and 0.0 <= note["value"] <= 1.0
    assert any(m.get("skill") == "Mana Flare" and m.get("key") == "triggerRate" for m in mods)
    assert search.assumptions.main_skill() == "Mana Flare"  # (the spell was calculated for a moment, then put back)
    assert not any("cooldown allows" in n.get("basis", "") for n in notes)
    # beside the spell it supports, counted through Full DPS (2b75e: Ice Nova's group), the same model; not counted, none
    build.set_group(index=main["index"], mainActiveSkill=1, fullDPS=True)
    mods, notes = search.assumptions.wanted()
    assert [n["value"] for n in notes if n["label"].startswith("Mana Flare uses")] == [note["value"]]
    build.set_group(index=main["index"], fullDPS=False)
    mods, notes = search.assumptions.wanted()
    assert not any(n["label"].startswith("Mana Flare uses") for n in notes)
    # in another group counted through Full DPS (MECH24): the same model, that group's spell calculated for a moment
    gems.commit(main["index"], ["Fireball"])
    other = build.set_group(gems=[{"name": "Fireball", "level": 20, "quality": 0},
                                  {"name": "Mana Flare", "level": 20, "quality": 0}], fullDPS=True)
    assert other["index"] != main["index"]
    mods, notes = search.assumptions.wanted()
    flares = [n for n in notes if n["label"].startswith("Mana Flare uses")]
    assert len(flares) == 1 and f"socket group {other['index']}" in flares[0]["basis"]
    assert any(m.get("skill") == "Mana Flare" and m.get("key") == "triggerRate" for m in mods)
    assert build.main_group()["index"] == main["index"] and search.assumptions.main_skill() == "Fireball"
    build.set_group(index=other["index"], fullDPS=False)
    mods, notes = search.assumptions.wanted()
    assert not any(n["label"].startswith("Mana Flare uses") for n in notes)


def test_a_normal_support_may_sit_in_several_skills_and_a_lineage_one_once_or_three_times_with_solus_ipse(engine):
    """The 0.5 rule (game files, KeywordPopups SupportGem, SupportGemCategory, LineageSupports): supports of one category
    once per skill, a normal support in any number of skills, a lineage support (and the 21 global-benefit ones) in one
    skill, or three with Solus Ipse ("You can Socket 2 additional copies of each Lineage Support Gem, in different
    Skills"). The search had every support once per character (e4767b1)."""
    from types import SimpleNamespace

    from builder.search.gems import META_LABEL

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build, gems = search.build, search.gems
    build.set_group(gems=[{"name": "Cast on Dodge", "level": 12, "quality": 0}, {"name": "Fireball", "level": 9, "quality": 0}],
                    label=META_LABEL, fullDPS=True)
    main = gems.supports_group(build.groups(), meta=False)
    meta = gems.supports_group(build.groups(), meta=True)
    both = sorted(set(build.call("supportCandidates", group=main["index"])["names"])
                  & set(build.call("supportCandidates", group=meta["index"])["names"]))
    normal = next(n for n in both if gems.copies_allowed(n) is None and gems.ctx.allowed_gem(n)
                  and gems.ctx.gem_price(n) is not None and n not in {g["name"] for g in main["gems"]})
    lineage = next(n for n in build.call("supportCandidates", group=meta["index"])["names"]  # (TRAIN 171: .get: PoB still
                   if (gems.ctx.gems.get(n) or {}).get("lineage")  # lists 1.0's removed gems (GONE_GEMS_10: Admixture))
                   and n not in {g["name"] for g in main["gems"]})
    actives = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in meta["gems"]]
    build.set_group(index=meta["index"], gems=[*actives, {"name": normal}, {"name": lineage}])
    assert normal in gems.candidates(main["index"], build.groups())
    assert gems.used_supports(build.groups(), main["index"]) == {lineage}
    assert gems.copies_allowed("Precision I") == 1 and gems.copies_allowed(lineage) == 1
    build.equipped = {**build.equipped, "Helmet": SimpleNamespace(
        raw="Solus Ipse\nGrand Visage\nYou can Socket 2 additional copies of each Lineage Support Gem, in different Skills")}
    assert gems.copies_allowed(lineage) == 3 and gems.copies_allowed("Precision I") == 1
    assert gems.used_supports(build.groups(), main["index"]) == set()


def test_the_global_benefit_supports_are_the_game_files_flagged_ones():
    """GLOBAL_BENEFIT_SUPPORTS against SupportGems' last column, when the exported tables are here (data/ is not in git)."""
    import glob
    import json

    from builder.search.gems import GLOBAL_BENEFIT_SUPPORTS

    from pathlib import Path

    found = sorted(glob.glob(str(Path(__file__).resolve().parents[1] / "data" / "game-*" / "tables" / "SupportGems.json")))
    if not found:
        pytest.skip("no exported game tables")
    folder = found[-1].rsplit("SupportGems.json", 1)[0]
    load = lambda name: json.load(open(folder + name, encoding="utf-8"))
    support, skill, base = load("SupportGems.json"), load("SkillGems.json"), load("BaseItemTypes.json")
    flagged = {base[skill[row["SkillGem"]]["BaseItemType"]]["Name"] for row in support if row["_unnamed8"]}
    assert flagged == set(GLOBAL_BENEFIT_SUPPORTS)


def test_the_kalguuran_supports_are_the_game_files_runeforged_ones():
    """KALGUURAN_SUPPORTS against the supports whose base item carries the "runeforged" tag and that aren't Lineage
    (Olroth's Conviction and Hubris are), when the tables are here: the 7 poe2db and the user list."""
    import glob
    import json
    from pathlib import Path

    from builder.search.gems import KALGUURAN_SUPPORTS

    found = sorted(glob.glob(str(Path(__file__).resolve().parents[1] / "data" / "game-*" / "tables" / "SupportGems.json")))
    if not found:
        pytest.skip("no exported game tables")
    folder = found[-1].rsplit("SupportGems.json", 1)[0]
    load = lambda name: json.load(open(folder + name, encoding="utf-8"))
    support, skill, base, tags = load("SupportGems.json"), load("SkillGems.json"), load("BaseItemTypes.json"), load("Tags.json")
    tag = next(i for i, t in enumerate(tags) if t["Id"] == "runeforged")
    tagged = {base[b]["Name"]: row["IsLineage"] for row in support
              for b in (skill[row["SkillGem"]]["BaseItemType"],) if tag in base[b]["Tags"]}
    assert {name for name, lineage in tagged.items() if lineage} == {"Olroth's Conviction", "Olroth's Hubris"}
    assert {name for name, lineage in tagged.items() if not lineage} == set(KALGUURAN_SUPPORTS)
    assert len(KALGUURAN_SUPPORTS) == 7


def test_kalguuran_supports_are_limited_by_character_level():
    """KeywordPopups KalguuranSupportGemLimit: 1 from level 1, 2 from 17, ... 6 from 80, over every group together."""
    from types import SimpleNamespace

    from builder.search.gems import Gems, kalguuran_limit

    assert [kalguuran_limit(level) for level in (1, 16, 17, 33, 45, 64, 65, 79, 80, 100)] == [1, 1, 2, 3, 4, 4, 5, 5, 6, 6]
    gems = Gems.__new__(Gems)
    gems.build = SimpleNamespace(equipped={})
    gems.ctx = SimpleNamespace(level=20, gems={})
    group = lambda index, *names: {"index": index, "gems": [{"name": n, "support": True} for n in names]}
    groups = [group(0, "Fist Of Kalguur"), group(1, "Healing Runes"), group(2)]
    blocked = gems.used_supports(groups, 2)  # two held at level 20 (limit 2): no third, in any group
    assert {"Runic Infusion", "Scouring Flame", "Fist Of Kalguur", "Healing Runes"} <= blocked
    assert "Runic Infusion" in gems.used_supports(groups, 0)  # nor a swap within a holder (the cautious side)
    gems.ctx.level = 33
    assert gems.used_supports(groups, 2) == set()  # a normal support or a third Kalguuran one is fine at 33


def test_a_glory_skill_as_the_main_skill_is_used_as_often_as_the_build_makes_its_glory(engine):
    """PoB calculates a Glory skill at will; Assumptions.glory_main rates its uses from the Glory the build's OTHER sources
    build (models.glory_uses; MECHC74: its own hits never feed it, models.GLORY_OWN_SELF), as its trigger rate."""
    payload = make_payload(BuildRequest(main_skill="Hammer of the Gods"))
    skeleton = enumerate_skeletons(Context(payload), ["Hammer of the Gods"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    assert search.assumptions.main_skill() == "Hammer of the Gods"
    mods, notes = search.assumptions.wanted()
    note = next(n for n in notes if n["label"] == "Hammer of the Gods uses per second (Glory)")
    print(note["value"], "|", note["basis"])
    assert "every other source" in note["basis"] and note["value"] >= 0.0
    assert any(m.get("skill") == "Hammer of the Gods" and m.get("key") == "triggerRate" for m in mods)
    assert not any("cooldown allows" in n.get("basis", "") for n in notes)
    main = build.main_group()
    other = build.set_group(gems=[{"name": "Fireball", "level": 20, "quality": 0}], fullDPS=True)
    mods, notes = search.assumptions.wanted()
    note = next(n for n in notes if n["label"] == "Hammer of the Gods uses per second (Glory)")
    print(note["value"], "|", note["basis"])
    assert "every other source" in note["basis"] and note["value"] >= 0.0
    assert build.main_group()["index"] == main["index"] and search.assumptions.main_skill() == "Hammer of the Gods"
    build.remove_group(other["index"])


def test_every_cursed_line_template_parses_in_pob(engine):
    """The bridge stops a search on an assumption line PoB can't parse: "Enemies you Curse have 1% to Chaos
    Resistance" without its sign stopped every search task of gate 2b75b (GEAR4, POE2T619)."""
    texts = [text for _, text in models.CURSED_LINES]
    results = engine.call("parseLines", lines=texts)["results"]
    assert [r["line"] for r in results if not r["supported"]] == []


def test_a_curse_is_scaled_to_its_share_and_cast_by_hand_costs_time(engine):
    """MECH33: PoB counts a curse always up and the enemy Cursed with any curse. A skill-scoped "more Effect of your
    Curses" line reaches a curse gem, "Enemies you Curse take ..." is scaled like the Marked lines, and a curse cast by
    hand takes its cast time from the main skill."""
    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", ascendancies=["Deadeye"]))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    # (MECHC38: read with no assumptions, as the -100% check below sets only its own line: the boss's Chill on you, an
    # ActionSpeed assumption since MECHC38, moves FullDPS)
    build.call("setAssumptions", mods=[], fields=build.objective.fields)
    without = build.call("stats", fields=["FullDPS"])["FullDPS"]
    build.set_group(gems=[{"name": "Elemental Weakness", "level": 20, "quality": 0}], label="curse")
    build.call("setAssumptions", mods=[], fields=build.objective.fields)
    raw = build.call("stats", fields=["FullDPS"])["FullDPS"]
    assert raw > without  # PoB's always-up curse
    build.call("setAssumptions", mods=[models.line("1% more Effect of your Curses", -100, skill="Elemental Weakness")],
               fields=build.objective.fields)
    assert build.call("stats", fields=["FullDPS"])["FullDPS"] == pytest.approx(without, rel=1e-6)
    taken = "Enemies you Curse take 1% increased Damage"
    def dps(*scales):
        build.call("setAssumptions", mods=[models.line(taken, k) for k in scales], fields=build.objective.fields)
        return build.call("stats", fields=["FullDPS"])["FullDPS"]
    assert dps(50) > dps(1) > raw
    assert dps(50, -50) == pytest.approx(raw, rel=1e-6)
    search.assumptions.mods = None
    search.assumptions.apply()
    note = next(n for n in search.assumptions.active if n["label"].startswith("Elemental Weakness"))
    assert note["value"] == 1.0 and "takes" in note["basis"]
    assert build.call("stats", fields=["FullDPS"])["FullDPS"] < raw


def test_pounce_s_slam_and_its_carried_wolves_are_scaled_in_full_dps(engine):
    """MECH36 (the user, 11 Nov: "Yes, count it labelled", "Yes, they follow"): in a Pounce group in Full DPS, PoB counts
    Pounce's slam at its cooldown and one Wolf Companion (Summon Wolf), as SkillDPS entries. The Mark model counts those
    entries x its scales (Objective.entry_scales: the slam at one per Mark, the wolf x the carried count), linearly:
    PoB's own more-Damage lines weren't (POE2T450: +500% on the wolf read x12.7, -37.5% on the slam x0.595)."""
    payload = make_payload(BuildRequest(main_skill="Cross Slash"))
    skeletons = [s for s in enumerate_skeletons(Context(payload), ["Cross Slash"])[0] if s.weapon == "Talisman"]
    assert skeletons
    search = Search(engine, None, payload, skeletons[0].as_dict(), 0, full=True)
    search.setup(quests=False)
    build = search.build
    group = build.set_group(gems=[{"name": "Pounce", "level": 20, "quality": 0}], label="pounce")
    build.set_group(index=group["index"], fullDPS=True)
    search.assumptions.mods = None
    search.assumptions.apply()
    note = next(n for n in search.assumptions.active if n["label"].startswith("Predator's Mark"))
    scales = build.objective.entry_scales
    mark = note.get("full_dps") or {}
    assert mark["Pounce"] == pytest.approx(1.0)  # (Cross Slash consumes it: Pounce on its cooldown)
    # (MECHR63: a STALE pin since MECHR61's c088da98d) the wolves count at how many are ALIVE: carried in at their limit
    # (6), each dies at the rate the boss's hits kill a minion of its Life; 1.51 on this ungeared build (POE2T36950)
    assert 0 < mark["Summon Wolf"] < 6
    # (ROLES6, TRAIN186: a STALE pin since ROLES2's PRESS_MANA_FIT, merged with roles-1 76854f1b7) Pounce is a side skill
    # pressed on its cooldown, and its presses cost Mana: when the presses ask more than the income, each pressed row's
    # Full DPS entry is held to what the Mana pays (build.press_mana_fit, applied once after the Mark scales). This
    # ungeared build's income is short (fit 0.9729 on main 670dd6f9a, POE2T32577), so the counted scale is the Mark's x
    # that fit, never above it; the carried wolves' count isn't a press and isn't held.
    assert scales["Summon Wolf"] == mark["Summon Wolf"]
    assert 0 < scales["Pounce"] <= mark["Pounce"] + 1e-9
    stats = build.call("stats", fields=build.objective.fields)
    entries = {e["name"]: e["dps"] * (e.get("count") or 1) for e in stats["SkillDPS"]}
    print("PROBE", entries, scales)
    assert entries["Pounce"] > 0 and entries["Summon Wolf"] > 0
    counted = build.objective.dps(stats)
    build.objective.entry_scales = {}
    plain = build.objective.dps(stats)
    assert counted - plain == pytest.approx(
        (entries["Summon Wolf"] * (scales["Summon Wolf"] - 1) + entries["Pounce"] * (scales["Pounce"] - 1)) * build.objective.life_factor
        * build.objective.uptime_factor, rel=1e-6)


def _frost_bomb_beside(engine, main: str):
    """(FIXUP15) the MECH37 set-up: `main` as the main skill, a Frost Bomb group in Full DPS, the press round applied."""
    payload = make_payload(BuildRequest(main_skill=main))
    skeletons = enumerate_skeletons(Context(payload), [main])[0]
    search = Search(engine, None, payload, skeletons[0].as_dict(), 0, full=True)
    search.setup(quests=False)
    build = search.build
    group = build.set_group(gems=[{"name": "Frost Bomb", "level": 20, "quality": 0}], label="bomb")
    build.set_group(index=group["index"], fullDPS=True)
    search.assumptions.mods = None
    search.assumptions.apply()
    print("PROBE", main, build.objective.press_scales,
          [n["basis"] for n in search.assumptions.active if "pressed" in n["label"] or "time left" in n["label"]])
    return search, build


def _press_entries_add_up(build, scales: dict, main: str) -> dict:
    stats = build.call("stats", fields=build.objective.fields)
    entries = {models.press_key(e["name"], e.get("source")): e["dps"] * (e.get("count") or 1) for e in stats["SkillDPS"]}
    print("ENTRIES", entries)
    assert main in entries and "Frost Bomb" in entries
    counted = build.objective.dps(stats)
    build.objective.press_scales = {}
    plain = build.objective.dps(stats)
    # (every scaled entry, the skills' and their ailments' where they're the best source)
    assert plain - counted == pytest.approx(
        sum(dps * (1 - scales[key]) for key, dps in entries.items() if key in scales)
        * build.objective.life_factor * build.objective.uptime_factor, rel=1e-6)
    return {"counted": counted, "plain": plain}


def test_a_pressed_side_skill_leaves_a_cooldown_main_its_whole_rate_where_it_fits_the_idle_time(engine):
    """FIXUP15 (TRAIN188A's FIX REQUEST 1 to mech-r1; the old Cross Slash case of the test below was STALE, not an
    OVERCOUNT): on 1.0 Cross Slash is the Druid's Wolf skill with a 2 s cooldown (WolfCrossSlashPlayer: SkillType.Cooldown,
    cooldown = 2 at every level, storedUses 1; game-27491293 act_str.lua), so PoB's Speed is its cooldown's. MECHR47's
    d883eda1c (models.main_need, POE2_LEDGER_IDLE_MAIN): a cooldown-gated main needs only its own uses' time (Speed x its
    use time) and can't use the rest; the presses take the rest first, and the main's scale is min(1, its share / its
    need). So a Frost Bomb that fits in Cross Slash's idle time costs it nothing (scale 1.0), and the ledger says so."""
    search, build = _frost_bomb_beside(engine, "Cross Slash")
    scales = dict(build.objective.press_scales)
    thrown = any("thrown" in n["basis"] for n in search.assumptions.active if n["label"].startswith("Frost Bomb"))
    assert any(n["label"].startswith("Frost Bomb: pressed beside") for n in search.assumptions.active)
    assert 0 < scales["Frost Bomb"] <= (1.02 if thrown else 1)
    need = [n for n in search.assumptions.active if "its own uses need" in str(n.get("basis", ""))]
    assert need, "the ledger's note names the cooldown main's need (MECHR47)"
    assert 0 < scales["Cross Slash"] <= 1
    _press_entries_add_up(build, scales, "Cross Slash")


def test_a_pressed_non_main_skill_counts_at_its_real_use_in_full_dps(engine):
    """MECH37: PoB's Full DPS counts a pressed non-main skill as used nonstop beside the nonstop main skill. It counts at
    its cooldown (Frost Bomb), and the main skill loses the time its presses take (Objective.press_scales).
    (FIXUP15: the main is Boneshatter, which has no cooldown on 1.0 (BoneshatterPlayer: no cooldown in its levels,
    game-27491293 act_str.lua): Cross Slash became a 2 s cooldown Wolf skill, whose case is the test above.)"""
    search, build = _frost_bomb_beside(engine, "Boneshatter")
    scales = dict(build.objective.press_scales)
    # (RAMP7: a Frost Bomb thrown in the boss's arrival gap goes off at the fight's start: one use more than the steady
    # rate gives over the real fight, never more)
    thrown = any("thrown" in n["basis"] for n in search.assumptions.active if n["label"].startswith("Frost Bomb"))
    assert 0 < scales["Boneshatter"] < 1 and 0 < scales["Frost Bomb"] <= (1.02 if thrown else 1)
    assert any(n["label"].startswith("Frost Bomb: pressed beside") for n in search.assumptions.active)
    dps = _press_entries_add_up(build, scales, "Boneshatter")
    assert dps["counted"] < dps["plain"]


def test_withering_presence_withers_the_boss_in_your_presence(engine):
    """RULE_AUDIT #1 (MECH42): Withered from Withering Presence (the gem's frequency and 6 s duration, game files), read
    through the bridge's levelStats; before, only "chance to inflict Withered" lines counted."""
    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.build.set_group(gems=[{"name": "Withering Presence", "level": 20, "quality": 0}], label="presence")
    found = search.conditions.evidence()
    print("PROBE", found.get("multiplierWitheredStackCount"))
    value, basis = found["multiplierWitheredStackCount"][:2]
    assert 1 <= value <= 10 and "Withering Presence" in basis


def test_shocked_ground_reads_the_builds_shock_magnitude_but_not_crit_only_lines(engine):
    """MECH45 (FIX_QUEUE, the user's expectation): the bridge's shockMagnitude sums the main skill's Shock-magnitude
    modifiers for your Shocked Ground's Shock; a crit-only line (hits only) isn't counted."""
    build = spark_with(engine, []).build
    before = build.call("shockMagnitude")
    amulet = "\n".join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0",
                        "30% increased Magnitude of Shock you inflict",
                        "40% increased Magnitude of Shock you inflict with Critical Hits"])
    build.call("equip", slot="Amulet", raw=amulet, fields=[])
    after = build.call("shockMagnitude")
    assert after["inc"] - before["inc"] == 30 and after["max"] >= 20, (before, after)


def test_return_model_lines_parse_in_pob(engine):
    """MECHB1: the bridge stops a search on an assumption line PoB can't parse; the return model's two lines."""
    texts = ["1% more Damage", "1% more Damage against Enemies with Fully Broken Armour",
             "1% more Ignite Magnitude", "Gain 1% of Damage as Extra Fire Damage"]  # (MECHB35: HEAT_BONUS)
    results = engine.call("parseLines", lines=texts)["results"]
    assert [r["line"] for r in results if not r["supported"]] == []


def test_the_bridge_reports_a_hazards_first_half_second_penalty(engine):
    """MECHB2: the bridge reads "-80% damage if destroyed within 0.5 s by something other than you" from the scored stat
    set (PoB maps it to nothing) and models.hazard_early_model counts 80% less for Spearfield placed on the boss."""
    payload = make_payload(BuildRequest(main_skill="Spearfield"))
    skeleton = enumerate_skeletons(Context(payload), ["Spearfield"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    skills = search.build.call("activeSkills")["skills"]
    early = next(s for s in skills if s["name"] == "Spearfield").get("earlyHazard")
    assert early and early["kind"] == "hazard" and early["more"] == -80
    note = next(n for n in search.assumptions.active if n["label"].startswith("Spearfield: 80% less"))
    assert 0.15 < note["value"] < 0.5  # x0.2, or more with a rearm chance


def test_the_bridge_reports_a_skills_own_final_energy_penalty(engine):
    """MECHB4 (COVC6): Incinerate's active_skill_energy_generated_+%_final -98 (game files; PoB maps it to nothing) comes
    through activeSkills as energyFinal for models.energy_gain."""
    payload = make_payload(BuildRequest(main_skill="Incinerate"))
    skeleton = enumerate_skeletons(Context(payload), ["Incinerate"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    skills = search.build.call("activeSkills")["skills"]
    assert next(s for s in skills if s["name"] == "Incinerate").get("energyFinal") == -98


def test_the_boss_is_scored_with_its_own_resistances_not_pob_s_50(engine):
    """MECH50 (FIX_QUEUE RESEARCH8/9): resetConfig writes the boss preset's resistances (default the Arbiter of Ash,
    Cold -15%) instead of PoB's Pinnacle placeholder 50/50/50; a Cold hit build gains about (1 + 0.15) / 0.5 = x2.3
    less any Cold Penetration (PoB floors it at 0%, as the game does)."""
    from builder.search import bosses

    payload = make_payload(BuildRequest(main_skill="Ice Nova"))
    skeleton = enumerate_skeletons(Context(payload), ["Ice Nova"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    pob = {"enemyFireResist": 50, "enemyColdResist": 50, "enemyLightningResist": 50, "enemyChaosResist": 0}
    build.call("resetConfig", boss=pob)
    at_50 = build.call("stats", fields=FIELDS)["CombinedDPS"]
    pob_time = build.call("stats", fields=["enemySkillTime"])["enemySkillTime"]
    # MECHD5: the default is the invented worst-case pinnacle (Cold 45%: x1.1 over PoB's 50%), its hits included
    config = build.call("resetConfig")["input"]
    assert {k: config[k] for k in bosses.config_vars()} == pytest.approx(bosses.config_vars())
    assert config["enemyColdDamage"] > 0 and config["enemyColdResist"] == 45
    at_worst = build.call("stats", fields=FIELDS)["CombinedDPS"]
    assert at_50 > 0 and 1.0 < at_worst / at_50 < 1.15
    build.call("resetConfig", boss=bosses.config_vars("Arbiter of Ash"))
    at_ash = build.call("stats", fields=FIELDS)["CombinedDPS"]
    assert 1.5 < at_ash / at_50 <= 2.31
    # MECHD4: the preset's defence cadence reaches PoB's enemySkillTime (the Arbiter: PoB's 0.7 s, faster than its upper
    # bound on hits; the Bodach 0.6 s; the same boss Slow on all)
    ash_time = build.call("stats", fields=["enemySkillTime"])["enemySkillTime"]
    assert pob_time > 0 and ash_time == pytest.approx(pob_time, rel=1e-3)
    build.call("resetConfig", boss=bosses.config_vars("The Bodach"))
    bodach_time = build.call("stats", fields=["enemySkillTime"])["enemySkillTime"]
    assert bodach_time / pob_time == pytest.approx(600 / 700, rel=1e-3)
    build.call("resetConfig", boss=bosses.config_vars("Arbiter of Ash"))
    # MECHD4: the boss's Culling threshold reaches PoB's game constant (5% x Life / (Life + ES)); every reset puts the
    # preset's back (the Arbiter has no ES: PoB's 5)
    def cull():
        return float(engine.lua.run('return tostring(data.gameConstants["CullingStrikeUniqueThreshold"])', "cull")[0])
    assert cull() == 5
    build.call("resetConfig", boss=bosses.config_vars("Atziri, the Red Queen"))
    assert cull() == pytest.approx(bosses.cull_threshold("Atziri, the Red Queen")) and cull() < 4.7
    build.call("resetConfig", boss=pob)
    assert cull() == 5
    build.call("resetConfig")
    assert cull() == pytest.approx(bosses.cull_threshold(bosses.DEFAULT))  # the worst case: Atziri's 33% ES share


def test_a_unique_granting_a_remnant_source_is_tried_for_real_in_the_gear_round(engine):
    """SEARCH3: every Shaman of the Explosive Transmutation request scored 0 in POE2T733. The explosion's trigger rate
    comes from the build's Remnant sources, and the gear what-if can see neither The Hollow Mask's granted Wildwood's
    Gifts nor the rate it brings: it scored the mask below the bare build (probe POE2T738). Gear.assumption_trials equips
    it for real, settles (the main group then calculates the Transmutation Explosion) and keeps it."""
    import json

    from builder import ROOT

    body = json.loads((ROOT / "benchmarks/user_requests/et_acolyte_shaman.json").read_text(encoding="utf-8"))
    payload = make_payload(BuildRequest.model_validate(body))
    payload["unique_prices"] = {"The Hollow Mask": [0.01, 50]}
    skeleton = next(s for s in enumerate_skeletons(Context(payload), ["Explosive Transmutation"])[0]
                    if s.ascendancy == "Shaman" and "Wand + Focus" in s.label)
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    before = build.score
    assert build.objective.dps(build.stats) == 0  # no Remnant source yet
    assert search.gear.assumption_trials(float("inf"))
    assert build.equipped["Helmet"].name == "The Hollow Mask" and build.score > before
    assert build.objective.dps(build.stats) > 0
    group = build.main_group()
    assert group["skills"][group["mainActiveSkill"] - 1]["name"] == "Transmutation Explosion"


def test_the_bridge_reports_a_skills_total_cast_time_addition(engine, monkeypatch):
    """MECHB6 (AUDIT17 A17-1): Comet's "+1 second to Total Cast Time" (total_cast_time_+_ms 1000, game files; PoB's
    TotalCastTime) comes through activeSkills as totalTimeAdded, which the Energy cost counts double (models.energy_cost)."""
    from builder.pob import data10

    # (FIXUP11: the engine runs on the data it booted with: over the approved 1.0 overlay Comet is castTime 2.4 with no
    # total_cast_time_+_ms, overlay act_int.lua CometPlayer, whatever POE2_RULES says)
    overlay = data10.active()
    monkeypatch.setenv("POE2_RULES", "0.5")  # (0.5's 1 s + 1 s; R10 MECHBC1: 1.0's 2.4 s, models.CAST_TIME_10)
    payload = make_payload(BuildRequest(main_skill="Comet"))
    skeleton = enumerate_skeletons(Context(payload), ["Comet"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    skills = search.build.call("activeSkills")["skills"]
    comet = next(s for s in skills if s["name"] == "Comet")
    if overlay:
        assert not comet.get("totalTimeAdded") and comet["castTime"] == pytest.approx(2.4)
        assert models.energy_cost(models.Skill.of(comet)) == pytest.approx(100 * comet["castTime"])
        return
    assert comet.get("totalTimeAdded") == pytest.approx(1.0)
    assert models.energy_cost(models.Skill.of(comet)) == pytest.approx(100 * comet["castTime"] + 200)


def test_the_bridge_reports_the_calculated_stat_set_and_a_groups_hit_fields(engine):
    """MECHB7 (COVE8's bridge requests): activeSkills gives each skill the label of the stat set PoB calculates
    (models.Skill.stat_set), and useRates gives a group's HitChance, CritChance, HeavyStunBuildupAvg and per-type
    averages (models.HEAVY_STUN_GROUP_FIELDS) for a side skill's own output."""
    payload = make_payload(BuildRequest(main_skill="Comet"))
    skeleton = enumerate_skeletons(Context(payload), ["Comet"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    skills = search.build.call("activeSkills")["skills"]
    comet = next(s for s in skills if s["name"] == "Comet")
    assert comet.get("statSet") == "Comet" and models.Skill.of(comet).stat_set == "Comet"
    index = search.build.main_group()["index"]
    rate = search.build.call("useRates", indices=[index])["rates"][0]
    assert rate["HitChance"] > 0 and "CritChance" in rate
    assert rate.get("ColdHitAverage", 0) > 0 or rate.get("FireHitAverage", 0) > 0


def test_apocalypses_disasters_count_through_full_dps(engine):
    """MECHB8 (engine probe POE2T1012-1014): Apocalypse's Hailstorm, Meteor and Crash Lightning sit in the granted skill's
    own group, which PoB leaves out of Full DPS: their trigger rates alone moved nothing until the group was added."""
    from builder.request.schema import Choices

    payload = make_payload(BuildRequest(main_skill="Volcano", ascendancies=["Shaman"],
                                        require=Choices(skills=["Apocalypse"])))
    skeleton = enumerate_skeletons(Context(payload), ["Volcano"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("allocate", add=[28745], fields=[])  # Bringer of the Apocalypse: "Grants Skill: Apocalypse"
    search.assumptions.apply()
    skills = build.call("activeSkills")["skills"]
    group = next(s["group"] for s in skills if s["name"] == "Meteor")
    assert {s["name"] for s in skills if s["group"] == group} >= {"Apocalypse", "Hailstorm", "Meteor", "Crash Lightning"}
    assert group in search.assumptions.extra_groups
    stats = build.call("stats", fields=["CombinedDPS", "FullDPS"])
    assert stats["FullDPS"] > 2 * stats["CombinedDPS"]


def test_doedres_witchtoads_count_in_full_dps_at_their_curse_areas_share(engine, monkeypatch):
    """MECHB8 (engine probes POE2T1015-1016): PoB rates Dark Consequences at castTime x 0.25 (4 a second) in the curse's
    group, outside Full DPS; the toad model puts the group in it, and a trigger rate r gives 4r explosions a second.
    (RAMP5: the toads read at the curse's STEADY share here, fight_ramp off: RAMP2's 32e4aae2 (family 7) puts a hand-cast
    curse at its real-fight mean, its first cast landing one cast + delay in, which lowers the toads a little; that
    reading is fight_ramp's, tested in tests/test_ramp1_fight.py.)
    (TRAIN 170: MECHB116's 6d7a43fe (the one rule) reads the toads at the curse's on_boss, its share x MECH114's stay in
    the cursed area; the counts below are the row "the boss standing still" (stay 1, MECH114's curse_zone_walk held at
    x1), and the end checks the boss's own walk-out lowers them: POE2T15604 read 2.470 = 3.333 x 0.741)"""
    from builder.search import fight_ramp

    monkeypatch.setattr(fight_ramp, "ON", False)
    monkeypatch.setattr(models, "curse_zone_walk", lambda use, zone, stats: replace(use, zone=zone))
    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("addSkillGroup", text="Despair 20/0 1\nDoedre's Undoing 1/0 1")
    group = build.groups()[-1]["index"]
    search.assumptions.apply()
    assert group in search.assumptions.extra_groups
    assert build.minion_died[0] == pytest.approx(4 / 1.2)  # a hand-cast curse kept up: 4 live toads, ~1.2 s each (R44-13)
    stats = build.call("stats", fields=["CombinedDPS", "FullDPS"])
    assert stats["FullDPS"] > 2 * stats["CombinedDPS"]
    build.call("setAssumptions", mods=models.trigger_rate(models.DARK_CONSEQUENCES, 0.5), fields=[])
    names = [s["name"] for s in build.groups()[-1]["skills"]]
    half = build.call("setGroup", index=group, main=True, mainActiveSkill=names.index(models.DARK_CONSEQUENCES) + 1,
                      fields=["HitTime"])["stats"]
    assert half["HitTime"] == pytest.approx(0.5)  # 2 explosions a second at half the share
    still = build.minion_died[0]
    monkeypatch.undo()  # MECH114's walk-out back on (fight_ramp too): the toads fall with the boss's stay
    search.assumptions.apply()
    assert 0 < build.minion_died[0] < still


def test_hayoxis_annihilation_counts_in_full_dps_and_its_curse_isnt_charged_as_a_press(engine, monkeypatch):
    """MECHB29 (probes POE2T1146-1148): PoB gives Annihilation no rate (0); the model's trigger rate (2 eruptions per 7 s,
    6 hits each) gives PoB that many hits; its curse's group in Full DPS isn't charged again by press_model (before, a
    second pass charged Despair at its 2 s cooldown, 2 s a cast, and Spark fell to 0).
    (TRAIN 170: MECH143's 420b3d26 (and MECHB116's copy, the one rule) lands Annihilation's hits only while the boss is
    still in the 1.7 m column 7 s on (models.annihilation_landing); the rate below is the row "the boss standing still"
    (the landing held at x1), and the end checks the boss's moves lower it: POE2T15604 read 0.651 = 1.714 x 0.380)"""
    monkeypatch.setattr(models, "annihilation_landing", lambda boss, moves="exponential": (1.0, ""))
    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    pay_mana(search)  # (TRAIN176G, the manager 08:16: this bare build is Mana-short; MODEL17 913357d4e / MODEL16
    #                   d01bbf6d5 rightly cut it to the uses its Mana pays: the test's point is the curse's press and Annihilation's rate, at full use)
    build = search.build
    build.call("addSkillGroup", text="Despair 20/0 1\nHayoxi's Fulmination 1/0 1")
    group = build.groups()[-1]["index"]
    search.assumptions.apply()
    search.assumptions.apply()  # (the second pass sees the group in Full DPS)
    assert group in search.assumptions.extra_groups
    scales = build.objective.press_scales
    assert "Despair" not in scales
    # (TIME3: with the player-time ledger, main_time_only may set Spark's scale to its own time lines summed, not
    # multiplied (models.player_time_ledger; MAIN_TIME the same number): that is no press charge. Before MECHB29 the
    # curse's press left Spark at 0)
    assert scales.get("Spark", 1.0) == pytest.approx(scales.get(models.MAIN_TIME, 1.0)) and scales.get("Spark", 1.0) > 0.9
    stats = build.call("stats", fields=["FullDPS", "SkillDPS"])
    dps = {e["name"]: e["dps"] for e in stats["SkillDPS"]}
    assert dps["Annihilation"] > 0 and dps["Spark"] > 0
    rate = next(m for m in search.assumptions.mods if m.get("skill") == models.ANNIHILATION and m.get("key") == "triggerRate")
    assert rate["value"] == pytest.approx(2 / 7 * 6, abs=1e-3)
    monkeypatch.undo()  # the landing share back on
    search.assumptions.apply()
    landed = next(m for m in search.assumptions.mods if m.get("skill") == models.ANNIHILATION and m.get("key") == "triggerRate")
    assert 0 < landed["value"] < 2 / 7 * 6


def test_a_side_orb_of_storms_rate_is_published_on_the_build_for_its_remnants(engine):
    """MECHB29 (the manager 21:40, for MECH-C's orb_remnants): rate_presses puts the pressed side Orb's Orbs a second
    (models.orbs_per_second, the rate press_model scores) on build.orb_presses, {skill: (Orbs/s, how)}; none without it."""
    from builder.request.schema import Choices
    from builder.search.assumptions import pressed_group

    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"], level=90,
                                        require=Choices(skills=["Orb of Storms"])))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    search.assumptions.rate_presses()
    orb = next(g["index"] for g in build.groups() if any(x["name"] == models.ORB_OF_STORMS for x in g["gems"]))
    build.call("setGroup", index=orb, fullDPS=False, fields=[])
    search.assumptions.rate_presses()
    assert build.orb_presses == {}
    build.call("setGroup", index=orb, fullDPS=True, fields=[])
    search.assumptions.rate_presses()
    groups = build.call("groups")
    main = groups["mainSocketGroup"]
    pressed = {g["index"] for g in groups["groups"] if g["index"] != main and pressed_group(g, build.ctx.gems)}
    rates = build.call("useRates", indices=sorted(pressed | {main}))["rates"]
    rate, how = build.orb_presses[models.ORB_OF_STORMS]
    # (TRAIN191, for roles-17's 595a4baad; AUDIT110, real PoB POE2T37347 / 37348) This bare build pays for 19% of its
    # Sparks, and a cast nobody paid for fires no bolt, so the Orb lives out its whole duration and is then cast again:
    # 1 / (12.0 s + a 1.24 s cast) = 0.0755 a second
    orb_rate = next(r for r in rates if r["name"] == models.ORB_OF_STORMS)
    assert "orbs_per_second" in how and rate == pytest.approx(1 / (orb_rate["duration"] + models.press_action(orb_rate)), rel=1e-3)
    pay_mana(search)  # (what this test is about: a build that pays, so Spark's casts end each Orb before its 12 s)
    search.assumptions.rate_presses()
    rates = build.call("useRates", indices=sorted(pressed | {main}))["rates"]
    rate, how = build.orb_presses[models.ORB_OF_STORMS]
    assert rate > 1 / 12.8 and "orbs_per_second" in how
    # (MECHB44: the near casts at the share the build stands in the Orb's radius, the user's in-game test)
    stand = search.assumptions.orb_stand(rates, main)
    assert 0 < stand[0] <= 1 and "radius" in stand[1]
    assert rate == pytest.approx(sum(models.orbs_per_second(rates, main, pressed, near=stand).values()), rel=1e-6)
    # (MECHB30, the manager 21:40's second half, now that MECHC25's orb_remnants is on main: it reads this rate, one
    # Remnant per Orb, not its own timer-only cycle)
    from builder.search.assumptions import orb_remnants
    skill = next(s for s in build.call("activeSkills")["skills"] if s["name"] == models.ORB_OF_STORMS)
    remnants, remnant_how = orb_remnants(build, skill)
    # (MECHC69, A41-33: the boss walking out of the Orb's reach lengthens its life, orb_stay; the cycle's rate the
    # standing-still row)
    from builder.search.assumptions import orb_stay
    from builder.search import bosses
    row = build.call("useRates", indices=[models.Skill.of(skill).group])["rates"][0]
    assert remnants == pytest.approx(orb_stay(rate, row, {"_boss": bosses.DEFAULT})[0])
    assert remnants < rate and "orbs_per_second" in remnant_how and f"the boss standing still {rate:.3f}" in remnant_how


def test_the_bridge_rates_each_ancestral_spirit_type_and_puts_pobs_choice_back(engine):
    """MECHB29 (probe POE2T1165): Answered Call adds the Ancestral Spirits group; PoB counts its first type only (one
    Turtle in Full DPS); bridge.minionTypes rates all four and leaves PoB's choice as it was."""
    payload = make_payload(BuildRequest(main_skill="Shockwave Totem", ascendancies=["Warbringer"], level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Shockwave Totem"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("allocate", add=[39411], fields=[])  # Answered Call
    group = next(s["group"] for s in build.call("activeSkills")["skills"] if s["name"] == models.ANCESTRAL_SPIRITS)
    # (SEARCH28: the totem's skeleton now holds a weapon it can use, so Shockwave Totem itself deals damage in Full DPS;
    # before, on a Wand + Shield, it dealt 0 and the whole Full DPS was the spirit's. The spirit's part is the rise)
    totem = build.call("stats", fields=["FullDPS"])["FullDPS"]
    build.call("setGroup", index=group, fullDPS=True, fields=[])
    before = build.call("stats", fields=["FullDPS"])["FullDPS"]
    types = build.call("minionTypes", index=group)["types"]
    assert len(types) == 4 and all(t["CombinedDPS"] > 0 for t in types)
    assert {t["id"] for t in types} >= {"AncestralSpiritTurtle", "AncestralSpiritHulk"}
    assert before - totem == pytest.approx(types[0]["CombinedDPS"])  # (PoB's Full DPS: one spirit of its first type)
    assert build.call("stats", fields=["FullDPS"])["FullDPS"] == pytest.approx(before)  # (its choice put back)


def test_a_second_dark_effigy_doubles_vile_effusions_damage(engine):
    """MECHB8 (engine probe POE2T1018): Vile Effusion carries no ActiveTotemLimit; the bridge reports Dark Effigy's, and
    the totem count model counts each totem placed."""
    payload = make_payload(BuildRequest(main_skill="Dark Effigy", ascendancies=["Lich"]))
    skeleton = enumerate_skeletons(Context(payload), ["Dark Effigy"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    effigy = next(s for s in build.call("activeSkills")["skills"] if s["name"] == "Dark Effigy")
    assert effigy["totemLimit"] == 1
    search.assumptions.apply()
    one = build.call("stats", fields=["TotalDPS"])["TotalDPS"]
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    main = next(s for s in found if s.name == "Vile Effusion")
    mods = [models.line("+1 to maximum number of Summoned Totems", 1.0)] + models.totem_count_model(
        [replace(s, totem_limit=2) if s.name == "Dark Effigy" else s for s in found], main)[0]
    build.call("setAssumptions", mods=search.assumptions.mods + mods, fields=[])
    assert next(s for s in build.call("activeSkills")["skills"] if s["name"] == "Dark Effigy")["totemLimit"] == 2
    assert build.call("stats", fields=["TotalDPS"])["TotalDPS"] == pytest.approx(2 * one, rel=0.02)


def test_a_boss_takes_half_the_slow(engine):
    """Unique bosses take 50% less Slow (KeywordPopups "Slow"; MonsterUnique11). PoB adds SlowEffectOnSelf MORE -50 to
    its boss presets but never reads it, and adds a configured Chill twice: a 30% Chill made the boss hit 60% less often
    (survival overstated); the bridge's actionSpeedMod now counts it once, at 15%. Slows multiply (MECHD2)."""
    from builder.search import bosses

    engine.call("newBuild")
    plain = engine.call("setConfig", vars={"conditionEnemyChilled": False}, fields=["enemySkillTime"])["stats"]
    chilled = engine.call("setConfig", vars={"conditionEnemyChilled": True, "conditionEnemyChilledEffect": 30},
                          fields=["enemySkillTime"])["stats"]
    slow = 0.30 * bosses.PRESETS[bosses.DEFAULT].slow_taken
    assert chilled["enemySkillTime"] == pytest.approx(plain["enemySkillTime"] / (1 - slow), rel=1e-3)
    engine.call("setConfig", vars={"conditionEnemyChilled": False, "conditionEnemyChilledEffect": False})

def test_freeze_stops_the_boss_for_its_share_not_a_steady_70_percent(engine):
    """MECH55 (MECHD3's note): PoB's Freeze is a steady -70% action speed on the boss whenever the Frozen box is on. With
    the resolver's share (mechFreezeShare) the bridge counts it as a stop for that share: speed x (1 - share)."""
    from builder.search import conditions

    engine.call("newBuild")
    plain = engine.call("setConfig", vars={"conditionEnemyFrozen": False}, fields=["enemySkillTime"])["stats"]
    pob = engine.call("setConfig", vars={"conditionEnemyFrozen": True}, fields=["enemySkillTime"])["stats"]
    assert pob["enemySkillTime"] == pytest.approx(plain["enemySkillTime"] / 0.3, rel=1e-3)  # (PoB's row, no share)
    shared = engine.call("setConfig", vars={conditions.FREEZE_SHARE_INPUT: 0.2}, fields=["enemySkillTime"])["stats"]
    assert shared["enemySkillTime"] == pytest.approx(plain["enemySkillTime"] / 0.8, rel=1e-3)
    engine.call("setConfig", vars={"conditionEnemyFrozen": False, conditions.FREEZE_SHARE_INPUT: False})


def test_cat_o_nine_tails_takes_life_above_low_life_out_of_max_hit(engine):
    """MECHC8: PoB parses "Life Recovery other than Flasks cannot Recover Life to above Low Life" to nothing; the bridge
    flags it (LowLifeRecoveryCap) and objective.prepare counts only Low Life's 35% of Life in max hit taken."""
    from builder.search.objective import Objective

    search = spark_with(engine, [])
    build = search.build
    fields = ["LowLifeRecoveryCap", "Life", "Darkness", "PhysicalMaximumHitTaken", "PhysicalTotalHitPool"]
    assert not build.call("stats", fields=fields).get("LowLifeRecoveryCap")
    belt = "\n".join(["Rarity: Unique", "Cat O' Nine Tails", "Utility Belt", "Implicits: 1", "Has 2 Charm Slot",
                      "+200 to maximum Life", "Life Recovery other than Flasks cannot Recover Life to above Low Life"])
    build.call("equip", slot="Belt", raw=belt, fields=[])
    stats = build.call("stats", fields=fields)
    assert stats["LowLifeRecoveryCap"] == 1
    raw, pool, life = stats["PhysicalMaximumHitTaken"], stats["PhysicalTotalHitPool"], stats["Life"]
    adjusted = Objective.prepare(dict(stats))
    assert adjusted["PoBPhysicalMaximumHitTaken"] == raw
    assert adjusted["PhysicalMaximumHitTaken"] == pytest.approx(raw * (pool + stats.get("Darkness", 0) - 0.65 * life) / pool)


def test_heartbound_damage_reaches_pobs_degen_recovery_and_the_life_flask(engine):
    """MECHC9: Heartbound Loop's damage on Minion Death goes to PoB as "N Physical Damage taken per second"; PoB's
    TotalBuildDegen carries it to objective.boss_recovery, and the bridge's chargeGain sends its Life share (lifeDegen)
    to flasks.full_pool_cap."""
    from builder.search import models

    search = spark_with(engine, [])
    build = search.build
    before = build.call("stats", fields=["TotalBuildDegen"]).get("TotalBuildDegen") or 0
    build.call("setAssumptions", mods=search.assumptions.mods + [models.line("1 Physical Damage taken per second", 300.0)],
               fields=[])
    after = build.call("stats", fields=["TotalBuildDegen", "PhysicalTakenDotMult"])
    # (MECHC37: x PoB's Physical damage-over-time multiplier: the boss's average Shock on you, DamageTaken INC, raises
    # damage over time too; KeywordPopups Shock: "take 20% increased damage")
    assert after["TotalBuildDegen"] - before == pytest.approx(300.0 * after["PhysicalTakenDotMult"], rel=0.05)
    assert after["PhysicalTakenDotMult"] > 1.0  # (the default boss Shocks this bare build: more than 1)
    assert build.call("chargeGain")["lifeDegen"] > 0
    build.call("setAssumptions", mods=search.assumptions.mods, fields=[])


def test_jiquanis_thesis_line_reaches_pobs_own_flag_and_its_socketed_halves_dont(engine):
    """MECHC9, A12-2: "Increases and Reductions to Movement Speed also apply to Energy Shield Recharge Rate" (Jiquani's
    Thesis, boots Soul Core). The pinned PoB parses the whole line (ModParser: MovementSpeedAppliesToEnergyShieldRecharge;
    CalcDefence copies each Movement Speed INC to Energy Shield Recharge), so the full line counts a +30% Movement Speed
    as +30% Recharge Rate. Socketed, PoB's UpdateRunes parses the Soul Core's two halves apart, and neither parses: the
    model (models.jiquani_model) hands PoB the whole line."""
    search = spark_with(engine, [])
    build = search.build
    base = ["Rarity: Rare", "Test Stride", "Straw Sandals", "Implicits: 0", "+60 to maximum Energy Shield",
            "30% increased Movement Speed"]

    def recharge(lines):
        build.call("equip", slot="Boots", raw=chr(10).join(lines), fields=[])
        return build.call("stats", fields=["EnergyShieldRecharge"])["EnergyShieldRecharge"]

    plain = recharge(base)
    flat = recharge(base + ["30% increased Energy Shield Recharge Rate"])
    whole = recharge(base + ["Increases and Reductions to Movement Speed also apply to Energy Shield Recharge Rate"])
    assert plain > 0 and whole == pytest.approx(flat, abs=0.11)
    socketed = recharge(["Rarity: Rare", "Test Stride", "Straw Sandals", "Sockets: S", "Rune: Jiquani's Thesis",
                         "Implicits: 0", "+60 to maximum Energy Shield", "30% increased Movement Speed"])
    assert socketed == pytest.approx(plain)  # (PoB alone: the two halves parse to nothing)
    from builder.search import models

    texts = [e["text"] for e in build.call("sourceLines")["lines"]]
    mods, notes = models.jiquani_model(texts)
    assert mods and "Recharge" in notes[0]["label"]
    build.call("setAssumptions", mods=search.assumptions.mods + mods, fields=[])
    assert build.call("stats", fields=["EnergyShieldRecharge"])["EnergyShieldRecharge"] == pytest.approx(flat, abs=0.11)
    build.call("setAssumptions", mods=search.assumptions.mods, fields=[])


def test_critical_hit_chance_that_cannot_be_rerolled_drops_lucky_crit(engine):
    """MECH53 (an OVERCOUNT): "Your Critical Hit Chance cannot be Rerolled" (Maligaro's Virtuosity) stops anything making
    Critical Hit Chance Lucky, Unlucky, Bifurcated or Inevitable (KeywordPopups RerollCrit). PoB leaves the line unparsed and
    keeps its Lucky crit; the bridge answers false for the three flags on the player's mod stores while it's equipped."""
    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", ascendancies=["Deadeye"]))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    fields = ["CritChance"]

    def wear(slot: str, base: str, lines: list[str]) -> float:
        raw = "\n".join(["Rarity: Rare", "Test " + slot, base, "Implicits: 0", *lines])
        return build.call("equip", slot=slot, raw=raw, fields=fields)["stats"]["CritChance"]

    plain = wear("Gloves", "Fine Bracers", [])
    lucky = wear("Amulet", "Stellar Amulet", ["Your Critical Hit Chance is Lucky"])
    assert 0 < plain < lucky  # PoB's Lucky crit
    p = plain / 100
    assert lucky == pytest.approx(100 * (1 - (1 - p) ** 2), rel=1e-3)
    held = wear("Gloves", "Fine Bracers", ["Your Critical Hit Chance cannot be Rerolled"])
    assert held == pytest.approx(plain)
    # off again with the line gone
    assert wear("Gloves", "Fine Bracers", []) == pytest.approx(lucky)


def test_either_flask_keeps_pobs_using_flask_lines_on(engine):
    """MECHC10 (task 1): PoB sets UsingFlask while ANY flask slot is active, so a "during any Flask Effect" line survives
    one of two part-time flasks switched off; weigh_uptimes, switching one slot off at a time, never sees it drop.
    flasks.shared_flag_factor takes the both-off case back in (here each flask adds nothing of its own)."""
    from builder.search import flasks

    build = spark_with(engine, []).build
    amulet = chr(10).join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0",
                           "40% increased Damage during any Flask Effect"])
    life = chr(10).join(["Rarity: Normal", "Ultimate Life Flask", "Item Level: 82", "Implicits: 0"])
    mana = chr(10).join(["Rarity: Normal", "Ultimate Mana Flask", "Item Level: 82", "Implicits: 0"])
    build.call("equip", slot="Amulet", raw=amulet, fields=[])
    dps = lambda: build.call("stats", fields=["CombinedDPS"])["CombinedDPS"]

    def flasks_on(one: bool, two: bool) -> float:
        build.call("equip", slot="Flask 1", raw=life, active=one, fields=[])
        build.call("equip", slot="Flask 2", raw=mana, active=two, fields=[])
        return dps()

    both = flasks_on(True, True)
    assert both > 0
    one_off, two_off, none = flasks_on(False, True) / both, flasks_on(True, False) / both, flasks_on(False, False) / both
    assert one_off == pytest.approx(1.0) and two_off == pytest.approx(1.0)  # the other flask keeps the line
    assert none < 0.95  # the line goes only with both off
    factor, note = flasks.shared_flag_factor([0.5, 0.5], [one_off, two_off], none)
    assert factor == pytest.approx(0.75 + 0.25 * none) and factor < 1.0 and "75%" in note


def test_unbound_buff_lines_parse_and_count_only_while_unbound(engine, monkeypatch):
    """MECHC10: Unbound Avatar's three buff stats (PoB maps none) reach PoB as lines under Condition:Unbound (the
    bridge's `pob` condition): 40% more Elemental Damage and 80% more Shock chance while the "Are you Unbound?" box is
    on, nothing while it's off."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10: 0.5's buff; 1.0.0 line 807 is tests/test_r10_mechbc1_pob.py)
    from builder.search import models

    search = spark_with(engine, [])
    build = search.build
    mods, notes = models.unbound_model(["Grants Skill: Unbound Avatar"])
    assert len(mods) == 4 and "while Unbound" in notes[0]["value"]
    fields = ["CombinedDPS", "ShockChancePerHit"]
    plain = build.call("stats", fields=fields)
    build.call("setAssumptions", mods=search.assumptions.mods + mods, fields=[])
    off = build.call("stats", fields=fields)
    assert off["CombinedDPS"] == pytest.approx(plain["CombinedDPS"])
    build.set_config({"Unbound": True})
    on = build.call("stats", fields=fields)
    assert on["CombinedDPS"] > off["CombinedDPS"] * 1.3
    if 0 < off.get("ShockChancePerHit", 0) < 50:
        # (MECH86: this branch first ran once the bridge built ShockChancePerHit, which PoB never writes. Spark's Shock
        # chance is damage-based (CalcOffence 5613-5633: hit damage / threshold), so Unbound's 40% more Elemental Damage
        # raises it too: x 1.8 x 1.4; probe POE2T4080: 0.0434 -> 0.1090, x2.51)
        assert on["ShockChancePerHit"] == pytest.approx(off["ShockChancePerHit"] * 1.8 * 1.4, rel=0.02)
    build.set_config({"Unbound": False})
    build.call("setAssumptions", mods=search.assumptions.mods, fields=[])


def test_a_one_totem_support_holds_pobs_ailment_stacks_to_one_totem(engine):
    """AUDIT24 A24-3 (MECHB11): PoB multiplies a totem skill's ailment stacks by its ActiveTotemLimit (CalcOffence 5264).
    With Cirel's Cultivation ("Supported Skills can only have one active Totem") and +1 totem, the model's
    ActiveTotemLimit line holds the calculated skill's count to 1, and the bridge's read leaves the line out: the model
    reads 2 on the next pass too (no loop)."""
    payload = make_payload(BuildRequest(main_skill="Dark Effigy", ascendancies=["Lich"]))
    skeleton = enumerate_skeletons(Context(payload), ["Dark Effigy"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("addSkillGroup", text="Dark Effigy 20/0 1\nCirel's Cultivation 1/0 1")
    group = build.groups()[-1]["index"]
    plus = [models.line("+1 to maximum number of Summoned Totems", 1.0)]
    build.call("setAssumptions", mods=plus, fields=[])
    names = [s["name"] for s in build.groups()[-1]["skills"]]
    flagged = None
    for k, name in enumerate(names):
        build.call("setGroup", index=group, main=True, mainActiveSkill=k + 1, fields=["ActiveTotemLimit"])
        found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
        skill = next(s for s in found if s.group == group and s.name == name)
        print(name, skill.ailment_totems, skill.support_stats.get(models.TOTEM_ONE_STAT))
        if skill.ailment_totems and models.number(skill.ailment_totems.get("limit")) > 1:
            flagged = (k, skill, found)
    assert flagged, "no totem-flagged skill with a limit above 1"
    k, skill, found = flagged
    build.call("setGroup", index=group, main=True, mainActiveSkill=k + 1, fields=[])
    before = build.call("stats", fields=["ActiveTotemLimit"])["ActiveTotemLimit"]
    assert before == 2
    mods, notes = models.totem_count_model(found, skill)
    assert mods and mods[0]["value"] == -1 and notes[0]["value"] == 1
    build.call("setAssumptions", mods=plus + mods, fields=[])
    assert build.call("stats", fields=["ActiveTotemLimit"])["ActiveTotemLimit"] == 1
    again = next(s for s in build.call("activeSkills")["skills"] if s.get("group") == group and s["name"] == skill.name)
    assert again["ailmentTotems"]["limit"] == 2  # (its own line left out: the same line next pass)
    assert next(s for s in build.call("activeSkills")["skills"] if s["name"] == "Dark Effigy"
                and s.get("group") == group)["totemLimit"] == 2


def test_the_kings_adds_supply_detonate_dead_its_corpses(engine, monkeypatch):
    """AUDIT24 A24-1 and the add-kill probe (MECHB11): against the King in the Mists (MECHD1's Kills: one add per 25 s
    for 43% of the fight), the adds' kill rate reaches the models (build.kills) and supplies corpses (LOW, UNVERIFIED
    whether totems leave one); against the default lone boss, none."""
    from builder.search import bosses

    payload = make_payload(BuildRequest(main_skill="Detonate Dead"))
    skeleton = enumerate_skeletons(Context(payload), ["Detonate Dead"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    search.assumptions.apply()
    lone = next(n for n in search.assumptions.active if n["label"].startswith("Corpses per second"))
    assert lone["value"] == 0 and build.kills[0] == 0
    monkeypatch.setattr(bosses, "DEFAULT", "The King in the Mists")
    search.assumptions.apply()
    rate = bosses.kills_per_second("The King in the Mists")[0]
    assert build.kills[0] == pytest.approx(rate) and rate == pytest.approx(2 * 0.43 / 25)  # (MECHB81, R74-1: 2 a wave)
    king = next(n for n in search.assumptions.active if n["label"].startswith("Corpses per second"))
    assert king["value"] == pytest.approx(rate, rel=1e-3) and "UNVERIFIED" in king["basis"]
    print("King corpses", king, build.call("stats", fields=["TotalDPS", "FullDPS"]))
def test_icestorm_cannot_chill(engine):
    """MECH54 (an OVERCOUNT): Icestorm's cold_damage_cannot_chill (its GrantedEffectStatSets implicit stat) has no PoB
    SkillStatMap entry, so PoB Chilled with it. The bridge maps it to ColdCannotChill (CalcOffence canDoAilment)."""
    payload = make_payload(BuildRequest(main_skill="Icestorm", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Icestorm"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    raw = chr(10).join(["Rarity: Rare", "Test Amulet", "Stellar Amulet", "Implicits: 0", "5000% increased Cold Damage"])
    stats = search.build.call("equip", slot="Amulet", raw=raw,
                              fields=["ChillChanceOnHit", "ColdHitAverage", "EnemyAilmentThreshold", "ChillHitDamage"])["stats"]
    assert stats["ColdHitAverage"] > stats["EnemyAilmentThreshold"] / 100  # PoB would Chill this hit
    assert stats["ChillChanceOnHit"] == 0
    assert stats["ChillHitDamage"] == 0  # (the bridge's Chill-able total skips a type that can't Chill)


def test_the_chill_able_hit_counts_every_type_allowed_to_chill(engine):
    """MECH54, AUDIT25 A25: the bridge's ChillHitDamage is PoB's sum for Chill: the cold hit, plus another type once a
    line lets it Chill ("Your Physical Damage can Chill" sets PhysicalCanChill, ModParser 3946)."""
    payload = make_payload(BuildRequest(main_skill="Ice Nova", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Ice Nova"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    fields = ["ChillHitDamage", "ColdHitAverage", "PhysicalHitAverage"]

    def wear(lines):
        raw = chr(10).join(["Rarity: Rare", "Test Amulet", "Stellar Amulet", "Implicits: 0", *lines])
        return search.build.call("equip", slot="Amulet", raw=raw, fields=fields)["stats"]

    added = "Gain 50% of Damage as Extra Physical Damage"
    cold = wear([added])
    assert cold["PhysicalHitAverage"] > 0 and cold["ChillHitDamage"] == pytest.approx(cold["ColdHitAverage"])
    both = wear([added, "Your Physical Damage can Chill"])
    assert both["ChillHitDamage"] == pytest.approx(both["ColdHitAverage"] + both["PhysicalHitAverage"])


def test_explosive_transmutations_trigger_assumption_keeps_the_explosions_runic_ward_cost(engine):
    """MECHB12 (SEARCH7's defect A): the game charges the triggered explosion Runic Ward (GrantedEffectsPerLevel
    CostAmounts 7 / 16 / 30, poe2db "Cost: (7-30) Ward"), and PoB has no rule that makes a triggered skill free. MECHC8's
    delivered 2b75b build (Runic Ward 0) must warn the same with the trigger assumption on as on finalize's plain
    reload, so the live search sees what the delivered build can't cast."""
    import json
    from pathlib import Path
    from builder.pob import codes

    row = json.loads((Path(__file__).parents[1] / "benchmarks/results/gate4-20261112-152004.json")
                     .read_text(encoding="utf-8"))["rows"][0]
    request = BuildRequest.model_validate(row["request"])
    payload = make_payload(request)
    skeleton = enumerate_skeletons(Context(payload), request.require.skills[:1])[0][0]  # (MAINRULE2: main_skill folds into require.skills)
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("loadXml", xml=codes.decode(row["code"]))
    plain = build.call("facts", fields=["WardCostWarningList"])
    search.assumptions.apply()
    assumed = build.call("facts", fields=["WardCostWarningList"])
    assert any(m.get("skill") == "Transmutation Explosion" and m.get("key") == "triggered" for m in search.assumptions.mods)
    warning = "You do not have enough Runic Ward to use: Transmutation Explosion"
    assert warning in plain["warnings"] and warning in assumed["warnings"]
    assert plain["stats"].get("WardCostWarningList") == assumed["stats"].get("WardCostWarningList") == 1


def test_use_rates_reports_a_minion_groups_minion_life(engine):
    """MECHB12 (AUDIT25 A25-2): Minion Pact's Kills read the minions' Life, which PoB calculates only for the main skill's
    minion; the bridge's useRates sets each group as main and reports it (minionLife)."""
    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("addSkillGroup", text="Raise Zombie 20/0 1")
    group = next(g for g in build.groups() if any(s["name"] == "Raise Zombie" for s in g["skills"]))
    rate = build.call("useRates", indices=[group["index"]])["rates"][0]
    assert rate.get("minionLife", 0) > 0
    spark = build.call("useRates", indices=[build.main_group()["index"]])["rates"][0]
    assert "minionLife" not in spark


def test_active_skills_reports_a_curses_duration(engine):
    """MECHB12 (AUDIT25 A25-41): the bridge reports each curse's duration as PoB builds it (Despair at level 20: 7.4 s,
    the game files' base_skill_effect_duration), which curse_uses reads instead of a flat 7.4 s."""
    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("addSkillGroup", text="Despair 20/0 1")
    skills = {s["name"]: s for s in build.call("activeSkills")["skills"]}
    # (FIXUP11: over the approved 1.0 data overlay Despair's level-20 base_skill_effect_duration is 9000 ms, overlay
    # Skills/act_int.lua DespairPlayer; 7.4 s is 0.5's)
    from builder.pob import data10

    assert skills["Despair"].get("curseDuration") == pytest.approx(9.0 if data10.active() else 7.4, abs=0.05)
    assert skills["Spark"].get("curseDuration") is None


def test_runic_ward_regeneration_holds_the_transmutation_explosions(engine):
    """MECHB13: PoB charges the explosion Runic Ward but never checks how often the build can pay it; the Ward pass
    holds the explosions' trigger rate to the build's Runic Ward regeneration / the Ward one costs (models.ward_plan).
    MECHC8's delivered 2b75b build has no Runic Ward, so the explosions count 0 (they couldn't be cast)."""
    import json
    from pathlib import Path
    from builder.pob import codes

    row = json.loads((Path(__file__).parents[1] / "benchmarks/results/gate4-20261112-152004.json")
                     .read_text(encoding="utf-8"))["rows"][0]
    request = BuildRequest.model_validate(row["request"])
    payload = make_payload(request)
    skeleton = enumerate_skeletons(Context(payload), request.require.skills[:1])[0][0]  # (MAINRULE2: main_skill folds into require.skills)
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("loadXml", xml=codes.decode(row["code"]))
    search.assumptions.apply()
    sustain = build.ward_sustain
    planned, paid, cost = sustain["Transmutation Explosion"]
    assert cost > 0 and paid * cost <= sustain["WardRecoveryPerSecond"] + 1e-6
    rate = next(m["value"] for m in search.assumptions.mods
                if m.get("skill") == "Transmutation Explosion" and m.get("key") == "triggerRate")
    assert rate == pytest.approx(paid, abs=1e-3)
    note = next(n for n in search.assumptions.active if "Runic Ward" in n["label"])
    print("ward", sustain, note)


def test_frostflame_nova_in_full_dps_is_held_to_the_ignite(engine):
    """MECHB14: a Full DPS Frostflame Nova beside a Boneshatter main skill: PoB adds one ice hit per cast; the model
    holds it to 2 hits/s x the boss's Ignited share (here from a Full DPS Fireball) and 2 x the Ignite's duration a
    cast. The bridge gives each group's IgniteDuration."""
    from builder.search import models

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.set_group(gems=[{"name": "Frostflame Nova", "level": 20, "quality": 0}], label="frost", fullDPS=True)
    build.set_group(gems=[{"name": "Fireball", "level": 20, "quality": 0}], label="fire", fullDPS=True)
    frost = next(g for g in build.groups() if any(s["name"] == "Frostflame Nova" for s in g["skills"]))
    fire = next(g for g in build.groups() if any(s["name"] == "Fireball" for s in g["skills"]))
    rates = {r["index"]: r for r in build.call("useRates", indices=[frost["index"], fire["index"]])["rates"]}
    print("rates", rates)
    assert rates[frost["index"]]["speed"] > 0
    mods, notes = search.assumptions.frostflame("Boneshatter", build.call("activeSkills")["skills"])
    assert notes and notes[0]["label"].startswith("Frostflame Nova: Volatile Ice"), notes
    assert mods[0]["skill"] == models.FROSTFLAME
    if (rates[fire["index"]].get("stackPotential") or {}).get("Ignite"):
        assert rates[fire["index"]]["IgniteDuration"] > 0 and "Fireball" in notes[0]["basis"]
    else:
        assert mods[0]["value"] == pytest.approx(-100)  # (no Ignite: the ice never latches)


def test_hollow_masks_wildwoods_gifts_reaches_the_bloom_charges(engine):
    """MECHC11 (MECHC7's #105 leftover): The Hollow Mask's "Grants Skill: Level 20 Wildwood's Gifts" reaches
    bridge.chargeGain's blooms (breach_flame_spawn_rate_ms at the skill's level, 5 charges a kind) and so the flasks'
    and charms' charge rates; without the mask, none."""
    from builder.search.flasks import Charges, bloom_charges

    build = spark_with(engine, []).build
    assert Charges.from_bridge(build.call("chargeGain")).bloom_rate == 0.0
    mask = chr(10).join(["Rarity: Unique", "The Hollow Mask", "Hewn Mask", "Item Level: 82", "Implicits: 1",
                         "Grants Skill: Level 20 Wildwood's Gifts"])
    build.call("equip", slot="Helmet", raw=mask, fields=[])
    data = build.call("chargeGain")
    blooms = data["blooms"]
    assert 0.5 < blooms["rate"] < 2.0, blooms  # one Bloom every ~1.2 s at level 20 (game files: 1210 ms)
    assert blooms["life"] == blooms["mana"] == blooms["charm"] == 5, blooms
    gain = Charges.from_bridge(data)
    for kind in ("Life", "Mana", "Charm"):
        assert bloom_charges(gain, kind) == pytest.approx(blooms["rate"] / 3 * 5)


def test_indigon_zeroes_pobs_mana_recovery_other_than_regeneration(engine):
    """MECHC14 (COV17, an OVERCOUNT): PoB parses "Mana Recovery other than Regeneration cannot Recover Mana" to no mod, so
    its Mana Recoup (and leech, on-hit, on-block) still reached the sustain and recovery floors. The bridge zeroes them
    after the calculation and flags chargeGain's manaRegenOnly (Mana flasks); regeneration stays."""
    from builder.search.flasks import Charges

    build = spark_with(engine, []).build
    fields = ["ManaRecoup", "ManaRegenRecovery", "ManaRegenOnly"]
    recoup = "\n".join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0",
                        "30% of Damage taken Recouped as Mana"])
    build.call("equip", slot="Amulet", raw=recoup, fields=[])
    before = build.call("stats", fields=fields)
    assert before["ManaRecoup"] > 0 and before.get("ManaRegenOnly") == 0
    assert Charges.from_bridge(build.call("chargeGain")).mana_regen_only is False
    build.call("equip", slot="Amulet", raw=recoup + "\nMana Recovery other than Regeneration cannot Recover Mana",
               fields=[])
    after = build.call("stats", fields=fields)
    assert after["ManaRecoup"] == 0 and after["ManaRegenOnly"] == 1
    assert after["ManaRegenRecovery"] == pytest.approx(before["ManaRegenRecovery"])
    assert Charges.from_bridge(build.call("chargeGain")).mana_regen_only is True


def test_tetzlapokals_life_recharges_line_gives_a_life_recharge(engine):
    """SEARCH15 (AUDIT28 A28-3, an UNDERCOUNT): PoB parses Tetzlapokal's Desire's "Life Recharges" to nothing; the bridge
    (setLifeRecharge) gives LifeRecharge by PoB's Eternal Youth sum (Life x 12.5% x the Energy Shield Recharge modifiers x
    the Life recovery rate) and LifeRechargeDelay (the Energy Shield Recharge delay), beside Energy Shield Recharge."""
    build = spark_with(engine, []).build
    fields = ["LifeRecharge", "LifeRechargeDelay", "Life", "EnergyShield", "EnergyShieldRecharge",
              "EnergyShieldRechargeDelay"]
    armour = ["Rarity: Rare", "Test Raiment", "Votive Raiment", "Item Level: 82", "Implicits: 0",
              "50% increased Energy Shield Recharge Rate"]
    build.call("equip", slot="Body Armour", raw=chr(10).join(armour), fields=[])
    before = build.call("stats", fields=fields)
    assert before.get("LifeRecharge") is None and before["EnergyShieldRecharge"] > 0
    build.call("equip", slot="Body Armour", raw=chr(10).join([*armour, "Life Recharges"]), fields=[])
    after = build.call("stats", fields=fields)
    assert after["LifeRecharge"] == pytest.approx(after["Life"] * 0.125 * 1.5, rel=0.01)
    assert after["EnergyShieldRecharge"] == pytest.approx(before["EnergyShieldRecharge"])  # (both recharge)
    assert after["LifeRechargeDelay"] == pytest.approx(after["EnergyShieldRechargeDelay"])


def test_probe_heartbound_degen_goes_through_pobs_damage_taken_multipliers(engine):
    """MECHC14, AUDIT27 A25-19's with / without probe: the model's "N Physical Damage taken per second" line (Heartbound
    Loop's damage at the build's minion deaths) reaches TotalBuildDegen times PoB's PhysicalTakenDotMult (CalcDefence
    3876-3884: BASE x conversion x {Type}TakenDotMult), so a "reduced Physical Damage taken over time" line lowers it."""
    from builder.search import models

    search = spark_with(engine, [])
    build = search.build
    fields = ["TotalBuildDegen", "PhysicalTakenDotMult"]
    amulet = ["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0", "+10 to Strength"]
    build.call("equip", slot="Amulet", raw=chr(10).join(amulet), fields=[])
    base = build.call("stats", fields=fields)
    line = models.line("1 Physical Damage taken per second", 300.0)
    build.call("setAssumptions", mods=search.assumptions.mods + [line], fields=[])
    plain = build.call("stats", fields=fields)
    build.call("equip", slot="Amulet", raw=chr(10).join(amulet + ["25% reduced Physical Damage taken over time"]), fields=[])
    less = build.call("stats", fields=fields)
    build.call("setAssumptions", mods=search.assumptions.mods, fields=[])
    print(f"PROBE A25-19: TotalBuildDegen without the line {base.get('TotalBuildDegen') or 0}, with it "
          f"{plain['TotalBuildDegen']} (PhysicalTakenDotMult {plain['PhysicalTakenDotMult']}), with it and 25% reduced "
          f"Physical Damage taken over time {less['TotalBuildDegen']} (mult {less['PhysicalTakenDotMult']})")
    added = plain["TotalBuildDegen"] - (base.get("TotalBuildDegen") or 0)
    assert added == pytest.approx(300.0 * plain["PhysicalTakenDotMult"], rel=0.01)
    assert less["PhysicalTakenDotMult"] < plain["PhysicalTakenDotMult"]
    assert less["TotalBuildDegen"] - (base.get("TotalBuildDegen") or 0) == pytest.approx(
        300.0 * less["PhysicalTakenDotMult"], rel=0.01)


def test_probe_presence_radius_follows_presence_area_not_skill_area(engine):
    """MECHC14, AUDIT27 A20-26's probe: PoB's PresenceRadius is the game constant (base_presence_radius 40, 4 m) scaled by
    Presence Area of Effect (CalcPerform calcBuffRadius: the area, then back to a radius, floored), and "increased Area of
    Effect" (skills') leaves it alone, as KeywordPopups Presence says."""
    build = spark_with(engine, []).build
    amulet = ["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0", "+10 to Strength"]

    def radius(extra):
        build.call("equip", slot="Amulet", raw=chr(10).join(amulet + extra), fields=[])
        return build.call("stats", fields=["PresenceRadius"])["PresenceRadius"]

    plain = radius([])
    area = radius(["44% increased Presence Area of Effect"])
    skill_area = radius(["50% increased Area of Effect"])
    print(f"PROBE A20-26: PresenceRadius plain {plain}, with 44% increased Presence Area of Effect {area}, with 50% "
          f"increased Area of Effect {skill_area}")
    assert area > plain
    if plain == 40:  # (no Presence lines in the build: the base)
        assert area == 48  # floor(40 x sqrt(1.44))
    assert skill_area == plain


def test_murderous_intents_cull_is_flagged_empower_only(engine):
    """MECH63 (POE2T588's probe): with Murderous Intent supporting Mana Tempest, PoB gives 2b75c's Explosive Spear (an
    attack) Culling Strike on every hit, from the Empowering skill's buff; bridge.cullSplit flags it empowerOnly so it is
    priced at the main skill's Empowered uses (none for an attack: Mana Tempest Empowers Spells)."""
    from builder import ROOT
    from builder.pob import codes
    from builder.search import bosses

    code = (ROOT / "benchmarks" / "reference" / "2b75c.txt").read_text(encoding="utf-8").strip()
    engine.call("loadXml", xml=codes.decode(code))
    engine.call("setConfig", vars=bosses.config_vars())
    split = engine.call("cullSplit")
    assert not split.get("empowerOnly") and not split["regular"]
    engine.call("addSkillGroup", text="Mana Tempest 20/0 1\nMurderous Intent 1/0 1")
    split = engine.call("cullSplit")
    assert split["regular"] > 0 and split["empowerOnly"]
    assert all(r["source"] == "Skill:SupportEmpoweredCullPlayer" for r in split["rows"])
    # COV23: supportCandidates returns PoB-legacy supports too (the search keeps those Context.allowed_gem allows), so
    # the support step can offer Murderous Intent; before, the bridge dropped every legacy gem itself
    tempest = engine.call("groups")["groups"][-1]
    names = set(engine.call("supportCandidates", group=tempest["index"])["names"])
    assert "Murderous Intent" in names


def test_active_skills_flag_what_another_skill_can_empower(engine):
    """MECH65 (AUDIT29 A29-3/4): bridge.activeSkills flags a Repeatable skill (Multicastable, not Instant, Channelling or
    Triggered: KeywordPopups Repeat) for Unleash, a Slam for Seismic Cry; Assumptions.empowered_uses reads them."""
    from builder import ROOT
    from builder.pob import codes

    code = (ROOT / "benchmarks" / "reference" / "2b75c.txt").read_text(encoding="utf-8").strip()
    engine.call("loadXml", xml=codes.decode(code))
    for text in ("Spark 20/0 1", "Solar Orb 20/0 1", "Earthquake 20/0 1"):
        engine.call("addSkillGroup", text=text)
    skills = {s["name"]: s for s in engine.call("activeSkills")["skills"]}
    assert skills["Spark"].get("repeatable") and not skills["Solar Orb"].get("repeatable")
    assert skills["Earthquake"].get("slam") and not skills["Spark"].get("slam")

def test_use_rates_give_a_culling_side_skill_its_own_cull(engine):
    """MECH64: bridge.useRates gives a Full DPS skill that Culls its own CullMultiplier, hit chance, hit DPS and
    cullSplit (calculated as the main one), so conditions.cull_window_scale prices a Cull on another skill than the main
    one at that skill's own hits instead of keeping PoB's whole-window price (2b75d: Boneshatter with Culling Strike I
    beside the main Living Bomb)."""
    from builder import ROOT
    from builder.pob import codes
    from builder.search import bosses

    code = (ROOT / "benchmarks" / "reference" / "2b75d.txt").read_text(encoding="utf-8").strip()
    engine.call("loadXml", xml=codes.decode(code))
    engine.call("setConfig", vars=bosses.config_vars())
    engine.call("addSkillGroup", text="Boneshatter 20/0 1\nCulling Strike I 1/0 1", fullDPS=True)
    index = len(engine.call("groups")["groups"])
    rate = engine.call("useRates", indices=[index])["rates"][0]
    assert rate["cullMultiplier"] > 1.0 and rate["speed"] > 0 and rate["hitChance"] > 0 and rate["hitDPS"] > 0
    assert rate["cullSplit"]["regular"] > 0 and not rate["cullSplit"]["empowerOnly"]
    assert not engine.call("cullSplit")["regular"]  # (the main skill's own split is unchanged: it doesn't Cull)


def test_charge_gain_sends_charm_charges_used(engine):
    """MECHC19 (COV22): bridge.chargeGain's charmChargesUsedInc sums "N% increased / reduced Charm Charges used" (PoB's
    CharmChargesUsed, which PoB itself never applies), for flasks.charges_per_use."""
    from builder.search.flasks import Charges

    build = spark_with(engine, []).build
    assert Charges.from_bridge(build.call("chargeGain")).charm_used_inc == 0.0
    belt = chr(10).join(["Rarity: Rare", "Test Belt", "Heavy Belt", "Item Level: 82", "Implicits: 0",
                         "20% reduced Charm Charges used"])
    build.call("equip", slot="Belt", raw=belt, fields=[])
    assert Charges.from_bridge(build.call("chargeGain")).charm_used_inc == pytest.approx(-20.0)


def test_lightning_warps_shocked_ground_reads_its_secondary_duration_and_the_builds_duration_lines(engine):
    """MECH68 (an UNDERCOUNT): PoB's skill data has none of the old shocked-ground duration stats, so the main skill's
    ground read 0; the game's description names base_secondary_skill_effect_duration (8 s) as Lightning Warp's ground,
    and the build's Skill Effect Duration lines lengthen it."""
    payload = make_payload(BuildRequest(main_skill="Lightning Warp", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Warp"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build, conditions = search.build, search.conditions

    def ground() -> float:
        raw = build.call("activeSkills", levelStats=["Lightning Warp"])
        main = next(s for s in raw["skills"] if s["name"] == "Lightning Warp" and not s.get("disabled"))
        return conditions.ground_ms(main.get("levelStats") or {})

    before = ground()
    amulet = chr(10).join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0",
                           "50% increased Skill Effect Duration"])
    build.call("equip", slot="Amulet", raw=amulet, fields=[])
    after = ground()
    print("PROBE", before, after)
    assert before >= 8000 and after > before * 1.2, (before, after)


def _split_pool(above: float, below: float, life: float, s1: float, s2: float) -> float:
    """The bridge's splitPoolDamage, mirrored: damage taken before Life runs out."""
    done = 0.0
    for es, share in ((above, s1), (below, s2)):
        if es > 0:
            if share >= 1:
                return done + life
            lasts = es / (1 - share)
            if share > 0 and life / share <= lasts:
                return done + life / share
            done, life = done + lasts, life - share * lasts
    return done + max(life, 0.0)


def test_the_unleashed_takes_its_bypass_below_half_out_of_a_ci_builds_hit_pool(engine):
    """MECHC22 (COV26 section 3, the manager's accepted split-pool model): PoB parses "N% of Damage taken from Hits
    bypasses Energy Shield if Energy Shield is below half" with leftover text and applies nothing; the bridge takes it
    out of the hit pools. On a Chaos Inoculation build (Life 1) the Physical hit pool from full is ES/2 + Life/b, not
    ES + Life, and maximum hit taken scales with it; the Legacy rune's 25% is the same stat and adds."""
    from builder.search import models

    search = spark_with(engine, [])
    build = search.build
    fields = ["EsBypassBelowHalf", "EsBypassPoolLost", "Life", "EnergyShield", "EnergyShieldRecoveryCap",
              "PhysicalMoMHitPool", "PhysicalEnergyShieldBypass", "PhysicalTotalHitPool", "PhysicalMaximumHitTaken",
              "FireTotalHitPool"]
    head = ["Rarity: Unique", "The Unleashed", "Revered Vestments", "Implicits: 0", "+3000 to maximum Energy Shield",
            "Maximum Life becomes 1, Immune to Chaos Damage"]
    bypass = "25% of Damage taken from Hits bypasses Energy Shield if Energy Shield is below half"
    build.call("equip", slot="Body Armour", raw="\n".join(head), fields=[])
    plain = build.call("stats", fields=fields)
    assert not plain.get("EsBypassBelowHalf") and plain["Life"] == 1
    build.call("equip", slot="Body Armour", raw="\n".join([*head, bypass]), fields=[])
    stats = build.call("stats", fields=fields)
    assert stats["EsBypassBelowHalf"] == 25
    es, cap, life = stats["EnergyShield"], stats["EnergyShieldRecoveryCap"], stats["PhysicalMoMHitPool"]
    e = stats.get("PhysicalEnergyShieldBypass", 0) / 100
    assert es == plain["EnergyShield"] and es > 6 * life
    above, below = max(cap - es / 2, 0), min(cap, es / 2)
    lost = _split_pool(above, below, life, e, e) - _split_pool(above, below, life, e, min(e + 0.25, 1))
    assert lost > 0.4 * es  # Life 1: about ES/2 of the pool goes
    assert stats["EsBypassPoolLost"] == pytest.approx(lost)
    assert stats["PhysicalTotalHitPool"] == pytest.approx(plain["PhysicalTotalHitPool"] - lost)
    assert stats["PhysicalMaximumHitTaken"] == pytest.approx(
        plain["PhysicalMaximumHitTaken"] * stats["PhysicalTotalHitPool"] / plain["PhysicalTotalHitPool"])
    assert stats["FireTotalHitPool"] < plain["FireTotalHitPool"]
    note = models.es_bypass_note(stats)
    assert note and "25%" in note["value"]
    # a second 25% (the Legacy rune's, the same stat) adds: 50% of each hit below half goes to Life
    build.call("equip", slot="Body Armour", raw="\n".join([*head, bypass, bypass.replace("25%", "20%")]), fields=[])
    assert build.call("stats", fields=["EsBypassBelowHalf"])["EsBypassBelowHalf"] == 45


def test_the_unleasheds_bypass_moves_nothing_while_energy_shield_is_under_six_times_life(engine):
    """MECHC22: from full, the split only bites when ES/2 > Life (1 - b) / b (ES > 6x Life at 25%): a Life build keeps
    PoB's hit pool."""
    search = spark_with(engine, [])
    build = search.build
    fields = ["EsBypassBelowHalf", "EsBypassPoolLost", "Life", "EnergyShield", "PhysicalTotalHitPool"]
    head = ["Rarity: Unique", "The Unleashed", "Revered Vestments", "Implicits: 0", "+2000 to maximum Life",
            "+20 to maximum Energy Shield"]
    build.call("equip", slot="Body Armour", raw="\n".join(head), fields=[])
    plain = build.call("stats", fields=fields)
    build.call("equip", slot="Body Armour", raw="\n".join(
        [*head, "25% of Damage taken from Hits bypasses Energy Shield if Energy Shield is below half"]), fields=[])
    stats = build.call("stats", fields=fields)
    assert stats["EsBypassBelowHalf"] == 25 and stats["EnergyShield"] < 6 * stats["Life"]
    assert stats["EsBypassPoolLost"] == 0
    assert stats["PhysicalTotalHitPool"] == pytest.approx(plain["PhysicalTotalHitPool"])


def test_the_unleasheds_ranged_bypass_line_is_read(engine):
    """MECHC34 (COV38's probe POE2T3814, an OVERCOUNT of defence): the unique as the search offers it keeps its line as
    a range, "(15-25)% of Damage taken ...", which the bridge's pattern never matched, so no bypass was applied; now
    resolved at the line's roll (PoB's default roll: the middle, 20%) and the hit pool loses its share."""
    search = spark_with(engine, [])
    build = search.build
    fields = ["EsBypassBelowHalf", "EsBypassPoolLost", "PhysicalTotalHitPool"]
    head = ["Rarity: Unique", "The Unleashed", "Revered Vestments", "Implicits: 0", "+3000 to maximum Energy Shield",
            "Maximum Life becomes 1, Immune to Chaos Damage"]
    build.call("equip", slot="Body Armour", raw="\n".join(head), fields=[])
    plain = build.call("stats", fields=fields)
    build.call("equip", slot="Body Armour", raw="\n".join(
        [*head, "(15-25)% of Damage taken from Hits bypasses Energy Shield if Energy Shield is below half"]), fields=[])
    stats = build.call("stats", fields=fields)
    print("PROBE Unleashed ranged bypass", plain, stats)
    assert 15 <= stats["EsBypassBelowHalf"] <= 25
    assert stats["EsBypassPoolLost"] > 0 and stats["PhysicalTotalHitPool"] < plain["PhysicalTotalHitPool"]


def test_everlasting_sacrifice_cuts_the_hit_pools_only_with_the_line(engine):
    """MECHC36 (PATCH_CHECK MB-14): PoB counts all the Energy Shield in its hit pools; with the line equipped the bridge's
    setEverlastingSacrifice takes the share Assumptions.models sends (EverlastingEsLost, under PoB's
    Condition:EverlastingSacrifice) out of each pool and flags EverlastingSacrifice; the +5% maximum resistances go on
    under the same condition, so the same mods do nothing on a shield without the line."""
    search = spark_with(engine, [])
    build = search.build
    fields = ["EverlastingSacrifice", "EverlastingEsPoolLost", "PhysicalTotalHitPool", "FireResist", "MissingFireResist", "EnergyShield"]
    head = ["Rarity: Unique", "Mahuxotl's Machination", "Omen Crest Shield", "Implicits: 0", "+2000 to maximum Energy Shield"]
    sent = [models.raw_mod("ElementalResistMax", "BASE", 5, condition="EverlastingSacrifice"),
            models.raw_mod("EverlastingEsLost", "BASE", 50, condition="EverlastingSacrifice")]
    build.call("equip", slot="Weapon 2", raw="\n".join(head), fields=[])
    build.call("setAssumptions", mods=sent, fields=[])
    plain = build.call("stats", fields=fields)
    build.call("equip", slot="Weapon 2", raw="\n".join([*head, "Everlasting Sacrifice"]), fields=[])
    stats = build.call("stats", fields=fields)
    build.call("setAssumptions", mods=[], fields=[])
    print("PROBE Everlasting Sacrifice", plain, stats)
    assert plain["EverlastingSacrifice"] == 0 and plain["EverlastingEsPoolLost"] == 0
    top = lambda st: st["FireResist"] + st["MissingFireResist"]  # noqa: E731 (PoB outputs no maximum itself)
    assert stats["EverlastingSacrifice"] == 1 and top(stats) == pytest.approx(top(plain) + 5)
    assert stats["EnergyShield"] == pytest.approx(plain["EnergyShield"])  # (maximum ES, and so its Recharge, untouched)
    assert stats["EverlastingEsPoolLost"] > 0
    assert stats["PhysicalTotalHitPool"] == pytest.approx(plain["PhysicalTotalHitPool"] - stats["EverlastingEsPoolLost"])


def test_shavronnes_satchel_gives_energy_shield_the_life_flasks_recovery(engine):
    """MECHC23 (AUDIT33 A33-1, an UNDERCOUNT): PoB reads LifeFlaskAppliesToEnergyShield only for the flask tooltip; the
    bridge flags the line, and life_mana_income puts the Life flask's recovery on Energy Shield in recovery_sources'
    EnergyShieldFlaskRecovery (for SEARCH's recovery floor), at the flask's own use rate."""
    from types import SimpleNamespace

    from builder.search import flasks
    from builder.search.assumptions import Assumptions

    build = spark_with(engine, []).build
    assert flasks.Charges.of(build).life_flask_to_es is False
    belt = chr(10).join(["Rarity: Rare", "Test Belt", "Fine Belt", "Item Level: 82", "Implicits: 0",
                         "Life Recovery from Flasks also applies to Energy Shield", "Flasks gain 1 charges per Second"])
    life = chr(10).join(["Rarity: Normal", "Ultimate Life Flask", "Item Level: 82", "Implicits: 0"])
    build.call("equip", slot="Belt", raw=belt, fields=[])
    build.call("equip", slot="Flask 1", raw=life, active=True, fields=[])
    build.equipped["Flask 1"] = SimpleNamespace(name="Ultimate Life Flask", raw=life)
    gain = flasks.Charges.of(build)
    assert gain.life_flask_to_es is True and gain.life_flask_es_instead is False and gain.es_recovery_mod > 0
    info = build.call("flaskData", raws=[life])["results"][0]
    expected = flasks.es_recovery_per_second(info, gain)
    assert expected == pytest.approx(flasks.recovery_per_second(info, gain, "Life") * gain.es_recovery_mod) and expected > 0
    Assumptions(build).life_mana_income(build.call("activeSkills")["skills"], "Spark")
    assert build.recovery_sources["EnergyShieldFlaskRecovery"] == pytest.approx(expected)
    assert build.recovery_sources[flasks.ES_STARTS_FIELD] == 0.0
    # (MECHC24; COV27's probe) a Life flask whose effect is kept at full Life: PoB counts its recovery on Energy Shield
    # itself (calcFlaskRecovery into EnergyShieldRegenRecovery), so ours adds nothing: never counted twice
    before = engine.call("recalc", fields=["EnergyShieldRegenRecovery"])["stats"].get("EnergyShieldRegenRecovery") or 0
    # (MECHC25) with the flask up the whole fight (4 charges a second: 0.4 uses x 3 s): the slot is on in the floors too
    elixirs = "Life Flask Effects are not removed when Unreserved Life is Filled"
    kept = belt.replace("Flasks gain 1 charges", "Flasks gain 4 charges") + chr(10) + elixirs
    build.call("equip", slot="Belt", raw=kept, fields=[])
    after = engine.call("recalc", fields=["EnergyShieldRegenRecovery"])["stats"].get("EnergyShieldRegenRecovery") or 0
    assert after > before  # PoB's own count
    gain = flasks.Charges.of(build)
    assert gain.life_effect_kept and flasks.es_recovery_per_second(info, gain, life) == 0.0
    Assumptions(build).life_mana_income(build.call("activeSkills")["skills"], "Spark")
    assert not build.recovery_sources.get("EnergyShieldFlaskRecovery")
    # (MECHC25) part-time (1 charge a second: 30%): the floors are checked with the slot off, where PoB adds nothing, so
    # ours counts (before, 0: an UNDERCOUNT in the Energy Shield floor)
    build.call("equip", slot="Belt", raw=belt + chr(10) + elixirs, fields=[])
    gain = flasks.Charges.of(build)
    assert gain.life_effect_kept and flasks.es_recovery_per_second(info, gain, life) > 0
    # (MECHC25, AUDIT34 A34-20) the Life flask's OWN kept line (Blood of the Warrior, Opportunity) parses to nothing in
    # PoB: its Energy Shield regeneration doesn't move, so ours counts the flask
    build.call("equip", slot="Belt", raw=belt, fields=[])
    plain = engine.call("recalc", fields=["EnergyShieldRegenRecovery"])["stats"].get("EnergyShieldRegenRecovery") or 0
    own = life + chr(10) + "Effect is not removed when Unreserved Life is Filled"
    build.call("equip", slot="Flask 1", raw=own, active=True, fields=[])
    build.equipped["Flask 1"] = SimpleNamespace(name="Ultimate Life Flask", raw=own)
    assert (engine.call("recalc", fields=["EnergyShieldRegenRecovery"])["stats"].get("EnergyShieldRegenRecovery")
            or 0) == pytest.approx(plain)
    gain = flasks.Charges.of(build)
    assert not gain.life_effect_kept and flasks.es_recovery_per_second(info, gain, own) > 0
    Assumptions(build).life_mana_income(build.call("activeSkills")["skills"], "Spark")
    assert build.recovery_sources["EnergyShieldFlaskRecovery"] == pytest.approx(flasks.es_recovery_per_second(info, gain, own))


def test_plain_exposure_lines_and_the_exposure_supports_lower_the_bosss_resistances(engine):
    """AUDIT31 A31-26 (MECH69, an UNDERCOUNT): today's single Exposure. The probe: PoB's Exposure box alone changes
    nothing (no source PoB accepts); a plain "N% chance to inflict Exposure on Hit" line PoB can't parse gets its
    CanApply flags from the assumptions, so the box applies; the Fire Exposure support (PoB's InflictExposure) is a
    source PoB accepts, and the evidence now rates it for all three elements by its stats."""
    payload = make_payload(BuildRequest(main_skill="Fireball", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build

    def box(on: bool) -> float:
        build.set_config({"conditionEnemyFireExposure": on})
        return build.call("stats", fields=["FullDPS"])["FullDPS"]

    plain = (box(True), box(False))
    ring = chr(10).join(["Rarity: Rare", "Test Ring", "Ruby Ring", "Item Level: 82", "Implicits: 0",
                         "40% chance to inflict Exposure on Hit"])
    build.call("equip", slot="Ring 1", raw=ring, fields=[])
    search.assumptions.apply()
    lined = (box(True), box(False))
    found = search.conditions.evidence()
    print("PROBE plain", plain, "line", lined, found.get("conditionEnemyColdExposure"))
    assert plain[0] == pytest.approx(plain[1])  # the box alone: no source PoB accepts
    assert lined[0] > lined[1] * 1.01  # the line's CanApply flags: the box applies
    assert "40% chance to inflict Exposure" in found["conditionEnemyColdExposure"][1]

    main = build.main_group()
    old = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in main["gems"]]
    build.set_group(index=main["index"], gems=[*old, {"name": "Fire Exposure", "level": 1, "quality": 0}])
    found = search.conditions.evidence()
    print("PROBE support", found.get("conditionEnemyLightningExposure"))
    assert "inflict_exposure_for_x_ms_on_ignite" in found["conditionEnemyLightningExposure"][1]
    # (MECH69, for GEM5) the evidence publishes the three ailment shares, consumes taken off
    shares = build.ailment_uptimes
    assert set(shares) == {"Ignited", "Shocked", "Frozen", "Poisoned"} and all(0 <= v <= 1 for v in shares.values())  # (MECH147: Poisoned too)


def test_use_rates_give_a_groups_pre_mitigation_physical_hit(engine):
    """MECH69 (for GEM3's models.riven_armour_model): the bridge's useRates gives PoB's PhysicalStoredCombinedAvg, the
    group's pre-mitigation Physical hit, crit-weighted (High Velocity Rounds' Riven Armour magnitude is 5% of it)."""
    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    main = build.main_group()
    rate = build.call("useRates", indices=[main["index"]])["rates"][0]
    stored = build.call("stats", fields=["PhysicalStoredCombinedAvg"])["PhysicalStoredCombinedAvg"]
    print("PROBE", rate.get("PhysicalStoredCombinedAvg"), rate.get("PhysicalStoredHitAvg"), stored)
    assert rate["PhysicalStoredCombinedAvg"] > 0  # (PhysicalStoredHitAvg only where PoB sets it: not on this build)
    assert rate["PhysicalStoredCombinedAvg"] == pytest.approx(stored, rel=0.01)


def test_riven_armour_adds_damage_at_the_share_the_armour_break_cycle_publishes(engine):
    """GEM3's models.riven_armour_model wired (MECH69): High Velocity Rounds' pre-mitigation Physical hit (PoB's
    PhysicalStoredCombinedAvg) x 5% on the main skill's attack hits, at the share conditions publishes (build.riven_up)."""
    from builder.search.assumptions import riven_armour

    payload = make_payload(BuildRequest(main_skill="High Velocity Rounds", ascendancies=["Witchhunter"]))
    skeleton = enumerate_skeletons(Context(payload), ["High Velocity Rounds"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    raw = build.call("activeSkills")
    main = next(models.Skill.of(s) for s in raw["skills"] if s["name"] == "High Velocity Rounds" and not s.get("disabled"))
    build.riven_up = (0.5, "test: Riven Armour up half the fight")
    dps, notes = riven_armour(build, main)
    print("PROBE", dps, notes)
    assert dps > 0 and "Riven Armour" in notes[0]["label"] and "half the fight" in notes[0]["basis"]
    build.riven_up = (0.0, "")
    assert riven_armour(build, main)[0] == 0


def test_the_dazed_box_moves_pobs_damage_against_dazed_enemies(engine):
    """The probe (LANE_RULES: "PoB already does X" needs one): a "Damage against Dazed Enemies" line moves PoB's DPS only
    with the box on (ModParser's "against dazed enemies" tag); the evidence rates a ring's Daze chance and publishes
    build.dazed_up."""
    payload = make_payload(BuildRequest(main_skill="Fireball", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build

    def box(on: bool) -> float:
        build.set_config({"conditionEnemyDazed": on})
        return build.call("stats", fields=["FullDPS"])["FullDPS"]

    ring = chr(10).join(["Rarity: Rare", "Test Ring", "Ruby Ring", "Item Level: 82", "Implicits: 0",
                         "40% chance to Daze on Hit", "30% increased Damage against Dazed Enemies"])
    build.call("equip", slot="Ring 1", raw=ring, fields=[])
    on, off = box(True), box(False)
    found = search.conditions.evidence()
    print("PROBE dazed", on, off, found.get("conditionEnemyDazed"), build.dazed_up)
    assert on > off * 1.05
    assert "40% chance to Daze on Hit" in found["conditionEnemyDazed"][1]
    assert 0 < build.dazed_up[0] <= 1 and build.dazed_up[1] == found["conditionEnemyDazed"][1]


def test_a_dazed_boss_takes_more_stun_buildup_at_its_share_not_pobs_full_box(engine):
    """The probe behind models.DAZED_STUN_MORE (MECH70): PoB's Dazed box applies the whole 50% to the main skill's Heavy
    Stun buildup, so heavy_stun_rate takes it back while the box is on and applies it at the Dazed share. (GEM18: with
    models.stun_set_model the search keeps Boneshatter's Initial Strike, whose own hit builds no stun (the game's -100%);
    its entry is forbidden here so the Shockwave set this probe measures the box on stays scored.)"""
    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"],
                                        forbid_ledger_entries=["model-gem18-boneshatter-shockwave-heavy-stun"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build

    def buildup(on: bool) -> float:
        build.set_config({"conditionEnemyDazed": on})
        return build.call("stats", fields=["HeavyStunBuildupAvg"])["HeavyStunBuildupAvg"]

    on, off = buildup(True), buildup(False)
    print("PROBE stun buildup dazed", on, "plain", off)
    assert off > 0 and on == pytest.approx(off * (1 + models.DAZED_STUN_MORE))
    stats = build.call("stats", fields=models.MODEL_FIELDS)
    half = models.heavy_stun_rate({**stats, "_dazed_share": 0.5})[0]
    build.set_config({"conditionEnemyDazed": True})
    boxed = models.heavy_stun_rate({**build.call("stats", fields=models.MODEL_FIELDS), "_dazed_share": 0.5,
                                    "_dazed_box": True})[0]
    assert boxed == pytest.approx(half)  # (the box's full 50% taken back: the same rate at a 50% share)
    build.set_config({"conditionEnemyDazed": False})


def test_which_skills_beside_the_main_one_hit_when_used_for_daze(engine):
    """MECH73 (AUDIT35 A35-2): the bridge's hitsOnUse is PoB's hit rule on each active effect, minus Persistent buffs and
    sets the game marks display_statset_no_hit_damage: Seismic Cry, Iron Ward's nova and Plague Bearer's nova hit when
    used; Fortifying Cry (its hit is the Triggered Shield Wave), the Heralds' buffs, Flame Wall and Contagion don't."""
    engine.call("newBuild")
    for name in ("Seismic Cry", "Fortifying Cry", "Iron Ward", "Plague Bearer", "Herald of Ice", "Flame Wall",
                 "Contagion", "Fireball"):
        engine.call("addSkillGroup", text=f"{name} 20/0 1")
    flags: dict[str, list[bool]] = {}
    for entry in engine.call("activeSkills")["skills"]:
        flags.setdefault(entry["name"], []).append(entry["hitsOnUse"])
    hit = {name: any(v) for name, v in flags.items()}
    assert hit["Seismic Cry"] and hit["Iron Ward"] and hit["Plague Bearer"] and hit["Fireball"]
    assert len(flags["Iron Ward"]) == 2 and not all(flags["Iron Ward"])  # (the store doesn't hit, the nova does)
    assert not hit["Fortifying Cry"] and not hit["Herald of Ice"] and not hit["Flame Wall"] and not hit["Contagion"]


def test_a_part_time_elixirs_life_flask_is_taken_out_of_pobs_regeneration_once(engine, monkeypatch):
    """MECHC25 (AUDIT35 A35-20): with a part-time Enduring Elixirs Life flask's slot on, PoB's LifeRegenRecovery holds the
    flask's whole recovery (no charge limit) and our FlaskLifeRecoveryRate its charge-limited share; the readers that
    sum both (the Ward sacrifice's Life recovery, the refill between the boss's hits) take PoB's share off, measured by
    flasks.pob_part_time_share. A flask up the whole fight (ours 0) or no Elixirs: nothing to take off."""
    from types import SimpleNamespace

    from builder.search import flasks

    monkeypatch.setattr(flasks, "STOCK", False)  # (MECHC66: this test reads the charges' RATE alone; the starting stock: test_mechc66)
    build = spark_with(engine, []).build
    elixirs = "Life Flask Effects are not removed when Unreserved Life is Filled"
    belt = chr(10).join(["Rarity: Rare", "Test Belt", "Fine Belt", "Item Level: 82", "Implicits: 0",
                         "Flasks gain 1 charges per Second"])
    life = chr(10).join(["Rarity: Normal", "Ultimate Life Flask", "Item Level: 82", "Implicits: 0"])
    build.call("equip", slot="Flask 1", raw=life, active=True, fields=[])
    build.equipped["Flask 1"] = SimpleNamespace(name="Ultimate Life Flask", raw=life)
    build.call("equip", slot="Belt", raw=belt, fields=[])
    assert flasks.pob_part_time_share(build, flasks.Charges.of(build))[0] == 0.0  # no Elixirs: PoB counts nothing
    build.call("equip", slot="Belt", raw=belt + chr(10) + elixirs, fields=[])
    gain = flasks.Charges.of(build)
    share, how = flasks.pob_part_time_share(build, gain)
    assert share == pytest.approx(920 / 3, rel=0.02) and "taken off" in how  # 30% up: PoB's whole 306.7 comes off
    info = build.call("flaskData", raws=[life])["results"][0]
    assert flasks.recovery_per_second(info, gain, "Life") == pytest.approx(92.0, rel=0.02)  # ours stays
    # (MECHC25, the manager 16:45) the play guide's row: up = PoB alone, down = 0, time-weighted = ours alone
    from builder.search import play_guide

    rows = play_guide.kept_flask_rows(SimpleNamespace(build=build), 1000.0)
    assert len(rows) == 1 and rows[0]["var"] == "flask:Flask 1" and rows[0]["change"] == 0.0
    assert "306.7/s while it's up" in rows[0]["play"] and "92.0/s time-weighted" in rows[0]["play"], rows[0]["play"]
    whole = belt.replace("Flasks gain 1 charges", "Flasks gain 4 charges") + chr(10) + elixirs
    build.call("equip", slot="Belt", raw=whole, fields=[])
    gain = flasks.Charges.of(build)
    assert flasks.pob_part_time_share(build, gain)[0] == 0.0 and flasks.recovery_per_second(info, gain, "Life") == 0.0


def test_use_rates_give_each_groups_ignite_for_grisly_pyre(engine):
    """MECH74: bridge.useRates gives each group's own IgniteDPS and IgniteChancePerHit (scored as the main skill), which
    assumptions.grisly_pyre reads for His Winnowing Flame's Pyres when the main skill doesn't Ignite."""
    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.set_group(gems=[{"name": "Fireball", "level": 20, "quality": 0}], label="fire", fullDPS=True)
    fire = next(g for g in build.groups() if any(s["name"] == "Fireball" for s in g["skills"]))
    row = build.call("useRates", indices=[fire["index"]], actives=[1])["rates"][0]
    print("fire row", row)
    assert row["active"] == 1
    assert row["IgniteDPS"] > 0 and row["IgniteChancePerHit"] > 0 and row["IgniteDuration"] > 0


def test_the_boss_is_ignited_by_another_groups_ignite(engine):
    """MECH75: with a main skill that doesn't Ignite, another group's Ignite (Fireball, at the search's chosen press
    rate) puts the boss's Ignited share above the main skill's own (build.ailment_uptimes, the Ignited box's basis)."""
    from types import SimpleNamespace

    from builder.search import conditions as cmod

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.set_group(gems=[{"name": "Fireball", "level": 20, "quality": 0}], label="fire", fullDPS=True)
    if getattr(build, "objective", None) is None:
        build.objective = SimpleNamespace(press_choices={})
    setattr(build.objective, models.PRESS_CHOICES, {"Fireball": 1.0})
    own = cmod.ailment_uptime(build.call("stats", fields=["Speed", "HitChance", "IgniteChancePerHit", "IgniteDuration"]),
                              "Ignite")
    found = search.conditions.evidence()
    print("PROBE own", own, "shares", build.ailment_uptimes, "others", build.ailment_others,
          found.get("conditionEnemyIgnited"))
    assert build.ailment_others.get("Ignite") and build.ailment_others["Ignite"][0][0].startswith("Fireball")
    assert build.ailment_uptimes["Ignited"] > own
    if "conditionEnemyIgnited" in found:
        assert "Fireball" in found["conditionEnemyIgnited"][1]


def test_black_powder_blitz_counts_as_a_hitter_beside_the_main_skill(engine):
    """MECH75 (AUDIT35 A35-2): Shankgonne's item-granted Black Powder Blitz explodes on its cooldown (Damage, Area): the
    Daze and Ignite readers of the other skills now look it up in every gem, not only the socketed ones."""
    from builder.search import conditions as cmod

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    boots = chr(10).join(["Rarity: Unique", "Shankgonne", "Covered Sabatons", "Implicits: 1",
                          "Grants Skill: Level 20 Black Powder Blitz", "100% increased Armour and Evasion",
                          "You cannot Sprint"])
    build.call("equip", slot="Boots", raw=boots, fields=[])
    groups = build.call("groups")["groups"]
    names = [n["name"] for g in groups for n in g.get("gems") or []]
    raw = build.call("activeSkills")
    blitz = [s for s in raw["skills"] if s["name"] == "Black Powder Blitz"]
    print("PROBE groups", names, "blitz", [{k: s.get(k) for k in ("group", "hitsOnUse", "fromItem", "disabled")}
                                           for s in blitz])
    assert "Black Powder Blitz" in build.ctx.all_gems
    assert any(s.get("hitsOnUse") for s in blitz)
    assert cmod.daze_hitter(build.ctx.all_gems["Black Powder Blitz"], blitz)
    search.conditions.evidence()
    print("PROBE others", build.ailment_others, "dazed", build.dazed_up)
    # (its explosion Ignites: 100% a hit in the probe of 14 Nov, at one use per its 3.5 s cooldown)
    blitz_ignites = [o for o in build.ailment_others.get("Ignite") or () if o[0] == "Black Powder Blitz"]
    assert blitz_ignites and blitz_ignites[0][1] == pytest.approx(1 / 3.5, rel=0.05)


def test_blood_hunt_consumes_bleeding_and_explodes_its_blood_loss(engine):
    """MECH75: Blood Hunt consumes Bleeding by its skill type (the bridge's consumes.Bleed), and its explosions add pct of
    the Blood Loss (another skill's Bleed + Atziri's Acuity's 10% of Physical hits) as Life Loss."""
    from builder.search import assumptions as amod
    from builder.search import conditions as cmod

    payload = make_payload(BuildRequest(main_skill="Blood Hunt", ascendancies=["Amazon"]))
    skeleton = enumerate_skeletons(Context(payload), ["Blood Hunt"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    ring = chr(10).join(["Rarity: Rare", "Test Ring", "Ruby Ring", "Item Level: 82", "Implicits: 0",
                         "100% chance to inflict Bleeding on Hit"])
    build.call("equip", slot="Ring 1", raw=ring, fields=[])
    main = models.Skill.of({"name": "Blood Hunt"})
    raw = build.call("activeSkills")
    hunt = [s for s in raw["skills"] if s["name"] == "Blood Hunt"]
    print("PROBE consumes", [s.get("consumes") for s in hunt])
    assert any((s.get("consumes") or {}).get("Bleed") for s in hunt)
    group = build.main_group()
    gems = {g["name"] for g in group["gems"] if g.get("enabled", True)}
    assert cmod.main_consumes(build, "Blood Hunt", gems).get("Bleed") == "Blood Hunt"
    plain, notes = amod.blood_hunt(build, main, [])
    gloves = chr(10).join(["Rarity: Unique", "Atziri's Acuity", "Moulded Mitts", "Implicits: 0",
                           "10% of Physical damage dealt by your Hits causes Blood Loss"])
    build.call("equip", slot="Gloves", raw=gloves, fields=[])
    texts = [line["text"] for line in build.call("sourceLines")["lines"]]
    acuity, acuity_notes = amod.blood_hunt(build, main, texts)
    print("PROBE blood hunt", plain, notes, acuity, acuity_notes)
    # Blood Hunt's own hit never Bleeds (BloodHuntPlayer: cannot_cause_bleeding), even with the ring: no Blood Loss
    # without another skill's Bleed; Atziri's Acuity makes Blood Loss from its Physical hits
    assert plain == 0.0 and "no Blood Loss" in notes[0]["basis"]
    assert acuity > 0 and "Physical hit DPS" in acuity_notes[0]["basis"]
    assert amod.blood_hunt(build, models.Skill.of({"name": "Fireball"}), texts) == (0.0, [])


def test_overcharge_shocks_you_and_raises_the_damage_you_take(engine):
    """MECH75 (PATCH_CHECK L4-1): with Overcharge on a Shocking main skill, the "Are you Shocked?" box is on at the
    reflected Shocks' share, and the damage taken while Shocked rises past PoB's own 15% (the reflected Shock's 20% x its
    magnitude modifiers, Overcharge's 50% among them, as DamageTaken INC under Condition:Shocked)."""
    from builder.search import conditions as cmod

    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    main = build.main_group()
    # (FIXUP11: Overcharge is "Overamplification" in PoB 1.0's data, the approved overlay: cmod.OVERCHARGE_NAMES)
    overcharge = next(n for n in cmod.OVERCHARGE_NAMES if n in search.ctx.gems)
    old = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in main["gems"]
           if g["name"] not in cmod.OVERCHARGE_NAMES]
    build.set_group(index=main["index"], gems=[*old, {"name": overcharge, "level": 1, "quality": 0}])
    mods, how = cmod.overcharge_taken_mods(build, "Spark")
    assert mods and mods[0]["condition"] == "Shocked" and mods[0]["value"] >= 15
    found = search.conditions.evidence()
    print("PROBE", found.get("conditionShocked"), how)
    stats = build.call("stats", fields=["ShockChancePerHit"])
    # (FIXUP11: over PoB 1.0's data Shock rolls by build-up against the Pinnacle boss's threshold: Spark's chance per hit is
    # 0.04%, 0.0004 reflected Shocks a second, so the box stays off by the model, rightly: probe POE2T32451. The box is
    # checked where the chance is real)
    if number_of(stats.get("ShockChancePerHit")) >= 1:
        assert "conditionShocked" in found and "Overcharge" in found["conditionShocked"][1]

    def taken(on: bool) -> float:
        build.set_config({"conditionShocked": on})
        return build.call("stats", fields=["PhysicalTakenHit"])["PhysicalTakenHit"]

    pob_only = taken(True) / taken(False)
    search.assumptions.apply()
    with_mod = taken(True) / taken(False)
    print("PROBE taken", pob_only, with_mod)
    assert with_mod > pob_only * 1.1
    # (MECH83; MECHC33's probe: PoB's box ignores "effect of Shock on you") the reflected Shock halves with 50% reduced
    def reflected(extra: list[str]) -> tuple[float, str]:
        build.call("equip", slot="Amulet", raw="\n".join(["Rarity: Rare", "Test Amulet", "Gold Amulet",
                                                          "Item Level: 82", "Implicits: 0", *extra]), fields=[])
        got, how = cmod.overcharge_taken_mods(build, "Spark")
        return (got[0]["value"] if got else 0.0) + cmod.POB_SELF_SHOCK, how  # (none: exactly PoB's 15)

    full, _ = reflected([])
    halved, how = reflected(["50% reduced effect of Shock on you"])
    print("PROBE halved", full, halved, how)
    assert halved == pytest.approx(full / 2) and (not how or "effect of Shock on you" in how)


def number_of(value) -> float:
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def test_stoicism_on_the_main_skill_adds_its_averaged_ramp(engine):
    """MECH75: PoB scores Stoicism 0 with its box unset; the tool adds its average more Damage between dodge rolls."""
    from builder.search import assumptions as amod

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    main = build.main_group()
    old = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in main["gems"]]
    build.set_group(index=main["index"], gems=[*old, {"name": "Stoicism II", "level": 1, "quality": 0}])
    types = set(build.ctx.gems["Boneshatter"].get("skillTypes") or [])
    mods, notes = amod.stoicism(build, models.Skill.of({"name": "Boneshatter"}), types, [])
    print("PROBE stoicism", mods, notes)
    # (MECH145 / MECH146: THE USER's 30 Nov ruling: reset by a roll a move out of the boss's attacks, models.roll_cadence;
    # before: every 5 s, 5.0% at Stoicism II's 2% a second)
    every, how = models.roll_cadence(amod.roll_stats(build))
    # (FIXUP11: Stoicism II is 5% a second in PoB 1.0's data, the approved overlay, sup_str.lua SupportStoicismPlayerTwo;
    # 2% in 0.5's)
    from builder.pob import data10

    rate = 5.0 if data10.active() else 2.0
    assert mods and mods[0]["value"] == pytest.approx(amod.stoicism_average(rate, every), abs=1e-3)  # (raw_mod rounds)
    assert f"a roll every {every:.2f} s" in notes[0]["basis"]


def test_a_curse_laid_as_cursed_ground_gets_its_play_guide_row_on_a_real_build(engine):
    """MECHC26 (MECHC25's Handover 1): with train 54's CurseUse.zone live, Despair socketed with Cursed Ground gives
    play_guide.curse_zone_rows one "curse-zone:Despair" row (counted, no trial: the DPS doesn't move); a curse cast
    plainly beside it gets none."""
    from types import SimpleNamespace

    from builder.search import play_guide

    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    assert play_guide.curse_zone_rows(SimpleNamespace(build=build), 1000.0) == []  # no curse yet
    build.call("addSkillGroup", text="Despair 20/0 1\nCursed Ground 20/0 1")
    build.call("addSkillGroup", text="Enfeeble 20/0 1")
    rows = play_guide.curse_zone_rows(SimpleNamespace(build=build), 1000.0)
    print("PROBE curse-zone rows", rows)
    assert [row["var"] for row in rows] == ["curse-zone:Despair"]
    assert rows[0]["counted"] and rows[0]["dps_with"] == rows[0]["dps_without"] == 1000.0
    assert "Cursed Ground" in rows[0]["play"] and "MEDIUM" in rows[0]["confidence"]



def test_a_side_orb_of_storms_gets_its_cast_near_it_row_on_a_real_build(engine):
    """MECHC26 (MECHC25's Handover 2): Spark main, Orb of Storms in a Full DPS side group: MECH-B's orb_cycle counts
    Spark's casts near the Orb; the play guide's "orb:near" row scores one trial with none near it (timer bolts only),
    lower than the headline (a Full DPS score; a main-skill score holds no Orb, so no row), and puts the build back."""
    from builder.search import play_guide

    search = spark_with(engine, [])
    build = search.build
    build.call("setGroup", gems=[{"name": "Orb of Storms", "level": 20}], fullDPS=True)
    search.settle()
    main_only = play_guide.orb_near_row(search, build.objective.dps(build.stats))
    assert build.objective.full or main_only is None  # (a main-skill score holds no Orb: no row)
    build.objective.base_full = True  # (scored on Full DPS, as a request with a side skill is)
    build.refresh()  # (its stats now carry SkillDPS, which press_scales rescale)
    # (ROLES18: at rest first; where Mana is short the pay order takes a few settles, POE2T37503 read 30.95 on the way to 30.75)
    play_guide.settle_to_rest(search)
    note = next((n for n in search.assumptions.active if n.get("label") == play_guide.ORB_NOTE_LABEL), None)
    print("PROBE orb note", note)
    assert note is not None and play_guide.ORB_NEAR_WORDS in note["basis"]
    headline = build.objective.dps(build.stats)
    row = play_guide.orb_near_row(search, headline)
    print("PROBE orb row", row)
    # (TRAIN191, for roles-17's 595a4baad: a Spark nobody paid for fires no bolt) This bare build pays for a fifth of its
    # Sparks, so casting them near the Orb adds little (POE2T37270: 30.9 near, 29.7 away; POE2T1731's 193 / 111 counted
    # every unpaid cast). A build that pays for them all gets more out of standing near it
    assert row is not None and 0 < row["dps_without"] < headline
    assert build.objective.dps(build.stats) == pytest.approx(headline)  # (put back)
    starved = headline - row["dps_without"]
    pay_mana(search)
    headline = play_guide.settle_to_rest(search)
    row = play_guide.orb_near_row(search, headline)
    print("PROBE orb row, every cast paid", row)
    assert row is not None and 0 < row["dps_without"] < headline and headline - row["dps_without"] > starved
    assert build.objective.dps(build.stats) == pytest.approx(headline)  # (put back)


def test_the_boss_resists_a_real_builds_leech(engine):
    """MECHC26 (PATCH_CHECK H2-1): a Spark build leeching from its Lightning damage: PoB's LifeLeechRate is the sum
    recovery.leech_resisted reads (its instances, instance rate, cap and instant part come from the bridge), and the
    boss's Leech resistance at PoB's enemy level goes into the recovery sources as a negative field, with its note."""
    from builder.search import assumptions, recovery

    search = spark_with(engine, [])
    build = search.build
    amulet = chr(10).join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0",
                           "Leeches 10% of Physical Damage as Life",
                           "Life Leech recovers based on your Lightning Damage as well as Physical Damage"])
    build.call("equip", slot="Amulet", raw=amulet, fields=[])
    search.settle()
    stats = build.call("stats", fields=list(recovery.LEECH_FIELDS))
    level = assumptions.enemy_level(build)
    print("PROBE leech", level, {k: stats.get(k) for k in recovery.LEECH_FIELDS if k.startswith(("Life", "MaxLife"))},
          build.recovery_sources.get("LifeLeechResisted"))
    rate = stats["LifeLeechRate"]
    assert rate > 0 and 1 <= level <= recovery.MAX_ENEMY_LEVEL
    # (MECH76: the level PoB scored at, from the bridge; the Guardian / Pinnacle default's placeholder is 82, as the
    # boss presets say, whatever the character's level)
    print("PROBE enemy level", build.call("stats", fields=["LedgerEnemyLevel"]), build.call("summary").get("level"))
    assert level == 82
    instant, uncapped = stats.get("LifeLeechInstantRate") or 0.0, stats["LifeLeechInstances"] * stats["LifeLeechInstanceRate"]
    assert instant + min(uncapped, stats["MaxLifeLeechRate"]) * (stats.get("LifeRecoveryRateMod") or 1) == pytest.approx(rate)
    lost = recovery.leech_resisted(stats, recovery.leech_resistance(level))["Life"]
    assert build.recovery_sources["LifeLeechResisted"] == pytest.approx(-lost) and 0 < lost <= rate
    assert any(n["label"] == "The boss's Leech resistance*" for n in search.assumptions.active)
    # (MECHC69: one Leech instance at a time, recovery.ONE_LEECH: the bridge gives the duration and pool it needs)
    single = recovery.leech_single_share(stats, "Life")
    print("PROBE one leech", single)
    assert single is not None and 0 < single[0]
    if single[0] < 1:
        assert any(n["label"] == "One Leech instance at a time*" for n in search.assumptions.active)


def test_into_the_breach_reports_its_flames_leech_and_the_build_counts_it(engine):
    """MECHC26 (PATCH_CHECK H1-9): the bridge's remnantGain carries Into the Breach's Red / Blue Flame Leech (20% of
    maximum Life / Mana, x Remnant effect, as PoB's CalcOffence builds BreachFlameLifeLeech), and the recovery sources
    count it at the flame rate, a third each colour."""
    from builder.search import recovery

    search = spark_with(engine, [])
    build = search.build
    build.call("addSkillGroup", text="Into the Breach 20/0 1")
    breach = next((s for s in build.call("activeSkills")["skills"] if s["name"] == "Into the Breach"), None)
    print("PROBE breach", breach and {k: breach.get(k) for k in ("remnantGain", "generatesRemnants", "disabled")})
    assert breach is not None and (breach.get("remnantGain") or {}).get("FlameLife", 0) >= 20
    search.settle()
    life = build.call("stats", fields=["Life"])["Life"]
    got = build.recovery_sources.get("LifeFlameLeechRecovery", 0.0)
    share = build.remnant_collection["share"]  # (MECHC64, R61-1: only the flames collected)
    print("PROBE flame life/s", got, "life", life, "collected", share)
    assert 0 < share < 1
    assert got == pytest.approx(min(0.82645 / 3 * share * breach["remnantGain"]["FlameLife"] / 100 * life,
                                    build.call("stats", fields=["MaxLifeLeechRate"])["MaxLifeLeechRate"]), rel=0.05)
    assert "LifeFlameLeechRecovery" in recovery.FIELDS["Life"]


def test_into_the_breach_purple_flames_count_the_builds_own_stacks_not_pobs_default_ten(engine):
    """MECHC26 (PATCH_CHECK G1-1, the largest OVERCOUNT found): PoB's purpleFlameStacks defaults to 10 (100% of damage as
    extra Chaos at level 20); the build's own stacks (a third of one flame per 1.21 s, 8 s each: 2.2) replace it, whatever
    the config holds."""
    from builder.search import assumptions

    search = spark_with(engine, [])
    pay_mana(search)  # (MECHD24)
    build = search.build
    bare = build.call("stats", fields=["CombinedDPS"])["CombinedDPS"]
    build.call("addSkillGroup", text="Into the Breach 20/0 1")
    pob_default = build.call("stats", fields=["CombinedDPS"])["CombinedDPS"]  # (PoB's 10 stacks, no model yet)
    search.settle()
    note = next(n for n in search.assumptions.active if n["label"] == "Into the Breach: Purple Flame stacks*")
    ours = build.call("stats", fields=["CombinedDPS"])["CombinedDPS"]
    share = build.remnant_collection["share"]  # (MECHC64, R61-1: only the flames collected)
    print("PROBE purple", bare, pob_default, ours, note["value"], share)
    assert note["value"].startswith(f"{assumptions.purple_stacks(0.82645 / 3 * share):.2f} of 10")
    assert bare < ours < pob_default
    for value in (0, 10, 4):  # (the line moves PoB's count from whatever the config holds to ours)
        build.set_config({"purpleFlameStacks": value})
        search.settle()
        assert build.call("stats", fields=["CombinedDPS"])["CombinedDPS"] == pytest.approx(ours, rel=1e-6)


def test_uhtreds_chalice_drains_life_during_its_effect_without_runic_ward(engine):
    """MECHC26 (PATCH_CHECK mirror sweep, an OVERCOUNT before): "Lose 5% Life per second while you have no Runic Ward
    during Effect" (PoB: LifeDegenPercent on NoRunicWard, which nothing sets) counts at the flask's own uptime as a
    negative Life recovery field, for a build with no Runic Ward."""
    from builder.search import flasks
    from builder.search.context import ItemOption

    search = spark_with(engine, [])
    build = search.build
    raw = chr(10).join(["Rarity: Unique", "Uhtred's Chalice", "Transcendent Mana Flask", "Item Level: 82", "Implicits: 0",
                        "250% increased Amount Recovered", "70% reduced Recovery rate", "55% reduced Charges",
                        "Lose 5% Life per second while you have no Runic Ward during Effect",
                        "Mana Recovery from Flasks can Overflow maximum Mana during Effect"])
    belt = chr(10).join(["Rarity: Rare", "Test Belt", "Heavy Belt", "Item Level: 82", "Implicits: 0",
                         "Flasks gain 1 charges per Second"])
    build.call("equip", slot="Belt", raw=belt, fields=[])
    build.call("equip", slot="Flask 2", raw=raw, active=True, fields=[])
    build.equipped["Flask 2"] = ItemOption("Uhtred's Chalice", "Transcendent Mana Flask", "Flask", None, raw, True, None,
                                           "found", 82)
    search.settle()
    stats = build.call("stats", fields=["Life", "Ward"])
    info = build.call("flaskData", raws=[raw])["results"][0]
    up = flasks.uptime(info, flasks.Charges.of(build), "Mana")
    print("PROBE uhtred", stats, up, build.recovery_sources.get("LifeFlaskDrain"))
    assert stats.get("Ward", 0) <= 0 and 0 < up
    assert build.recovery_sources["LifeFlaskDrain"] == pytest.approx(-0.05 * stats["Life"] * up, rel=1e-6)


def test_zenith_on_the_main_spell_counts_at_its_share_above_ninety_percent_mana(engine):
    """MECHC26 (PATCH_CHECK MC-3): PoB gates Zenith on FullMana, which nothing sets (0 before); the support's 30% more
    Spell damage counts x the share above 90% of maximum Mana: none on a bare build that can't hold its Mana, more with a
    large pool and regeneration."""
    from builder.search.assumptions import ZENITH_STAT

    search = spark_with(engine, [])
    build = search.build
    main = build.main_group()
    build.set_group(index=main["index"], gems=[{"name": "Spark", "level": 20}, {"name": "Zenith I", "level": 1}],
                    main=True)
    skill = next(s for s in build.call("activeSkills")["skills"] if s["name"] == "Spark" and s.get("group") == main["index"])
    print("PROBE zenith stats", {k: v for k, v in (skill.get("supportStats") or {}).items() if "mana" in k})
    amulet = chr(10).join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0",
                           "+1000 to maximum Mana", "Regenerate 400 Mana per second"])
    build.call("equip", slot="Amulet", raw=amulet, fields=[])
    search.settle()
    note = next((n for n in search.assumptions.active if n["label"] == "Zenith: above 90% of maximum Mana*"), None)
    print("PROBE zenith", note)
    assert note is not None and not note["value"].startswith("0%")
    mod = next(m for m in search.assumptions.mods if m.get("line") == "1% more Spell Damage" and m.get("skill") == "Spark")
    assert 0 < mod["scale"] <= 30
    assert ZENITH_STAT


def test_leylines_count_at_the_users_seventy_five_percent_with_inside_and_outside_rows(engine, monkeypatch):
    """MECHC26 (PATCH_CHECK MA-11; THE USER, 15 Nov: "assume you're trying to stand in them if you take the ability, so
    75% with a note in the build result showing dps for both inside and outside"): the Leylines gem switches PoB's "on a
    Leyline" box on at 75% of the fight (weigh_uptimes), and the play guide gives DPS inside (100%) and outside (0%)."""
    from builder.search import play_guide

    search = spark_with(engine, [])
    build = search.build
    assert "onLeyline" not in search.conditions.active
    build.call("addSkillGroup", text="Leylines 20/0 1")
    search.settle()
    # (MECHC51, RESEARCH44 R44-6) the bare build has no Runic Ward: a Leyline dissipates at once, no bonus
    print("PROBE leylines no Ward", search.conditions.active.get("onLeyline"), search.conditions.uptimes.get("onLeyline"))
    assert not search.conditions.uptimes.get("onLeyline")
    # with a Ward pool its drain can't empty (conditions.leyline_cycle), the user's 75% stands
    from builder.search import conditions as conditions_mod

    monkeypatch.setattr(conditions_mod.Conditions, "_leyline_inputs", lambda self: (100000.0, 10.0, 0.0))
    search.settle()
    print("PROBE leylines", search.conditions.active.get("onLeyline"), search.conditions.uptimes.get("onLeyline"))
    assert search.conditions.uptimes.get("onLeyline") == pytest.approx(0.75)
    assert "the user, 15 Nov" in search.conditions.active["onLeyline"]["evidence"]
    search.weigh_uptimes()
    headline = build.objective.dps(build.stats)
    row = next((r for r in play_guide.guide(search) if r["var"] == "onLeyline"), None)
    print("PROBE leylines row", row)
    assert row is not None and row["dps_without"] < headline < row["dps_with"]
    assert "inside them" in row["play"] and "outside" in row["play"]


def test_impale_counts_the_main_skills_own_extractions(engine):
    """MECH76 (an UNDERCOUNT before: PoB forces ImpaleChance 0, MECH75's probe): a 100% Impale ring on Boneshatter. The
    bridge publishes the chance from the mod list; each hit Extracts the last hit's Impale, 30% of its Physical hit;
    the bridge's DERIVED.impale gives the same per what-if. With the Impale support ("cannot Extract") it gains 0."""
    from builder.search import assumptions as amod

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    ring = chr(10).join(["Rarity: Rare", "Test Ring", "Ruby Ring", "Item Level: 82", "Implicits: 0",
                         "100% chance to Impale Enemies on Hit with Attacks"])
    build.call("equip", slot="Ring 1", raw=ring, fields=[])
    row = build.call("stats", fields=models.IMPALE_FIELDS)
    print("PROBE impale row", row)
    from builder import rules10
    if rules10.on():
        # (R10 MECHBB1, 1.0.0 line 565: a hit that can Impale can't Extract: the ring's Boneshatter Extracts nothing of
        # its own; the 0.5 path below runs with POE2_RULES=0.5)
        assert row["LedgerImpaleChance"] == pytest.approx(100) and row["LedgerImpaleExtract"] == 0
        own, other, mods, notes = amod.impale(build, models.Skill.of({"name": "Boneshatter"}), [])
        assert own == 0 and "can't Extract" in notes[0]["basis"]
        return
    assert row["LedgerImpaleChance"] == pytest.approx(100) and row["LedgerImpaleExtract"] == pytest.approx(1)
    assert row["LedgerImpaleEffect"] == pytest.approx(1) and row["LedgerImpaleCount"] == pytest.approx(1)
    skill = models.Skill.of({"name": "Boneshatter"})
    own, other, mods, notes = amod.impale(build, skill, [])
    print("PROBE impale", own, other, notes)
    part = models.impale_parts(row)
    assert own > 0 and own == pytest.approx(part["hits"] * part["magnitude"]) and other == 0
    crit = min(number_of(row.get("CritChance") or row.get("MainHand.CritChance")), 100) / 100
    phys = (number_of(row.get("PhysicalHitAverage") or row.get("MainHand.PhysicalHitAverage")) * (1 - crit)
            + number_of(row.get("PhysicalCritAverage") or row.get("MainHand.PhysicalCritAverage")) * crit)
    assert part["magnitude"] == pytest.approx(0.3 * phys)
    # (MECHC38: the build's other assumptions kept, the BossChill ActionSpeed among them, which `own` was read with)
    build.call("setAssumptions", mods=[*(search.assumptions.mods or []), *mods], fields=["CombinedDPS"])
    stats = build.call("nodeDeltas", cases=[{}], fields=["LedgerAddedDPS", "CombinedDPS"])["results"][0]  # (a what-if)
    print("PROBE impale bridge", stats)
    assert number_of(stats.get("LedgerAddedDPS")) == pytest.approx(own, rel=0.01)
    main = build.main_group()
    old = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in main["gems"]]
    build.set_group(index=main["index"], gems=[*old, {"name": "Impale", "level": 1, "quality": 0}])
    row = build.call("stats", fields=models.IMPALE_FIELDS)
    own, other, mods, notes = amod.impale(build, skill, [])
    print("PROBE impale support", row.get("LedgerImpaleExtract"), own, notes)
    assert row["LedgerImpaleExtract"] == 0 and own == 0 and "can't Extract" in notes[0]["basis"]
    assert row.get("LedgerImpaleNoExtractGem") == "Impale"


def test_infernal_legion_marks_its_minion_skill_for_the_ignited_box_on_a_real_build(engine):
    """MECHB31 (the manager 06:59, MECH76's hook): the bridge reports Infernal Legion's own stat on every activeSkills
    call (modelSupportStats), so models.infernal_legion_ignited finds the supported Skeletal Brutes from a plain call:
    the boss Ignited all fight; without the support, 0."""
    payload = make_payload(BuildRequest(main_skill="Skeletal Brute", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Skeletal Brute"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build

    def ignited():
        found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
        return models.infernal_legion_ignited(found, None, {})

    assert ignited()[0] == 0.0
    group = next(x for x in build.groups() if any(y["name"].startswith("Skeletal Brute") for y in x["gems"]))
    gems = [{k: y.get(k) for k in ("name", "support", "level", "quality", "enabled")} for y in group["gems"]]
    gems.append({"name": "Infernal Legion II", "support": True, "level": 20, "quality": 0, "enabled": True})
    build.call("setGroup", index=group["index"], gems=gems, fields=[])
    share, how = ignited()
    assert share == 1.0 and "Skeletal Brute" in how


def test_demon_form_counts_the_demonflame_and_time_in_the_form_the_build_sustains(engine):
    """MECHC28 (PATCH_CHECK S2-4 / K1-o4, an OVERCOUNT before: PoB kept every Demon Form build in the form all fight at
    its placeholder 10 Demonflame): Assumptions.demon_form moves PoB's Demonflame to the stint average from the build's
    Life flows, and the "in Demon Form" box counts at its share of the fight (or is switched off)."""
    search = spark_with(engine, [])
    build = search.build
    build.call("addSkillGroup", text="Demon Form 20/0 1")
    search.settle()
    note = next((n for n in search.assumptions.active if n["label"] == "Demon Form: Demonflame and time in the form*"),
                None)
    print("PROBE demon", note, search.conditions.active.get("inDemonForm"), search.conditions.uptimes.get("inDemonForm"),
          getattr(build, "demon_form", None))
    assert note is not None and "PoB: 10" in note["value"]
    assert "Spellslinger" not in note["basis"]  # (a meta group fires on its own: not a non-Spell press)
    share, how = build.demon_form
    assert 0.0 <= share <= 1.0 and how
    if share < 1.0:  # (a lower Demonflame average, or the form off part of the fight)
        assert any(m.get("name") == "Multiplier:DemonFlameStacks" for m in search.assumptions.mods) or share == 0.0
        if share >= 0.07:
            assert search.conditions.uptimes.get("inDemonForm") == pytest.approx(share, abs=0.01)
        else:  # (PoB's box is on by default: switched off explicitly)
            assert search.conditions.active.get("inDemonForm") is None
            assert not build.call("getConfig")["input"].get("inDemonForm")


def test_mark_of_siphoning_leeches_at_the_bosss_marked_share(engine):
    """MECHC28 (PATCH_CHECK H1-9, an UNDERCOUNT: PoB never reads marked_enemies_leech_physical_attack_damage_taken_as_
    {mana,life}_to_you_permyriad): Mark of Siphoning II in a Mark's group adds PoB's "Leech N% of Physical Attack Damage
    as Mana / Life" at 8% x the boss's Marked share (mark_model's)."""
    search = spark_with(engine, [])
    build = search.build
    build.call("addSkillGroup", text="Sniper's Mark 20/0 1")
    group = next(g for g in build.groups() if any(x["name"] == "Sniper's Mark" for x in g["gems"]))
    build.set_group(index=group["index"], gems=[{"name": "Sniper's Mark", "level": 20},
                                                {"name": "Mark of Siphoning II", "level": 1}])
    search.settle()
    note = next((n for n in search.assumptions.active if n["label"] == "Mark of Siphoning: leech while the boss is Marked*"),
                None)
    lines = [m for m in search.assumptions.mods if str(m.get("line", "")).startswith("Leech 1% of Physical Attack Damage")]
    print("PROBE siphoning", note, lines)
    assert note is not None
    if note["value"] != "0":
        assert {m["line"] for m in lines} == {"Leech 1% of Physical Attack Damage as Mana",
                                              "Leech 1% of Physical Attack Damage as Life"}
        assert all(0 < m["scale"] <= 8 for m in lines)


def test_trinity_affinity_reaches_pob_from_the_main_skills_hits(engine):
    """MECHC29 (PATCH_CHECK MA-5, an UNDERCOUNT before): PoB's "Total Resonance Count" for Trinity was never set (its
    more Elemental damage per 30 Affinity counted 0). Spark's hits are Lightning only: about 100 Lightning Affinity."""
    search = spark_with(engine, [])
    build = search.build
    before = build.objective.dps(build.stats)
    build.call("addSkillGroup", text="Trinity 20/0 1")
    search.settle()
    got = search.conditions.active.get("configResonanceCount")
    print("PROBE trinity", got, before, build.objective.dps(build.stats))
    assert got is not None and 90 <= got["value"] <= 100 and "Lightning highest on 100%" in got["evidence"]
    assert build.objective.dps(build.stats) > before


def test_second_wind_three_recovers_life_per_second_of_its_skills_cooldown(engine):
    """MECHC29 (PATCH_CHECK G4-6, an UNDERCOUNT before: PoB never reads restore_%_life_on_skill_use_per_1000_ms_cooldown):
    Second Wind III on a cooldown skill used on cooldown recovers 1% of Life per second of cooldown per use: at most 1%
    of Life a second."""
    from builder.search.assumptions import Assumptions

    search = spark_with(engine, [])
    build = search.build
    hook = Assumptions(build)
    life = build.call("stats", fields=["Life"])["Life"]
    assert hook.second_wind_life(life, "Spark", 1.0)[0] == 0  # (no Second Wind group: second_wind_life finds none)
    build.call("addSkillGroup", text="Frost Bomb 20/0 1\nSecond Wind III 1/0 1")
    got, how = hook.second_wind_life(life, "Spark", 1.0)
    print("PROBE second wind", got, how, life)
    assert 0 < got <= 0.01 * life + 1e-6 and "Second Wind III" in how and "cooldown" in how


def test_temporal_rift_gives_back_its_share_of_the_mana_the_build_cannot_pay(engine):
    """MECHC29 (the manager, 15 Nov 13:14): the bare Spark skeleton can't pay for its spell; Temporal Rift's reset to 4 s
    ago gives back min(1, 4 s x its uses) of that net Mana loss as ManaRiftRecovery, at its own cooldown's rate."""
    from builder.search.assumptions import Assumptions, temporal_rift_uses

    search = spark_with(engine, [])
    build = search.build
    hook = Assumptions(build)
    hook.life_mana_income(build.call("activeSkills")["skills"], "Spark")
    assert build.recovery_sources.get("ManaRiftRecovery", 0.0) == 0.0  # (no Temporal Rift)
    build.call("addSkillGroup", text="Temporal Rift 20/0 1")
    uses = temporal_rift_uses(build)
    notes = hook.life_mana_income(build.call("activeSkills")["skills"], "Spark")
    print("PROBE rift", uses, build.recovery_sources.get("ManaRiftRecovery"), notes[:1])
    assert uses is not None and uses[0] > 0
    assert build.recovery_sources["ManaRiftRecovery"] > 0


def test_soul_eater_from_hits_on_the_unique_boss_reaches_pob_as_skill_speed(engine):
    """MECHC29 (PATCH_CHECK H5-5): "Eat a Soul when you Hit a Unique Enemy, no more than once every 0.5 seconds" (PoB
    parses nothing) gives souls from the main skill's hits; each is 1% increased Skill Speed (the game's rule), on PoB as
    its own Skill Speed line, never PoB's stale 5% / 45 Soul Eater."""
    from builder.search.assumptions import Assumptions

    search = spark_with(engine, [])
    build = search.build
    hook = Assumptions(build)
    assert hook.soul_eater() == ([], [])
    ring = chr(10).join(["Rarity: Rare", "Test Loop", "Iron Ring", "Item Level: 82", "Implicits: 0",
                         "Eat a Soul when you Hit a Unique Enemy, no more than once every 0.5 seconds"])
    build.call("equip", slot="Ring 1", raw=ring, fields=[])
    mods, notes = hook.soul_eater()
    print("PROBE souls", notes)
    assert notes and "Skill Speed" in notes[0]["value"] and "not PoB's stale" in notes[0]["basis"]
    assert mods and 0 < mods[0].get("scale", mods[0].get("value", 0)) <= 50


def test_sigil_of_power_stages_from_mana_spent_with_inside_and_outside_rows(engine):
    """MECHC29 (the manager, 16:11: Sigil of Power at the user's Leylines 75%, LOW, with inside / outside rows): PoB's
    placeholder 1 stage is replaced by conditions.sigil_stages (0 set explicitly when nothing is spent), and the play guide
    gives the DPS standing in it and outside it."""
    from builder.search import play_guide

    search = spark_with(engine, [])
    build = search.build
    build.call("addSkillGroup", text="Sigil of Power 20/0 1")
    search.settle()
    got = search.conditions.active.get("sigilOfPowerStages")
    print("PROBE sigil", got)
    assert got is not None and "50% of" in got["evidence"] and "Leylines" in got["evidence"]
    assert 0 <= got["value"] <= 4 * 0.75
    if got["value"] > 0:
        headline = build.objective.dps(build.stats)
        row = next((r for r in play_guide.guide(search) if r["var"] == "sigilOfPowerStages"), None)
        print("PROBE sigil row", row)
        if row is None:  # (MECHC39: the guide skips a condition moving DPS under play_guide.MIN_CHANGE; with the boss's
            # Freeze, Spark spends less Mana, under one stage on average: POE2T3718 read 0.45)
            assert got["value"] < 1
        else:
            assert row["dps_without"] <= headline <= row["dps_with"] and "inside" in row["play"]


def _skeleton_search(engine, main: str, ascendancy: str):
    from builder.request.schema import Choices

    payload = make_payload(BuildRequest(main_skill=main, ascendancies=[ascendancy], require=Choices()))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def test_resonating_shield_heavy_stuns_you_from_blocked_hits(engine):
    """MECHC30: channelling Resonating Shield holds the shield raised and the bar never decays, so the boss's blocked hits
    Heavy Stun you (0.65 x hit / Stun Threshold each, 3 s per stun); the stunned share comes off the main skill's time."""
    from builder.search import recovery
    from builder.search.assumptions import Assumptions

    search = _skeleton_search(engine, "Resonating Shield", "Titan")
    build = search.build
    share, rate, how = recovery.channel_stun_of(build, "Resonating Shield")
    print("PROBE resonating", share, rate, how)
    assert 0 <= share < 1 and "never decays" in how and "HeavyStunDamageScalePlayer" in how
    mods, notes = Assumptions(build).heavy_stunned_self("Resonating Shield")
    assert notes and "Heavily Stunned" in notes[0]["label"]
    speed = [m for m in mods if m.get("kind") == "Line"]
    if share > 0:
        assert speed and speed[0]["scale"] == pytest.approx(-100 * share, abs=0.01)
    # the raised shield Blocks every Blockable hit outside the stunned share (PoB's 90% cap)
    raw = {m["name"]: m for m in mods if m.get("kind") == "Raw"}
    assert raw["BlockChanceMax"]["value"] == pytest.approx(min(90.0, 100 * (1 - share)), abs=0.01)
    search.resolve()  # (on PoB: its EffectiveBlockChance, which every defence reader sees)
    share = recovery.channel_stun_of(build, "Resonating Shield")[0]
    read = build.call("stats", fields=["EffectiveBlockChance", "EvadeChance"])
    block = read["EffectiveBlockChance"]
    print("PROBE resonating block", share, block, "evade", read["EvadeChance"])
    assert block == pytest.approx(min(90.0, 100 * (1 - share)), abs=1.0)
    assert read["EvadeChance"] == 0  # (no Evasion raised or stunned: the manager's ruling, 15 Nov 20:55)
    assert "CannotEvade" in raw
    assert recovery.channel_stun_of(build, "Spark") == (0.0, 0.0, "")


def test_parry_heavy_stun_reads_the_builds_threshold(engine):
    """MECHC30: Parry's chance to Heavy Stun you per parry from the build's own Stun Threshold at x0.6."""
    from builder.search import recovery

    search = _skeleton_search(engine, "Parry", "Titan")
    chance, how = recovery.parry_stun_of(search.build)
    print("PROBE parry", chance, how)
    assert 0 <= chance <= 1 and "x0.60" in how and "Parry's own -40% final" in how


def test_sanguis_heroum_consecrated_ground_at_its_charm_uses(engine):
    """MECHC30 (PATCH_CHECK MD-3): Sanguis Heroum's "Creates Consecrated Ground on use" lays 4 s of ground per charm use;
    you stand in it 75% of that (the user's Leylines reasoning); the regen and reduced Curse effect go on PoB weighted by
    the share (PoB's own box was never set)."""
    import json

    from builder.search.assumptions import Assumptions
    from builder.search.context import ItemOption

    search = spark_with(engine, [])
    build = search.build
    hook = Assumptions(build)
    assert hook.consecrated_ground() == ([], [])
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "data" / "pob-bb52d6b368" / "uniques.json"
    data = json.load(open(path, encoding="utf8"))
    raw = next(u["raw"] for u in data["uniques"] if u["name"] == "Sanguis Heroum")
    charm = ItemOption(name="Sanguis Heroum", base="Staunching Charm", type="Charm", sub_type=None, raw=raw, unique=True,
                       price=1.0, confidence="high", level=1)
    build.equip("Charm 1", charm)
    mods, notes = hook.consecrated_ground()
    print("PROBE consecrated", mods, notes)
    assert notes and "Sanguis Heroum" in notes[0]["basis"] and "Leylines" in notes[0]["basis"]
    for mod in mods:
        assert 0 < mod["scale"] <= 50 * 0.75 + 1e-6


def test_an_assumption_override_beats_turtle_charms_and_the_new_tags_reach_pob(engine):
    """MECHC32 (probe, LANE_RULES: "PoB already does X" needs a probe): Turtle Charm's "Maximum Block chance is 75%" is a
    passive OVERRIDE; our assumption OVERRIDE joins env.modDB first (the config tab's mods, CalcSetup 1033, before the
    passives', 1789) and ModDB:Override takes the first, so the lower reading lands. raw_mod's not_condition and slots
    reach PoB as a negated Condition and a SlotName tag (Stalking Panther's once-doubling)."""
    search = _skeleton_search(engine, "Shield Charge", "Warbringer")
    build = search.build
    build.call("allocate", add=[52068], fields=[])  # Turtle Charm
    build.call("setAssumptions", mods=[], fields=[])
    assert build.call("stats", fields=["BlockChanceMax"])["BlockChanceMax"] == 75
    turtle = models.raw_mod("BlockChanceMax", "OVERRIDE", 60, tag="TurtleCharm")
    build.call("setAssumptions", mods=[turtle], fields=[])
    assert build.call("stats", fields=["BlockChanceMax"])["BlockChanceMax"] == 60
    life = build.call("stats", fields=["Life"])["Life"]
    build.call("setAssumptions", mods=[models.raw_mod("Life", "MORE", -50, not_condition="BeenHitRecently")], fields=[])
    halved = build.call("stats", fields=["Life"])["Life"]
    build.call("setAssumptions", mods=[models.raw_mod("Life", "MORE", -50, condition="BeenHitRecently")], fields=[])
    kept = build.call("stats", fields=["Life"])["Life"]
    build.call("setAssumptions", mods=[models.raw_mod("Life", "MORE", -50, slots=["Helmet", "Boots", "Gloves"])],
               fields=[])
    slotted = build.call("stats", fields=["Life"])["Life"]
    print("PROBE turtle / tags", life, halved, kept, slotted)
    # (whichever way the tool sets Been Hit Recently, exactly one of the two applies; Life isn't a slot's defence, so the
    # SlotName-tagged mod doesn't touch it)
    assert sorted([halved, kept]) == [pytest.approx(life / 2, abs=2), pytest.approx(life)]
    assert slotted == pytest.approx(life)
    build.call("setAssumptions", mods=[], fields=[])


def test_pobs_shocked_box_ignores_the_effect_of_shock_on_you(engine):
    """MECHC33 (probe, LANE_RULES; RESEARCH28 R28-5): PoB's "Are you Shocked?" box (ConfigOptions 1100) adds a flat 15%
    DamageTaken INC under Condition:Shocked; "N% reduced effect of Shock on you" (SelfShockEffect) only sets PoB's
    SelfShockEffect output (CalcDefence 2049), not the box. So conditions.self_shock_taken_mods scales the whole 20% by
    the build's own Shock-effect-on-you lines, not only the 5% above PoB's box."""
    search = _skeleton_search(engine, "Shield Charge", "Warbringer")
    build = search.build
    fields = ["PhysicalTakenHit", "FireTakenHit", "SelfShockEffect"]
    build.call("setAssumptions", mods=[], fields=[])
    off = build.call("setConfig", vars={"conditionShocked": False}, fields=fields)["stats"]
    on = build.call("setConfig", vars={"conditionShocked": True}, fields=fields)["stats"]
    build.call("setAssumptions", mods=[models.raw_mod("SelfShockEffect", "INC", -50, tag="ShockProbe")], fields=[])
    reduced = build.call("stats", fields=fields)
    print("PROBE shocked box", off, on, reduced)
    assert on["PhysicalTakenHit"] == pytest.approx(off["PhysicalTakenHit"] * 1.15, rel=0.02)  # (the box's 15%)
    assert reduced["SelfShockEffect"] == pytest.approx(on["SelfShockEffect"] / 2)  # (the line reaches PoB...)
    assert reduced["PhysicalTakenHit"] == pytest.approx(on["PhysicalTakenHit"])  # (...but doesn't scale the box)
    build.call("setAssumptions", mods=[], fields=[])
    build.call("setConfig", vars={"conditionShocked": False}, fields=[])


def test_pobs_current_energy_shield_box_reads_its_placeholder_unless_set(engine):
    """MECHC33 (probe, LANE_RULES): PoB's "Current Energy Shield percentage" box (ConfigOptions 157) is a "count" box with
    a placeholder of 100, and ConfigTab:BuildModList (1184-1187) applies the placeholder while the input is unset or 0.
    So unless the tool sets it, The Mutable Star's "1% more Armour per 1% current Energy Shield" (and Silks of
    Veneration's line, the same box) read 100%; an input of 0 reads 100% too, so conditions.CURRENT_ES_EMPTY stands in
    for 0."""
    from builder.search import conditions

    search = _skeleton_search(engine, "Shield Charge", "Warbringer")
    build = search.build
    star = models.line("Defend against Hits as though you had 1% more Armour per 1% current Energy Shield")
    fields = ["PhysicalTakenHit", "Armour", "ArmourDefense"]
    build.call("setAssumptions", mods=[], fields=[])
    bare = build.call("stats", fields=fields)
    build.call("setAssumptions", mods=[star], fields=[])
    unset = build.call("stats", fields=fields)
    zero = build.call("setConfig", vars={"multiplierCurrentEnergyShield": 0}, fields=fields)["stats"]
    half = build.call("setConfig", vars={"multiplierCurrentEnergyShield": 50}, fields=fields)["stats"]
    full = build.call("setConfig", vars={"multiplierCurrentEnergyShield": 100}, fields=fields)["stats"]
    empty = build.call("setConfig", vars={"multiplierCurrentEnergyShield": conditions.CURRENT_ES_EMPTY},
                       fields=fields)["stats"]
    print("PROBE current ES box", bare, unset, zero, half, full, empty)
    assert bare["Armour"] > 0
    assert unset["PhysicalTakenHit"] == pytest.approx(full["PhysicalTakenHit"])
    assert full["PhysicalTakenHit"] < bare["PhysicalTakenHit"]
    assert zero["PhysicalTakenHit"] == pytest.approx(full["PhysicalTakenHit"])  # (0 reads the placeholder)
    assert full["PhysicalTakenHit"] <= half["PhysicalTakenHit"] < bare["PhysicalTakenHit"]
    assert half["ArmourDefense"] == pytest.approx(full["ArmourDefense"] / 2)  # (the box's value reaches PoB)
    assert empty["PhysicalTakenHit"] == pytest.approx(bare["PhysicalTakenHit"], rel=1e-4)
    build.call("setAssumptions", mods=[], fields=[])
    build.call("setConfig", vars={"multiplierCurrentEnergyShield": False}, fields=[])


def test_flameblasts_per_minute_cost_runs_all_fight_in_pob_and_a_skill_cost_more_scales_it(engine):
    """MECHC33 (probe, LANE_RULES; GEM15's find): PoB charges Flameblast's per-minute Mana cost all fight
    (ManaPerSecondCost = the level's per-minute cost / 60 x its multipliers) though it releases once per 10 s cooldown;
    its ChannelTime is the stages' channel per release. A skill-tagged ManaCost MORE scales that per-second cost and not
    its damage (it has no upfront cost), which is how recovery.channel_cost_share's share is applied."""
    from builder.search import recovery

    search = _skeleton_search(engine, "Flameblast", "Stormweaver")
    build = search.build
    fields = [*recovery.CHANNEL_COST_FIELDS, "ManaCost", "ManaPerSecondCost", "AverageDamage", "FullDPS"]
    build.call("setAssumptions", mods=[], fields=[])
    bare = build.call("stats", fields=fields)
    build.call("setAssumptions", mods=[models.raw_mod("ManaCost", "MORE", -50, skill="Flameblast")], fields=[])
    halved = build.call("stats", fields=fields)
    print("PROBE flameblast cost", bare, halved, recovery.channel_cost_share(bare, "Flameblast"))
    # (MECHC34, R28-14: the cooldown starts at release, so a release comes every channel + cooldown; PoB's Speed shown
    # beside 1 / cooldown and 1 / (channel + cooldown), for GEM's DPS rate)
    # (FIXUP11: 1.0 Flameblast has no cooldown, overlay act_int.lua FlameblastPlayer, 1.0.0 patch note l.930; the
    # cooldown asserts hold over PoB's 0.5 data only)
    from builder.pob import data10

    cooldown = models.number(bare.get("Cooldown"))
    print("PROBE flameblast rate: PoB Speed", bare.get("Speed"), "cooldown", cooldown, "channel", bare["ChannelTime"])
    assert bare["ManaPerSecondCost"] > 0 and not bare.get("ManaCost")
    assert bare["ChannelTime"] > 0 and (cooldown == 0 if data10.active() else cooldown > 0)
    assert halved["ManaPerSecondCost"] == pytest.approx(bare["ManaPerSecondCost"] / 2, rel=0.02)
    assert halved["AverageDamage"] == pytest.approx(bare["AverageDamage"])
    share = recovery.channel_cost_share(bare, "Flameblast")[0]
    # (FIXUP11: with no cooldown over 1.0 it channels all fight, so its cost runs all fight: share 1; probe POE2T32450)
    assert share == 1.0 if data10.active() else 0 < share < 1
    build.call("setAssumptions", mods=[], fields=[])


def test_the_bosses_own_armour_evasion_and_no_penetration_reach_pob(engine):
    """MECHC34 (probe, LANE_RULES; RESEARCH28 R28-11 CD-1..3): with the boxes cleared PoB reads its Pinnacle preset's
    placeholders (3% penetration of your elemental resistances, Armour 150% / Evasion 124.9% of the level-82 table);
    bosses.defence_vars writes the game's (no penetration; the worst case's Armour +80%, Evasion +40%). Before / after:
    the Fire taken from the boss's hit drops without the 3%; the attack's hit chance and DPS move with the boss's Evasion
    and Armour."""
    from builder.search import bosses

    search = _skeleton_search(engine, "Shield Charge", "Warbringer")
    build = search.build
    fields = ["FireTakenHit", "ColdTakenHit", "LightningTakenHit", "HitChance", "TotalDPS"]
    clear = {k: False for k in bosses.defence_vars()}
    # (penetration only cuts a positive resistance: the skeleton gets resistances to show it)
    build.call("setAssumptions", mods=[models.line("+150% to all Elemental Resistances")], fields=[])
    ours = build.call("setConfig", vars=bosses.defence_vars(), fields=fields)["stats"]
    pob = build.call("setConfig", vars=clear, fields=fields)["stats"]
    ash = build.call("setConfig", vars=bosses.defence_vars("Arbiter of Ash"), fields=fields)["stats"]
    print("PROBE boss defences: ours (worst case)", ours, "PoB's Pinnacle placeholders", pob, "Arbiter of Ash", ash)
    for t in ("Fire", "Cold", "Lightning"):
        if pob[f"{t}TakenHit"] > 0:
            assert ours[f"{t}TakenHit"] < pob[f"{t}TakenHit"]  # (no 3% penetration)
    assert ours["HitChance"] <= pob["HitChance"] <= ash["HitChance"]  # (Evasion 1,317 > PoB's 1,175 > Ash's 941)
    assert ours["TotalDPS"] < pob["TotalDPS"] < ash["TotalDPS"]  # (Armour 9,675 > PoB's 8,063 > Ash's 6,450)
    build.call("setConfig", vars=bosses.defence_vars(), fields=[])
    build.call("setAssumptions", mods=[], fields=[])


def test_twister_hits_on_the_boss_rise_with_its_twisters(engine):
    """MECHC35 (the user's answer 16 Nov ~21:10: "it depends on the number of twisters"): the twister-count reading is
    the headline: the main skill's DPS x hits a cast (PoB scores one hit a use); more twisters, more hits, never past k."""
    from builder.search import bosses, models, recovery
    from builder.search.assumptions import Assumptions

    search = _skeleton_search(engine, "Twister", "Amazon")
    pay_mana(search)  # (MECHD24)
    build = search.build

    def read():
        mods, notes, _ = Assumptions(build).models(build.call("activeSkills")["skills"])
        dps = [m for m in mods if m.get("name") == "DPS" and m.get("skill") == recovery.TWISTER]
        note = next(n for n in notes if n["label"].startswith("Twister hits on the boss"))
        seen = build.call("stats", fields=list(recovery.TWISTER_FIELDS))
        return dps, note, seen

    one, one_note, one_seen = read()
    build.call("setAssumptions", mods=[models.raw_mod("ProjectileCount", "BASE", 8)], fields=[])
    many, many_note, many_seen = read()
    build.call("setAssumptions", mods=[], fields=[])
    print("PROBE twister", one_seen, one, one_note["value"], "|", many_seen, many, many_note["value"])
    head_one = float(one_note["value"].split()[0])
    head_many = float(many_note["value"].split()[0])
    k = int(many_seen.get("Duration", 3.0) / recovery.twister_interval() + 1e-9) + 1  # (R10 MECHBB1: 1.0's 1 s)
    assert many_seen["ProjectileCount"] > one_seen["ProjectileCount"]
    assert 1 < head_one < head_many <= k and "open arena: 1" in many_note["value"]
    # (MECHC68: the note shows hits a cast to two decimals, so +-0.5 points; the exact head is twister_hits' with the
    # boss's stay in the roam space)
    assert many and many[0]["value"] == pytest.approx((head_many - 1) * 100, abs=0.5)
    boss = {"_boss": getattr(getattr(build.ctx, "request", None), "boss", None) or bosses.DEFAULT}
    exact = recovery.twister_hits(many_seen, bosses.hit_radius(boss)[0], boss)[0]
    assert many[0]["value"] == pytest.approx((exact - 1) * 100, abs=0.01)
    assert exact < recovery.twister_hits(many_seen, bosses.hit_radius(boss)[0])[0]  # (the boss walks out: fewer)

    # (MECHC44) Twister carries skill_can_add_multiple_charges_per_action (game files; PoB's TwisterPlayer stats): its
    # on-hit charge lines roll on each of its hits a cast, the same headline its DPS uses
    ring = chr(10).join(["Rarity: Rare", "Test Ring", "Ruby Ring", "Item Level: 82", "Implicits: 0",
                         "20% chance to gain a Frenzy Charge on Hit"])
    build.call("setAssumptions", mods=[models.raw_mod("ProjectileCount", "BASE", 8)], fields=[])
    build.call("equip", slot="Ring 1", raw=ring, fields=[])
    found = search.conditions.evidence()
    build.call("setAssumptions", mods=[], fields=[])
    basis = found["overrideFrenzyCharges"][1]
    print("PROBE twister charges", found["overrideFrenzyCharges"])
    assert f"{head_many:.2f} hits a use, each may grant" in basis and "at one hit a use" in basis


def test_your_curses_reflected_back_to_you_curse_you_through_pobs_own_path(engine):
    """MECH84 (COV38's downside sweep, an OVERCOUNT): Atziri's Allure on Enfeeble puts Enfeeble on you too (PoB parses
    no reflection): bridge.cursesInflicted names it, supported; conditions.reflected_curse_mods turns it into PoB's
    ExtraCurse applyToPlayer, and Enfeeble's less damage then lowers your own hit."""
    from builder.search import conditions as cmod

    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.set_group(gems=[{"name": "Enfeeble", "level": 10, "quality": 0},
                          {"name": "Atziri's Allure", "level": 1, "quality": 0}])
    curses = build.call("cursesInflicted")["curses"]
    print("PROBE curses", curses)
    enfeeble = next(c for c in curses if c["name"] == "Enfeeble")
    # (FIXUP11: 1.0 Atziri's Allure lost support_atziri_curse_effect_+%_final -20, overlay sup_int.lua
    # SupportAtzirisAllurePlayer: its "more" is 1 over the approved 1.0 data overlay)
    from builder.pob import data10

    assert enfeeble["atziri"] and enfeeble["skillId"] == "EnfeeblePlayer"
    assert enfeeble["more"] == pytest.approx(1.0) if data10.active() else enfeeble["more"] < 1  # (0.5: 20% less)
    mods, how = cmod.reflected_curse_mods([], curses)
    assert mods and mods[0]["name"] == "ExtraCurse" and "Atziri's Allure" in how
    assert cmod.reflected_curse_mods([], [{**enfeeble, "atziri": False}]) == ([], "")
    assert cmod.reflected_curse_mods(["Curses you inflict are reflected back to you"],
                                     [{**enfeeble, "atziri": False}])[0]
    fields = ["AverageHit", "TotalDPS"]
    plain = build.call("setAssumptions", mods=[], fields=fields)["stats"]
    cursed = build.call("setAssumptions", mods=mods, fields=fields)["stats"]
    print("PROBE hit", plain, cursed)
    assert cursed["AverageHit"] < plain["AverageHit"] * 0.99
    # the lower row: without carrying your curse-effect modifiers, the 20% less of Atziri's isn't on you, so more
    bare = build.call("setAssumptions", mods=mods[:1], fields=fields)["stats"]
    print("PROBE bare", bare)
    # (FIXUP11: 1.0's Atziri's Allure has no 20% less, so the carried curse effect moves nothing over the 1.0 overlay)
    if data10.active():
        assert cursed["AverageHit"] == pytest.approx(bare["AverageHit"])
    else:
        assert cursed["AverageHit"] > bare["AverageHit"]
    build.call("setAssumptions", mods=[], fields=[])


def test_your_hits_cannot_stun_zeroes_heavy_and_light_stuns(engine):
    """MECH84 (COV38's downside sweep, an OVERCOUNT): "Your Hits cannot Stun enemies" (PoB parses nothing) zeroes PoB's
    Heavy Stun buildup through its own CannotHeavyStun flag, and the bridge's Flag:CannotStun stops Light Stuns."""
    from builder.search import conditions as cmod

    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    mods, how = cmod.cannot_stun_mods(["Your Hits cannot Stun enemies"])
    assert len(mods) == 2 and "never Heavy Stunned" in how
    assert cmod.cannot_stun_mods(["Your Hits cannot be Evaded"]) == ([], "")
    fields = ["HeavyStunBuildupAvg", "Flag:CannotStun"]
    plain = build.call("setAssumptions", mods=[], fields=fields)["stats"]
    barred = build.call("setAssumptions", mods=mods, fields=fields)["stats"]
    print("PROBE stun", plain, barred)
    assert plain["Flag:CannotStun"] is False and barred["Flag:CannotStun"] is True
    assert plain["HeavyStunBuildupAvg"] > 0 and barred["HeavyStunBuildupAvg"] == 0
    assert models.light_stun_rate({**barred, "Speed": 2, "LightningHitAverage": 10 ** 9})[0] == 0
    assert models.heavy_stun_rate({**plain, "Flag:CannotStun": True})[0] == 0
    build.call("setAssumptions", mods=[], fields=[])


def test_thorns_hits_build_up_the_boss_bars_from_pobs_thorns_group(engine, monkeypatch):
    """MECH84 (PATCH_CHECK L4-2): PoB's Thorns group's useRates row carries its own buildup, and Conditions._thorns_fill
    turns MECH-B's Thorns hits a second (models.thorns_procs, stood in for here) into a Heavy Stun fill."""
    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("equip", slot="Amulet", raw="\n".join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82",
                                                      "Implicits: 0", "150 to 250 Physical Thorns damage"]),
               fields=[])
    group = next(g for g in build.groups() if g["fromItem"] and g["label"] == models.THORNS_GROUP and g["gems"])
    row = build.call("useRates", indices=[group["index"]])["rates"][0]
    print("PROBE thorns row", {k: v for k, v in row.items() if "Buildup" in k or "HitAverage" in k})
    assert row.get("HeavyStunBuildupAvg", 0) > 0
    stats = build.call("stats", fields=models.MODEL_FIELDS)
    monkeypatch.setattr(models, "thorns_procs", lambda r, texts, s, main: (1.0, "stand-in"), raising=False)
    fill = search.conditions._thorns_fill([], stats)
    print("PROBE fill", fill)
    assert fill.get("HeavyStun", 0) > 0 and "stand-in" in fill["how"]
    monkeypatch.delattr(models, "thorns_procs")
    assert search.conditions._thorns_fill([], stats) == {}


def test_burning_inscription_rates_its_ground_from_the_casts_it_supports(engine):
    """MECH84: Burning Inscription on Enfeeble: one Inscription a cast, rated from Enfeeble's group (or the chosen rate,
    else 0), and ignited_ground counts its 4 s ground."""
    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.set_group(gems=[{"name": "Enfeeble", "level": 10, "quality": 0},
                          {"name": "Burning Inscription", "level": 1, "quality": 0}])
    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    stats = build.call("stats", fields=models.MODEL_FIELDS)
    rate, how = search.conditions._inscriptions(groups, stats)
    print("PROBE inscriptions", rate, how)
    assert rate >= 0 and ("Enfeeble" in how or rate == 0)
    makers = search.conditions._ignited_makers([], stats)
    assert "Burning Inscription" in makers


def test_a_second_chill_slows_the_boss_again_when_chills_can_stack(engine):
    """MECH84 (probe POE2T4043): with "Targets can be affected by two of your Chills at the same time", PoB's box slows a
    Chilled boss once whatever the stacks; the bridge's boss-slow wrapper adds the second Chill as its own Slow, so two
    stacks slow it more than one, and without the line the stacks change nothing."""
    payload = make_payload(BuildRequest(main_skill="Frostbolt", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Frostbolt"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build

    def skill_time(lines: list[str], stacks: int) -> float:
        build.call("equip", slot="Amulet", raw="\n".join(["Rarity: Rare", "Test Amulet", "Gold Amulet",
                                                          "Item Level: 82", "Implicits: 0", *lines]), fields=[])
        build.set_config({"conditionEnemyChilled": True, "conditionEnemyChilledEffect": 30, "ChillStacks": stacks})
        return build.call("stats", fields=["enemySkillTime"])["enemySkillTime"]

    two = ["Targets can be affected by two of your Chills at the same time"]
    plain1, plain2 = skill_time([], 1), skill_time([], 2)
    one, both = skill_time(two, 1), skill_time(two, 2)
    print("PROBE chill", plain1, plain2, one, both)
    assert plain1 == pytest.approx(plain2) and one == pytest.approx(plain1)
    assert both > one * 1.1


def test_the_armour_break_readers_take_the_bosses_own_armour(engine):
    """MECH84 (the manager, CD-3 / MECHC34): the Armour Break readers (conditions' Full Break time, Battershout's
    explosion, Ferocious Roar) read bridge.activeSkills' enemyArmour, PoB's enemy base Armour, which MECHC34's
    bosses.defence_vars now sets per boss: the worst case's +80% and the Arbiter of Ash's own reach it unchanged."""
    from builder.search import bosses

    search = _skeleton_search(engine, "Shield Charge", "Warbringer")
    build = search.build
    for name in (None, "Arbiter of Ash"):
        want = bosses.defence_vars(name)["enemyArmour"]
        build.call("setConfig", vars=bosses.defence_vars(name), fields=[])
        got = build.call("activeSkills")["enemyArmour"]
        print("PROBE boss armour", name, want, got)
        assert got == pytest.approx(want)
    build.call("setConfig", vars=bosses.defence_vars(), fields=[])


def test_the_bosss_own_ignite_and_shock_reach_a_real_builds_damage_taken(engine):
    """MECHC37 (the manager's 17 Nov ruling (a)): against the Arbiter of Ash (Fire) the build carries the boss's Ignite as
    BossIgnitePerSecond in Build.added_stats (not PoB's Fire degen: TotalBuildDegen unmoved, so Recharge isn't held at 0)
    and a "The boss Ignites you" row; against the Arbiter of Divinity (Lightning) its Shock raises PoB's damage taken on
    hits (LightningTakenHit) by the average share, with a "The boss Shocks you" row."""
    from builder.request.schema import Choices

    def run(boss: str) -> Search:
        payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"], boss=boss,
                                            require=Choices(skills=["Mana Tempest"])))
        skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
        search = Search(engine, None, payload, skeleton.as_dict(), 0)
        search.setup(quests=False)
        return search

    ash = run("Arbiter of Ash")
    note = next(n for n in ash.assumptions.active if n["label"] == "The boss Ignites you*")
    added = ash.build.added_stats()
    print("PROBE boss Ignite", note["value"], added.get("BossIgnitePerSecond"))
    assert added.get("BossIgnitePerSecond", 0) > 0 and "Fire damage a second" in note["value"]
    assert ash.build.call("stats", fields=["TotalBuildDegen"]).get("TotalBuildDegen", 0) == 0
    divinity = run("Arbiter of Divinity")
    build = divinity.build
    note = next(n for n in divinity.assumptions.active if n["label"] == "The boss Shocks you*")
    with_it = build.call("stats", fields=["LightningTakenHit"])["LightningTakenHit"]
    build.call("setAssumptions", mods=[m for m in divinity.assumptions.mods if m.get("tag") != "BossShock"], fields=[])
    without = build.call("stats", fields=["LightningTakenHit"])["LightningTakenHit"]
    print("PROBE boss Shock", note["value"], with_it, without)
    assert "increased damage taken on average" in note["value"] and with_it > without > 0


def test_the_floors_read_the_bosss_shock_in_full_and_the_headline_its_average(engine):
    """MECHC38 (the manager's ruling (i), 18 Nov 02:30): against the Arbiter of Divinity the boss Shocks the bare Spark
    build 7%+ (and under 99.5%) of the fight, so the Shock is one more part-time effect: the headline's LightningTakenHit
    holds the average, and the floors' all-off recalculation (floor_deltas) holds the Shock in full, a larger hit."""
    from builder.request.schema import Choices
    from builder.search import boss_hits
    from builder.search.inner import LEDGER_VAR

    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"], boss="Arbiter of Divinity",
                                        require=Choices(skills=["Mana Tempest"])))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    share = search.assumptions.ledger_part_time.get(boss_hits.BOSS_SHOCK_FLOOR_KEY, 0.0)
    assert 0.07 <= share < 0.995
    assert LEDGER_VAR + boss_hits.BOSS_SHOCK_FLOOR_KEY in search.part_time()
    on = search.build.call("stats", fields=["LightningTakenHit"])["LightningTakenHit"]
    search.weigh_uptimes()
    deltas = search.build.objective.floor_deltas
    print("PROBE boss Shock in the floors", share, on, deltas)
    assert deltas and deltas[0].get("LightningTakenHit", 0.0) > 0
    note = next(n for n in search.assumptions.active if n["label"] == "The boss Shocks you*")
    assert "the defence floors read it in full" in note["value"]
    # back on the average after the recalculation
    assert search.build.call("stats", fields=["LightningTakenHit"])["LightningTakenHit"] == pytest.approx(on)


def test_guard_up_all_fight_goes_into_pobs_guard_pool_and_raises_the_maximum_hit(engine):
    """MECHC38 (the manager's ruling (ii), 18 Nov): Guard up all fight counts in the floors through PoB's own Guard pool
    (recovery.full_guard_mods: GuardAbsorbRate 100, GuardAbsorbLimit the Guard): every type's maximum hit rises."""
    from builder.search import recovery

    search = spark_with(engine, [])
    build = search.build
    fields = ["PhysicalMaximumHitTaken", "LightningMaximumHitTaken"]
    before = build.call("stats", fields=fields)
    build.call("setAssumptions", mods=search.assumptions.mods + recovery.full_guard_mods(1000.0, 1.0), fields=[])
    after = build.call("stats", fields=fields)
    print("PROBE full Guard", before, after)
    for field in fields:
        assert after[field] > before[field] + 500


def test_the_bosss_chill_slows_a_real_build_and_sierran_inheritance_speeds_it(engine):
    """MECHC38: against the default boss (15% of its hits Cold) the bare Spark build is Chilled part of the fight, so its
    cast rate (PoB's Speed) drops by the average Chill (ActionSpeed INC, tag BossChill); with Sierran Inheritance's
    reversed Chill on a body armour it rises instead (the manager's ruling (iii), R31-1)."""
    search = spark_with(engine, [])
    build = search.build
    note = next(n for n in search.assumptions.active if n["label"] == "The boss Chills you*")
    with_it = build.call("stats", fields=["Speed"])["Speed"]
    build.call("setAssumptions", mods=[m for m in search.assumptions.mods if m.get("tag") != "BossChill"], fields=[])
    without = build.call("stats", fields=["Speed"])["Speed"]
    freeze = next(n for n in search.assumptions.active if n["label"] == "The boss Freezes you*")  # (MECHC39, R31-8)
    print("PROBE boss Chill", note["value"], freeze["value"], with_it, without)
    assert without > with_it > 0
    body = chr(10).join(["Rarity: Unique", "Sierran Inheritance", "Marabout Garb", "Item Level: 82", "Implicits: 0",
                         "All Damage taken from Hits Contributes to Magnitude of Chill inflicted on you",
                         "The Effect of Chill on you is reversed"])
    build.call("equip", slot="Body Armour", raw=body, fields=[])
    search.settle()
    note = next(n for n in search.assumptions.active if n["label"] == "Reversed Chill on you (speed)*")
    reversed_speed = build.call("stats", fields=["Speed"])["Speed"]
    print("PROBE reversed Chill", note["value"], reversed_speed)
    assert reversed_speed > with_it  # (MECHC39: the Freeze still slows it, so not against "without")


def test_a_magic_flasks_removes_line_takes_its_cost_from_the_other_pool(engine):
    """MECHC38 (COV41's routed OVERCOUNT): a magic Mana flask's "Removes 15% of Mana Recovered from Life when used" (PoB
    parses it only in part and never applies it) takes 15% of the flask's Mana recovery a second from Life (the negative
    LifeFlaskDrain field); a Life flask's twin takes 15% of its Life recovery from Mana (ManaFlaskDrain)."""
    from builder.search import flasks
    from builder.search.context import ItemOption

    search = spark_with(engine, [])
    build = search.build
    belt = chr(10).join(["Rarity: Rare", "Test Belt", "Heavy Belt", "Item Level: 82", "Implicits: 0",
                         "Flasks gain 1 charges per Second"])
    build.call("equip", slot="Belt", raw=belt, fields=[])
    mana = chr(10).join(["Rarity: Magic", "Ultimate Mana Flask", "Item Level: 82", "Implicits: 0",
                         "50% increased Mana Recovered", "Removes 15% of Mana Recovered from Life when used"])
    life = chr(10).join(["Rarity: Magic", "Ultimate Life Flask", "Item Level: 82", "Implicits: 0",
                         "50% increased Life Recovered", "Removes 15% of Life Recovered from Mana when used"])
    for slot, raw, name in (("Flask 2", mana, "Ultimate Mana Flask"), ("Flask 1", life, "Ultimate Life Flask")):
        build.call("equip", slot=slot, raw=raw, active=True, fields=[])
        build.equipped[slot] = ItemOption(name, name, "Flask", None, raw, True, None, "found", 82)
    search.settle()
    gain = flasks.Charges.of(build)
    mana_info = build.call("flaskData", raws=[mana])["results"][0]
    life_info = build.call("flaskData", raws=[life])["results"][0]
    mana_rate = flasks.recovery_per_second(mana_info, gain, "Mana", mana, own=True)
    life_rate = flasks.recovery_per_second(life_info, gain, "Life", life, own=True)
    print("PROBE flask cross cost", mana_rate, life_rate, build.recovery_sources.get("LifeFlaskDrain"),
          build.recovery_sources.get("ManaFlaskDrain"))
    assert mana_rate > 0 and life_rate > 0
    assert build.recovery_sources["LifeFlaskDrain"] == pytest.approx(-0.15 * mana_rate, rel=1e-6)
    assert build.recovery_sources["ManaFlaskDrain"] == pytest.approx(-0.15 * life_rate, rel=1e-6)


def test_emergent_vigour_reads_pobs_strength_requirements_into_energy_shield(engine):
    """MECHC38 (COV41's routed UNDERCOUNT): Emergent Vigour's two lines on a Strength body armour put 50% of its Strength
    requirement (PoB's StrRequirementsOnBody Armour) into PoB's EnergyShield BASE."""
    search = spark_with(engine, [])
    build = search.build
    body = chr(10).join(["Rarity: Rare", "Test Body", "Abyssal Cuirass", "Item Level: 82", "Implicits: 0",
                         "Gain Maximum Energy Shield equal to 50% of total",
                         "Strength Requirements of Equipped Armour Items"])
    build.call("equip", slot="Body Armour", raw=body, fields=[])
    search.settle()
    need = build.call("stats", fields=["StrRequirementsOnBody Armour", "EnergyShield"])
    note = next(n for n in search.assumptions.active if n["label"].startswith("Emergent Vigour"))
    with_it = need.get("EnergyShield", 0)
    build.call("setAssumptions", mods=[m for m in search.assumptions.mods if m.get("tag") != "EmergentVigour"], fields=[])
    without = build.call("stats", fields=["EnergyShield"]).get("EnergyShield", 0)
    print("PROBE Emergent Vigour", need, note["value"], with_it, without)
    assert need.get("StrRequirementsOnBody Armour", 0) > 0 and with_it > without


def test_jade_heritage_counts_ten_percent_and_glowswarms_guard_is_only_a_row(engine):
    """MECHC37 (PATCH_CHECK L1-3, H2-4; the manager's 17 Nov ruling (b)): "Gain a stack of Jade every second" (PoB: no
    mod) puts 10% additional Physical Damage Reduction into PoB; Glowswarm's Guard on Mana flask use shows as a row and
    moves no PoB number."""
    from builder.search.context import ItemOption

    search = spark_with(engine, [])
    build = search.build
    fields = ["PhysicalDamageReduction", "Life", "TotalEHP"]
    before = build.call("stats", fields=fields)
    amulet = chr(10).join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0",
                           "Gain a stack of Jade every second"])
    build.call("equip", slot="Amulet", raw=amulet, fields=[])
    search.settle()
    jade = build.call("stats", fields=fields)
    assert any(n["label"] == "Jade Heritage: Jade stacks*" for n in search.assumptions.active)
    mana = chr(10).join(["Rarity: Normal", "Ultimate Mana Flask", "Item Level: 82", "Implicits: 0"])
    ring = chr(10).join(["Rarity: Rare", "Test Ring", "Lazuli Ring", "Item Level: 82", "Implicits: 0",
                         "Using a Mana Flask grants Guard equal to 100% of Flask's recovery amount for 4 seconds"])
    belt = chr(10).join(["Rarity: Rare", "Test Belt", "Heavy Belt", "Item Level: 82", "Implicits: 0",
                         "Flasks gain 1 charges per Second"])
    build.call("equip", slot="Belt", raw=belt, fields=[])
    build.call("equip", slot="Ring 1", raw=ring, fields=[])
    build.call("equip", slot="Flask 2", raw=mana, active=True, fields=[])
    build.equipped["Flask 2"] = ItemOption("Ultimate Mana Flask", "Ultimate Mana Flask", "Flask", None, mana, True, None,
                                           "found", 82)
    search.settle()
    row = next(n for n in search.assumptions.active if n["label"].startswith("Guard from Mana Flask use"))
    print("PROBE jade / guard", before, jade, row["value"])
    assert jade["PhysicalDamageReduction"] == pytest.approx(before["PhysicalDamageReduction"] + 10)
    assert "Guard for 4 s a use" in row["value"]


def test_cov40_drawback_lines_reach_a_real_build(engine):
    """MECHC37 (COV40's routed OVERCOUNTS): with Scold's Bridle's line the build's Physical degen in PoB rises by N% of its
    Mana cost a second and its losses join SelfDamageEvents; The Black Doubt's and The Infinite Pursuit's lines reach
    Build.added_stats (DotBypassesEnergyShield, SelfAilmentChanceInc)."""
    search = spark_with(engine, [])
    build = search.build
    fields = ["PhysicalBuildDegen", "ManaPerSecondCost", "PhysicalTakenDotMult"]
    before = build.call("stats", fields=fields)
    helmet = chr(10).join(["Rarity: Rare", "Test Helmet", "Jade Tiara", "Item Level: 82", "Implicits: 0",
                           "Take 100% of Mana Costs you pay for Skills as Physical Damage"])
    body = chr(10).join(["Rarity: Rare", "Test Robe", "Hexer's Robe", "Item Level: 82", "Implicits: 0",
                         "Damage over Time bypasses your Energy Shield"])
    boots = chr(10).join(["Rarity: Rare", "Test Boots", "Straw Sandals", "Item Level: 82", "Implicits: 0",
                          "90% increased Chance to be afflicted by Ailments when Hit"])
    for slot, raw in (("Helmet", helmet), ("Body Armour", body), ("Boots", boots)):
        build.call("equip", slot=slot, raw=raw, fields=[])
    search.settle()
    after = build.call("stats", fields=fields)
    added = build.added_stats()
    note = next(n for n in search.assumptions.active if n["label"].startswith("Mana costs taken as Physical damage"))
    print("PROBE cov40 drawbacks", before, after, note["value"], {k: added.get(k) for k in (
        "SelfDamagePerSecond", "SelfDamageEvents", "DotBypassesEnergyShield", "SelfAilmentChanceInc")})
    assert after["ManaPerSecondCost"] > 0
    assert after["PhysicalBuildDegen"] - before.get("PhysicalBuildDegen", 0) == pytest.approx(
        after["ManaPerSecondCost"] * after["PhysicalTakenDotMult"], rel=0.05)
    assert added["SelfDamageEvents"] > 0 and added["DotBypassesEnergyShield"] == 1
    assert added["SelfAilmentChanceInc"] == 90.0


def test_full_mana_box_turns_on_for_a_line_that_reads_it(engine):
    """MECHC37 (COV40's routed UNDERCOUNT): with "N% increased Cast Speed while on Full Mana" and Mana regeneration well
    above the main skill's spend, the resolver ticks PoB's "Are you always on Full Mana?" box at its share; without such a
    line it stays off."""
    search = spark_with(engine, [])
    build = search.build
    assert not build.call("getConfig")["input"].get("conditionFullMana")
    amulet = chr(10).join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0",
                           "+500 to maximum Mana", "Regenerate 400 Mana per second",
                           "30% increased Cast Speed while on Full Mana"])
    build.call("equip", slot="Amulet", raw=amulet, fields=[])
    search.settle()
    on = build.call("getConfig")["input"].get("conditionFullMana")
    stats = build.call("stats", fields=["ManaPerSecondCost", "ManaRegenRecovery"])
    print("PROBE full mana", on, stats)
    assert on


def test_a_granted_pressed_skill_joins_full_dps_only_on_the_finished_build(engine):
    """SEARCH25 (AUDIT36 A36-14's safer form, an UNDERCOUNT): a spear's granted Spear Throw stays out of Full DPS in the
    rounds (include_in_full_dps skips granted groups: A36-14 in the rounds cost 2b75c 100,077 vs 361,003, POE2T2371 /
    2372); Search.include_granted, run once by finalize_task on the finished build, puts it in, press-rated, and keeps it
    only if the score rises (else the build is put back to the unit)."""
    from builder.search.assumptions import pressed_group

    payload = make_payload(BuildRequest(main_skill="Explosive Spear", ascendancies=["Ritualist"], level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Explosive Spear"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0, full=True)
    search.setup(quests=False)
    build = search.build
    throw = next((g for g in build.call("groups")["groups"] if g.get("fromItem")
                  and any(n["name"] == "Spear Throw" for n in g.get("gems") or [])), None)
    assert throw is not None, [g["gems"] for g in build.groups()]
    assert pressed_group({**throw, "fullDPS": True}, build.ctx.gems, build.ctx.all_gems)
    search.include_in_full_dps()
    assert not next(g for g in build.groups() if g["index"] == throw["index"])["fullDPS"]  # (the rounds: left out)
    before, scales_before = build.score, dict(build.objective.press_scales or {})
    kept = search.include_granted()
    joined = next(g for g in build.groups() if g["index"] == throw["index"])["fullDPS"]
    print("PROBE include_granted", kept, "joined", joined, "score", before, "->", build.score,
          "press_scales", build.objective.press_scales)
    assert kept == joined
    if kept:
        assert build.score > before
    else:
        assert abs(build.score - before) < 1e-6
        assert not joined and build.objective.press_scales == scales_before


def test_spell_echo_is_never_offered_for_a_spell_a_meta_gem_casts(engine):
    """SEARCH25, RESEARCH26 R26-8 (research/now-and-again-r26.md, SETTLED HIGH): Spell Echo, Zarokh's Refrain and Tul's
    Avalanche exclude Triggered skills (game GrantedEffects ExcludedActiveSkillTypes; patch 0.2.0 "Spell Echo Support can
    no longer support Triggered Skills"), and every meta gem that casts spells makes them Triggered. The search's support
    shortlists come from PoB's supportCandidates (calcLib.canGrantedEffectSupportActiveSkill over the group's skills), so
    a meta group never gets them, while the same area spell cast by hand does (Comet: Cascadable; Fireball isn't)."""
    from builder.search.gems import META_LABEL, Gems

    payload = make_payload(BuildRequest(main_skill="Comet", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Comet"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    echoes = {"Spell Echo", "Zarokh's Refrain", "Tul's Avalanche"}
    hand = build.set_group(gems=Gems.gem_list(["Comet"]), label="probe: by hand")
    by_hand = set(build.call("supportCandidates", group=hand["index"])["names"])
    build.remove_group(hand["index"])
    meta = build.set_group(gems=Gems.gem_list(["Cast on Critical", "Comet"]), label=META_LABEL, fullDPS=True)
    in_meta = set(build.call("supportCandidates", group=meta["index"])["names"])
    print("PROBE echo supports by hand", sorted(by_hand & echoes), "in Cast on Critical", sorted(in_meta & echoes))
    assert "Spell Echo" in by_hand
    assert not in_meta & echoes and in_meta  # (other supports still go on the triggered spell)


def test_divinity_takes_the_costs_off_mana_and_pob_never_misreads_the_amulet(engine):
    """MECHC39 (R31-3): Immaculate Adherence's lines: PoB applies "Cannot have Energy Shield" (EnergyShield 0, its
    MaximumEnergyShield kept) and reads no Mana change from the Divinity lines (the joined ModCache 3081 key would be
    Mana INC -20: the bridge never sends it joined); the model zeroes the main skill's Mana cost a second and shows the
    Divinity row."""
    search = spark_with(engine, [])
    build = search.build
    fields = ["Mana", "EnergyShield", "MaximumEnergyShield", "ManaPerSecondCost", "LifePerSecondCost"]

    def amulet(extra: list[str]) -> str:
        return chr(10).join(["Rarity: Rare", "Test Amulet", "Solar Amulet", "Item Level: 82", "Implicits: 0",
                             "+300 to maximum Energy Shield", *extra])

    build.call("equip", slot="Amulet", raw=amulet([]), fields=[])
    search.settle()
    plain = build.call("stats", fields=fields)
    lines = ["100% of Damage is taken from Mana before Life", "Cannot have Energy Shield",
             "Convert 100% of maximum Energy Shield to maximum Divinity", "50% increased maximum Divinity",
             "20% reduced maximum Divinity per Corrupted Item Equipped", "Skills Cost Divinity instead of Mana or Life"]
    build.call("equip", slot="Amulet", raw=amulet(lines), fields=[])
    search.settle()
    div = build.call("stats", fields=fields)
    row = next(n for n in search.assumptions.active if n["label"] == "Divinity pays your skill costs*")
    print("PROBE Divinity", plain, div, row["value"])
    assert plain.get("ManaPerSecondCost", 0) > 0 and plain.get("EnergyShield", 0) > 0
    assert not div.get("EnergyShield") and div.get("MaximumEnergyShield", 0) == pytest.approx(plain["EnergyShield"], rel=0.01)
    assert div.get("Mana") == pytest.approx(plain.get("Mana"))
    # (TRAIN 171: under the 1.0 rules, the default, MECHC103's 9ef779014 / 5f126fff1 regenerate 8% of Base Divinity a
    # second (1.0.0 line 437), so this Spark's cost is only partly paid: the row names the share; 0.5's 25% of maximum
    # paid it all)
    import re

    from builder import rules10

    assert not div.get("ManaPerSecondCost")
    if rules10.on():
        # (TRAIN186 train fix, mech-r1 MECHR17 fe1a7bdae, USER-CONFIRMED: Divinity regenerates 13.33% of MAXIMUM
        # Divinity a second, so the share is all when that covers the cost a second, else the named share)
        m = re.search(r"([\d,.]+) cost a second from ([\d,.]+) Divinity a second: (all paid|\d+% paid)", row["value"])
        assert m, row["value"]
        cost, regen = (float(g.replace(",", "")) for g in m.group(1, 2))
        assert (m.group(3) == "all paid") == (regen >= cost), row["value"]
    else:
        assert "all paid" in row["value"]


def test_a_cry_bypassing_its_cooldown_with_charges_reaches_pobs_cooldown(engine):
    """MECHC40 (K2-9): Infernal Cry's "cooldown can be bypassed by expending an Endurance Charge" is found from its gem
    description with its base cooldown; the extra uses go in as a CooldownRecovery INC on that skill, which PoB's own
    cooldown follows (a probe, LANE_RULES: 1 / cooldown rises by the uses added); the cap is read without that INC."""
    from builder.search import conditions

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("addSkillGroup", text="Infernal Cry 20/0 1")
    gem_types = {"Infernal Cry": set(), "Boneshatter": set()}
    found = search.conditions._bypass_skills(gem_types)
    name, cap, how, base = found["Endurance"][0]
    assert name == "Infernal Cry" and base > 0 and cap > 0, found
    index = next(g["index"] for g in build.call("groups")["groups"]
                 if any(n["name"] == "Infernal Cry" for n in g.get("gems") or []))
    before = number_of(build.call("useRates", indices=[index])["rates"][0].get("cooldown"))
    # (MECHC48: the most uses a second is the row's castRate, MECHB47's exact use rate, where the bridge gives it)
    cast_rate = number_of(build.call("useRates", indices=[index])["rates"][0].get("castRate"))
    assert cast_rate > 0 and f"at most {cast_rate:.2f}/s" in how, (cast_rate, how)
    mods, rows, inc = conditions.bypass_mods({"Infernal Cry": (0.1, "x", 0.5, base)})
    # (MECHC48: the build's other assumptions kept: the castRate cap carries the boss's Chill on you (action speed), which
    # setting the bypass mods alone dropped: probe POE2T4871, castRate 0.76 -> 1.25 = 1 / its 0.8 s cast)
    build.call("setAssumptions", mods=[*(search.assumptions.mods or []), *mods], fields=[])
    after = number_of(build.call("useRates", indices=[index])["rates"][0].get("cooldown"))
    print(before, after, inc)
    assert 1 / after == pytest.approx(1 / before + 0.1, rel=0.05)  # (PoB rounds cooldowns to server ticks)
    build.bypass_inc = inc
    build.bypass_installed = conditions.bypass_installed(mods)  # (MECHC83: what PoB now holds, set at install)
    again = search.conditions._bypass_skills(gem_types)["Endurance"][0]
    assert again[1] == pytest.approx(cap, rel=0.02)  # (not shrunk by its own INC)


def test_the_empowered_gain_and_howl_hand_lines_parse_whole(engine):
    """MECHB41: PoB leaves Hail's / Cremating Cries' lines unparsed; the hand lines models.empowered_gain_model and
    models.arctic_howl_cold give it parse whole."""
    results = engine.call("parseLines", lines=["Gain 1% of Damage as Extra Cold Damage",
                                               "Gain 1% of Physical Damage as Extra Fire Damage",
                                               "Adds 121 to 186 Cold Damage to Attacks",
                                               "Empowered Attacks Gain 16% of Damage as Extra Cold Damage",
                                               "Empowered Attacks Gain 15% of Physical Damage as Extra Fire damage",
                                               "Minions' Attacks deal 37 to 56 additional Cold Damage"])["results"]
    print("PROBE empowered gain", results)  # (MECHB42: the last, models.arctic_howl_buff's minion line)
    assert [r["supported"] for r in results] == [True, True, True, False, False, True]


def test_mist_raven_is_a_minion_with_its_drive_by_and_mirror_breaker(engine):
    """MECHB44 (an UNDERCOUNT): PoB's Mist Raven (The Auspex) summoned no minion, so it scored 0 (probe POE2T4643). The
    bridge adds the game's raven: its drive-by is PoB's minion DPS, and Mirror Breaker's Command hits ~x10 of it."""
    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    group = build.set_group(gems=[{"name": "Mist Raven", "level": 20, "quality": 0}], fullDPS=True)
    search.settle()
    skills = next(g for g in build.groups() if g["index"] == group["index"])["skills"]
    n = next(i for i, x in enumerate(skills, 1) if x["name"] == "Mist Raven")
    drive = build.call("minionSkillHit", index=group["index"], active=n, skill="MistRavenDriveByAttack")
    dive = build.call("minionSkillHit", index=group["index"], active=n, skill=models.MIRROR_BREAKER)
    assert (drive.get("AverageHit") or 0) > 0 and (dive.get("AverageHit") or 0) > 2 * drive["AverageHit"]
    # (RESEARCH35 R35-5: one pass per its 1.5 s animation, the hit's base damage still the monster's 1.0 s)
    assert drive["Speed"] == pytest.approx(1 / 1.5, rel=0.05)
    note = next(x for x in search.assumptions.active if x["label"].startswith("Mirror Breaker"))
    assert note["value"] > 0


def test_runic_tempering_feeds_serles_grit_plates_as_thorns_pob_can_read(engine):
    """MECHB44 (an UNDERCOUNT: PoB scores Runic Tempering 0 and leaves the per-plate line unparsed): the model's plate
    line ("N to M Physical Thorns damage") parses, so PoB builds its Thorns group from it (probe POE2T4653)."""
    payload = make_payload(BuildRequest(main_skill="Boneshatter", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    raw = chr(10).join(["Rarity: UNIQUE", "Serle's Grit", "Kalguuran Forgehammer", "League: Runes of Aldur", "Implicits: 0",
                        "Grants Skill: Level 20 Runic Tempering", "Adds 30 to 55 Physical Damage",
                        "45 to 90 added Physical Thorns damage per Runic Plate"])
    build.call("equip", slot="Weapon 1", raw=raw, fields=["FullDPS"])
    search.settle()
    search.settle_still()  # (turn 4: the plates' Thorns group is read in the next resolve round, as the search's end does)
    note = next(x for x in search.assumptions.active if x["label"].startswith("Runic Tempering"))
    assert "45-90 Physical Thorns damage per plate" in note["basis"] and "your Thorns hit 0 " not in note["basis"]
    assert any(g["label"] == models.THORNS_GROUP for g in build.groups())


def test_blood_of_the_warriors_recoup_reads_its_own_uptime_and_the_bosss_damage(engine, monkeypatch):
    """MECHC48 (COV48 row 12.0, an UNDERCOUNT before): Blood of the Warrior in the Life flask slot hands
    recovery.hit_income its "N% of Damage taken during effect Recouped as Life" at the flask's uptime and the boss's
    damage taken a second (Assumptions.hit_rates)."""
    from types import SimpleNamespace

    from builder.search import flasks, recovery
    from builder.search.assumptions import Assumptions

    monkeypatch.setattr(flasks, "STOCK", False)  # (MECHC66: this test reads the charges' RATE alone; the starting stock: test_mechc66)
    search = spark_with(engine, [])
    build = search.build
    raw = chr(10).join(["Rarity: Unique", "Blood of the Warrior", "Gargantuan Life Flask", "90% less Life Recovered",
                        "Effect is not removed when Unreserved Life is Filled",
                        "25% of Damage taken during effect Recouped as Life"])
    build.call("equip", slot="Flask 1", raw=raw, active=True, fields=[])
    build.equipped["Flask 1"] = SimpleNamespace(name="Blood of the Warrior", raw=raw)
    # (no flask charges, no use: the skeleton gains none against a boss, so its uptime is 0, said in the row)
    stats = build.call("stats", fields=["Life", "Speed"])
    dry = Assumptions(build).hit_rates("Spark", stats)
    assert dry["flask_recoup"][0][1] == 0.0
    belt = chr(10).join(["Rarity: Rare", "Test Belt", "Heavy Belt", "Item Level: 82", "Implicits: 0",
                         "Flasks gain 4 charges per Second"])
    build.call("equip", slot="Belt", raw=belt, fields=[])
    rates = Assumptions(build).hit_rates("Spark", stats)
    print("PROBE blood recoup", rates.get("taken"), rates.get("flask_recoup"))
    assert rates["taken"] > 0 and rates["flask_recoup"][0][0] == 25.0 and 0 < rates["flask_recoup"][0][1] <= 1
    income = recovery.Income()
    recovery.hit_income(income, stats, [raw.split(chr(10))[-1]], **rates)
    assert income.rates["LifeOnEventRecovery"] >= 0.25 * rates["taken"] * rates["flask_recoup"][0][1] - 1e-6


def test_forsaken_bangles_chaos_recoup_reads_the_prevented_chaos_and_the_charms_uptime(engine):
    """MECHC49 (COV48 row 10.1, an UNDERCOUNT before): Forsaken Bangle in a usable charm slot hands recovery.hit_income
    its "50% of Chaos damage you prevent when Hit Recouped as Life and Mana during effect" at the charm's uptime and the
    Chaos prevented a second (Assumptions.hit_rates: ChaosTakenDamage less ChaosTakenHit, the boss's Chaos share)."""
    from types import SimpleNamespace

    from builder.search import recovery
    from builder.search.assumptions import Assumptions

    search = spark_with(engine, [])
    build = search.build
    belt = chr(10).join(["Rarity: Rare", "Test Belt", "Utility Belt", "Item Level: 82", "Implicits: 1",
                         "Has 2 Charm Slot", "Charms gain 4 charges per Second"])
    build.call("equip", slot="Belt", raw=belt, fields=[])
    raw = chr(10).join(["Rarity: Unique", "Forsaken Bangle", "Amethyst Charm", "Implicits: 1",
                        "Used when you take Chaos damage from a Hit", "20% increased Duration",
                        "50% of Chaos damage you prevent when Hit Recouped as Life and Mana during effect"])
    build.call("equip", slot="Charm 1", raw=raw, active=True, fields=[])
    build.equipped["Charm 1"] = SimpleNamespace(name="Forsaken Bangle", raw=raw)
    stats = build.call("stats", fields=["Life", "Speed"])
    rates = Assumptions(build).hit_rates("Spark", stats)
    from builder.search import flasks
    assert "chaos_recoup" in rates and rates["chaos_recoup"][0][0] == 50.0
    assert rates["chaos_prevented"] == 0.0 and "Arbiter of Ash" in rates["chaos_how"]  # (U438: the same boss, his hits hold no Chaos)
    # (the worst case: a gain reads the lowest real boss, Arbiter of Ash, who deals no Chaos, A29-1's rule, so the
    # charm's trigger never fires and it is never up)
    assert flasks.trigger_rate(raw.lower(), flasks.Charges.of(build))[0] == 0.0 and rates["chaos_recoup"][0][1] == 0.0
    income = recovery.Income()
    recovery.hit_income(income, stats, [raw.split(chr(10))[-1]], **rates)
    expected = 0.5 * rates["chaos_prevented"] * rates["chaos_recoup"][0][1]
    assert income.rates["LifePreventedRecoup"] == pytest.approx(expected)
    assert income.rates["ManaOnEventRecovery"] >= expected - 1e-6
    assert "never up" in " ".join(income.parts)


def test_steward_of_kulemak_spends_power_charges_and_inhibitor_stops_consumers(engine):
    """MECHC49 (the manager's 03:40, overcounts): Steward of Kulemak's "Damaging Spells consume a Power Charge if able to
    trigger Abyssal Apparition" makes the main damaging Spell a Power Charge consumer at its casts (GEM29); an enabled
    Inhibitor in the skill's group ("Supported Skills cannot consume Charges / Infusions", R40-2) takes it back out."""
    from builder.search import conditions as c

    search = spark_with(engine, [])
    build = search.build
    ring = chr(10).join(["Rarity: Rare", "Test Ring", "Iron Ring", "Item Level: 82", "Implicits: 0",
                         "Damaging Spells consume a Power Charge if able to trigger Abyssal Apparition",
                         "50% chance to gain a Power Charge on Critical Hit"])
    build.call("equip", slot="Ring 1", raw=ring, fields=[])
    search.assumptions.apply()
    found = search.conditions.evidence()
    print("PROBE steward", found.get("usePowerCharges"))
    assert "spent by Spark" in found["usePowerCharges"][1]
    main = build.main_group()
    old = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in main["gems"]]
    # (FIXUP11: Inhibitor is "Charge Inhibitor" in PoB 1.0's data, the approved overlay: c.CHARGE_BLOCKERS_10)
    inhibitor = next(n for n in (c.INHIBITOR, "Charge Inhibitor") if n in search.ctx.gems)
    build.set_group(index=main["index"], gems=[*old, {"name": inhibitor, "level": 1, "quality": 0}])
    assert "Spark" in c.inhibited_skills(build.call("groups")["groups"])
    found = search.conditions.evidence()
    print("PROBE inhibited", found.get("usePowerCharges"))
    assert "Spark" not in (found.get("usePowerCharges") or (0, ""))[1] and found["usePowerCharges"][0]
