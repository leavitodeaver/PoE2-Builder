"""R10 NEWD1: the Duelist's new 1.0 skills (1.0.0 lines 48-76) as gem rows in builder/preview/gems.json, on under the 1.0
rules (builder/rules10.py). Numbers: poe2db's datamined 1.0 gem pages read 8 Dec 2026 (provisional until the 11 Dec game
files). The pure tests need no PoB; the last one boots PoB (the probe server or the queue)."""
from __future__ import annotations

import math

import pytest
from types import SimpleNamespace

from builder import preview
from builder.preview.lua import installer
from builder.request.schema import BuildRequest

NEW = {"Slicing Winds": (5, 100, 110), "Rending Dash": (13, 141, 90), "Cyclone": (20, 78, 330),
       "Blade Plunge": (13, 155, 150)}


def _row(name: str) -> dict:
    return next(r for r in preview.gem_rows() if r["name"] == name)


def test_the_new_duelist_rows_carry_poe2dbs_1_0_numbers_and_their_gaps():
    for name, (level, damage, speed) in NEW.items():
        row = _row(name)
        model = row["model"]
        assert (model["shown_level"], model["damage_pct"], model["attack_speed_pct"]) == (level, damage, speed), name
        assert any("poe2db.tw" in s and "8 Dec 2026" in s for s in row["sources"]), name
        assert any("1.0.0.md line" in s for s in row["sources"]), name
        assert "provisional" in row["confidence"] and row["not_modelled"], name
        assert row["grantedEffectId"] in installer()
    assert _row("Rending Dash")["model"]["cooldown"] == 4.5
    assert _row("Blade Plunge")["weaponTypes"] == ["Two Hand Sword"]  # "Requires: Single Two Hand Sword"
    cyclone = _row("Cyclone")["model"]
    assert ["active_skill_attack_speed_+%_final_while_dual_wielding", -35] in cyclone["constantStats"]
    assert "skill_double_hits_when_dual_wielding" in cyclone["stats"]
    assert "skill_double_hits_when_dual_wielding" in _row("Slicing Winds")["model"]["stats"]
    # the explosions Blade Plunge is built around: counted by plunge.py, the boss share said
    assert any("explosions ARE counted" in n and "1 of 3" in n for n in _row("Blade Plunge")["not_modelled"])


def test_the_new_rows_are_offered_under_the_1_0_rules_only(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert preview.on(BuildRequest()) and set(NEW) <= set(preview.option_lists()["skills"])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not preview.on(BuildRequest())


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    made = PobEngine()
    yield made
    made.close()


def _attack_rate(base: str, rate_05: float) -> float:
    """(TRAIN176F) The base's attacks a second as the engine reads it: under the 1.0 rules each base's own 1.0 row
    (RECHECK1B 8794baf93, items10.base_overrides_10: Broadsword 1.5, Dark Blade 1.45), else 0.5's."""
    from builder.search import items10

    return items10.base_overrides_10().get(base, {}).get("AttackRateBase", rate_05)


def _stats(engine, skill: str, items: list[str]) -> dict:
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    for raw in items:
        engine.call("addItem", raw=raw)
    engine.call("addSkillGroup", text=skill, main=True)
    return engine.call("stats", fields=["TotalDPS", "Speed"])


def test_pob_scores_the_new_duelist_skills(engine):
    preview.install(engine, BuildRequest(preview_1_0=True))
    two_hand = ["Rarity: Normal\nCorroded Longsword\n"]  # (a Two Hand Sword base PoB holds: 1.3 attacks a second)
    # (E0, 25 Dec) PoB's live data has these gems itself, so the preview rows stand aside (lua.py: "not data.skills[id]") and
    # the rates are the game's own 1.0.1 numbers at gem level 13: Slicing Winds is a Buff cast in 0.75 s, Rending Dash has a
    # 4.5 s cooldown, Cyclone 330% and Blade Plunge 90% of base attack speed (attackSpeedMultiplier 230 / -10)
    live = {"Slicing Winds": 1 / 0.75, "Rending Dash": 1 / 4.5, "Cyclone": 1.3 * 3.3, "Blade Plunge": 1.3 * 0.9}
    assert set(live) == set(NEW)
    for name, expected in live.items():
        # (proof PoB scores THIS skill, not a default attack: NEWD1's void probes POE2T15002 / 15003)
        assert _stats(engine, f"{name} 13/0 1", two_hand)["Speed"] == pytest.approx(expected, rel=0.02), name
    dual = ["Rarity: Normal\nBroadsword\n", "Rarity: Normal\nBroadsword\n"]  # (0.5: 1.6 each; 1.0: 1.5)
    rate = _attack_rate("Broadsword", 1.6)
    assert _stats(engine, "Cyclone 20/0 1", dual)["Speed"] == pytest.approx(rate * 3.3 * 0.65, rel=0.01)  # 35% less


def test_the_knights_four_garbled_nodes_have_their_english_names():
    """poe2db's Knight page re-read 8 Dec 2026: the 4 nodes knight.json held as machine-translated are in English now."""
    import json

    knight = json.loads((preview.HERE / "knight.json").read_text(encoding="utf-8"))
    names = {n["name"] for n in knight["nodes"]}
    # (TRAIN177: NEWD4's c5df48f11 took the Knight's smalls from GGG's 1.0.0 preview tree 73854d1, which has no
    # 'Empowered Attack Damage' small: dropped as an OVERCOUNT; the other three are still English there)
    assert {"Oathsworn", "Glory Generation (second)", "Lead the Crusade"} <= names
    assert "Empowered Attack Damage" not in names
    assert not any("Chinese" in n["name"] or "machine-translated" in n["confidence"] for n in knight["nodes"])
    assert "1.0.0 line 51" in knight["source"]


class _Build:
    """A fake build: a main Strike and an Echoing Strikes group on its 12.8 s cooldown."""

    def __init__(self, main_tags=("attack", "melee", "strike"), frenzy_max=3.0, with_echo=True, flow=0.0):
        from types import SimpleNamespace

        self.ctx = SimpleNamespace(gems={"Boneshatter": {"tags": list(main_tags)}, "Echoing Strikes": {"tags": ["spell"]}})
        self._groups = [{"index": 1, "gems": [{"name": "Boneshatter"}]}]
        if with_echo:
            self._groups.append({"index": 2, "gems": [{"name": "Echoing Strikes"}]})
        self._frenzy = frenzy_max
        # (GEMR22) the charge model's last round: Echoing Strikes asks one Frenzy Charge a use (its cooldown rate)
        self.charge_wanted = {"Frenzy": {"Echoing Strikes": 1 / 12.8}}
        self.charge_flow = {"Frenzy": (flow, "the stand-in's Frenzy source")} if flow else {}

    def call(self, what, **kw):
        if what == "groups":
            return {"groups": self._groups}
        if what == "useRates":
            return {"rates": [{"name": "Echoing Strikes", "cooldown": 12.8, "speed": 1.25}]}
        if what == "stats":
            return {"FrenzyChargesMax": self._frenzy}
        if what == "activeSkills":  # (GEMR22: the 1.0 EchoingStrikesPlayer constants)
            return {"skills": [{"name": "Echoing Strikes", "levelStats": {
                "skill_echoing_strikes_spawn_x_duplicants": 1, "skill_echoing_strikes_spawn_x_duplicants_per_frenzy_charge_consumed": 1,
                "skill_echoing_strikes_duplicant_damage_+%_final": 0}}]}
        raise AssertionError(what)


def test_echoing_strikes_afterimages_from_the_builds_own_rates():
    from types import SimpleNamespace

    from builder.preview import echoing

    main = SimpleNamespace(name="Boneshatter")
    stats = {"AverageHit": 1000.0, "Speed": 2.0, "HitChance": 100.0}
    # (GEMR22, the 1.0 game files) no Frenzy Charge reaches it: it can't be used ("Requires at least one Frenzy
    # Charge"), 0; the row at its cooldown with the maximum 3 consumed: 1 + 3 afterimages, each an Echo at half damage (MISSING10 U152)
    mods, notes, added = echoing.echo_model(_Build(), main, stats)
    assert added == 0 and "Frenzy" in notes[0]["basis"] and "consumes ALL" in notes[0]["basis"] and "Row" in notes[0]["basis"]
    assert echoing.echo_dps(1 / 12.8, 1000, 3) == pytest.approx(4 * 500 / 12.8)  # the row: 3 charges consumed
    # a Frenzy source: the charge model gives it the one charge a use it asks (it consumes ALL in the game: the row's
    # upper case), so on its cooldown 1 + 1 afterimages, each half of the 1000
    mods, notes, added = echoing.echo_model(_Build(flow=3 / 12.8), main, stats)
    assert added == pytest.approx(2 * 500 / 12.8, rel=0.1)
    # (GEMR24) as a CONSUMES_ALL consumer the charge model gives it what the others leave, at most its uses x the
    # maximum: 3 charges a use, 1 + 3 afterimages
    built = _Build(flow=3 / 12.8)
    built.consume_all = {"Frenzy": {"Echoing Strikes": (3 / 12.8, 1 / 12.8, "spends all")}}
    mods, notes, added = echoing.echo_model(built, main, stats)
    assert added == pytest.approx(4 * 500 / 12.8, rel=0.1)
    # not a Strike: 0, said; no Echoing Strikes group: nothing
    _, notes, added = echoing.echo_model(_Build(main_tags=("attack", "slam")), main, stats)
    assert added == 0 and "isn't a Strike" in notes[0]["basis"]
    assert echoing.echo_model(_Build(with_echo=False), main, stats) == ([], [], 0.0)
    # never faster than the Strike's own uses
    slow = {**stats, "Speed": 0.01}
    assert echoing.echo_model(_Build(flow=1.0), main, slow)[2] == pytest.approx(0.01 * 4 * 500)  # (3 consumed, the max)
    assert echoing.echo_uses(0.1, 2.0, 0.02) == pytest.approx(0.02)  # (one Frenzy Charge a use)


def test_pob_gives_echoing_strikes_its_cooldown(engine):
    preview.install(engine, BuildRequest(preview_1_0=True))
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addItem", raw="Rarity: Normal\nCorroded Longsword\n")
    engine.call("addSkillGroup", text="Slicing Winds 13/0 1", main=True)
    engine.call("addSkillGroup", text="Echoing Strikes 13/0 1")
    groups = engine.call("groups")["groups"]
    echo = next(g for g in groups if any(gem.get("name") == "Echoing Strikes" for gem in g.get("gems") or []))
    rate = engine.call("useRates", indices=[echo["index"]])["rates"][0]
    assert rate["cooldown"] == pytest.approx(10.4, rel=0.01)  # (E0: the live gem's at level 13; the reveal showed 12.8)


def test_blade_plunge_explosions_from_its_own_channel():
    from types import SimpleNamespace

    from builder.preview import plunge

    # (AUDIT67 A67-16: one reading) each attack time a plunge (PoB's hit) making 3 Blades up to 10; all but the last
    # plunge's Blades primed (x2.5 in 1.0, MECHR7): 3 plunges = 6 primed + 3 unprimed = 18 units over 3 attack times
    assert [plunge.channel_units(n) for n in (1, 2, 3, 4, 5)] == [3, 10.5, 18, 23.5, 25]
    assert plunge.best_channel(2.0) == (3, 6.0)
    assert plunge.best_channel(0.6) == (2, 5.25)  # (n / speed <= 4 s: at 0.6 attacks a second, 2 plunges = 3.3 s)
    assert plunge.best_channel(0.0) == (0, 0.0)
    dps, k, per = plunge.plunge_dps(2.0, 1000.0)
    assert dps == pytest.approx(2.0 * 6.0 / 3 * 1000 * 1.2 / 0.94)  # (MECHR7: the 1.0 Explosion / plunge at gem 20)
    mods, notes, added = plunge.plunge_model(None, SimpleNamespace(name="Blade Plunge"),
                                             {"AverageHit": 1000.0, "Speed": 2.0, "HitChance": 100.0})
    # (REL11: the model takes the live build's Limit, 10 in 1.0.0 as above, 12 from 1.0.1)
    units = plunge.best_channel(2.0, plunge.blade_limit())[1]
    assert units == 6.0 or plunge.blade_limit() > 10
    assert added == pytest.approx(dps * units / 6.0) and "Row: all 3" in notes[0]["basis"] and "prime" in notes[0]["play"]
    assert plunge.plunge_model(None, SimpleNamespace(name="Cyclone"), {}) == ([], [], 0.0)


def test_intimidates_shockwaves_from_the_bosss_power_and_its_cooldown():
    from types import SimpleNamespace

    from builder.preview import intimidate

    from builder.search import live_stats

    most = int(live_stats.value("IntimidatePlayer", "insulting_cry_max_triggered_shockwaves_per_action", 5, 20))
    assert most == 5 or live_stats.since_1_0_1()  # (REL11: the live build's at gem level 20: 5 in 1.0.0, 7 from 1.0.1)
    # (MISSING6, U157: that is the most one attack sends, tests/test_missing6_waves.py; the Warcry Empowers one attack per 10 Power, up to 50)
    assert intimidate.most_waves(20) == most
    assert [intimidate.empowered(p) for p in (0, 9, 20, 49, 50, 200)] == [0, 0, 2, 4, 5, 5]
    build = _Build()
    build.ctx.gems["Boneshatter"]["skillTypes"] = ["Attack", "Melee"]
    build._groups[1] = {"index": 2, "gems": [{"name": "Intimidate"}]}
    build.call = lambda what, **kw: ({"groups": {"groups": build._groups},
                                      "useRates": {"rates": [{"name": "Intimidate", "cooldown": 8.0, "speed": 1.25}]}}[what])
    stats = {"AverageHit": 1000.0, "Speed": 2.0, "HitChance": 100.0, "LedgerBaseMultiplier": 1.72, "_boss_power": (20, "")}
    _, notes, added = intimidate.intimidate_model(build, SimpleNamespace(name="Boneshatter"), stats)
    # on its cooldown (within the real fight's first-use bonus), 2 Empowered attacks (20 Power), each 86% / 172%
    assert added == pytest.approx(2 / 8 * 1000 * 86 / 172, rel=0.1)
    assert "MECH-A" in notes[0]["basis"]
    # (AUDIT67 A67-13) its 0.8 s Warcry every 8 s costs the main ~10% of the fight: a DPS MORE with the time key
    mods, _, _ = intimidate.intimidate_model(build, SimpleNamespace(name="Boneshatter"), stats)
    from builder.search import models

    assert mods[0]["value"] == pytest.approx(-100 * 0.8 / 8, rel=0.1) and mods[0][models.PLAYER_TIME_KEY]
    # no yardstick: 0; a Spell main: 0, said
    assert intimidate.shockwave_dps(1, 2, 2, 1000, 0) == 0
    build.ctx.gems["Boneshatter"]["skillTypes"] = ["Spell"]
    _, notes, added = intimidate.intimidate_model(build, SimpleNamespace(name="Boneshatter"), stats)
    assert added == 0 and "isn't one" in notes[0]["basis"]


def test_pob_gives_intimidate_its_cooldown(engine):
    preview.install(engine, BuildRequest(preview_1_0=True))
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addItem", raw="Rarity: Normal\nDark Blade\n")
    engine.call("addSkillGroup", text="Perforate 13/0 1", main=True)  # (E0: the live Slicing Winds is a Buff, no hit)
    engine.call("addSkillGroup", text="Intimidate 13/0 1")
    groups = engine.call("groups")["groups"]
    group = next(g for g in groups if any(gem.get("name") == "Intimidate" for gem in g.get("gems") or []))
    rate = engine.call("useRates", indices=[group["index"]])["rates"][0]
    # (TRAIN176 re-pin, the manager 10 Dec 15:59 (3): since NEWD4's gem-loader fix (b69466044) PoB gives this Warcry its
    # Cooldown, 8.019 s (the gem's 8 s; TRAIN175's POE2T18793, main's POE2T18809), so intimidate.py reads PoB's cooldown
    # and its 8 s fallback isn't used; before, PoB's Warcry path gave none and the test pinned the fallback)
    assert rate["warcry"] and rate.get("cooldown") == pytest.approx(8.019, abs=0.01) and rate["warcryPower"] == 20
    from types import SimpleNamespace

    from builder.preview import intimidate

    gems = {g["name"]: g for g in preview.gems()}
    build = SimpleNamespace(ctx=SimpleNamespace(gems=gems), objective=SimpleNamespace(), call=engine.call)
    stats = engine.call("stats", fields=["AverageHit", "MainHand.AverageHit", "Speed", "HitChance", "LedgerBaseMultiplier"])
    _, notes, added = intimidate.intimidate_model(build, SimpleNamespace(name="Perforate"), {**stats, "_boss_power": (20, "")})
    assert added > 0 and "the gem's own 8 s" not in notes[0]["basis"]  # (PoB's own cooldown read: TRAIN176 re-pin)


def test_rain_of_steel_is_gated_by_the_builds_heavy_stuns(monkeypatch):
    from types import SimpleNamespace

    from builder.preview import rain
    from builder.search import bosses, models

    assert rain.swords_on_boss(0.5, 18) == pytest.approx(18 * math.pi * 1.3 ** 2 / 27)
    assert rain.swords_on_boss(5.0, 18) == 18 and rain.swords_on_boss(5.0) == 15  # (a boss wider than the storm: every sword, capped at 18)
    # (the disc clipped exactly to the 3 m width, R101-53: 2 (h sqrt(R^2 - h^2) + R^2 asin(h / R)), h 1.5, R 2.0)
    assert rain.swords_on_boss(1.2, 18) == pytest.approx(18 * 2 * (1.5 * math.sqrt(4 - 2.25) + 4 * math.asin(0.75)) / 27)
    # one Heavy Stun of a 20-Power boss = 40 Glory = one use; never faster than its own speed
    assert rain.gated_uses(0.1, 20, 0.6) == pytest.approx(0.1) and rain.gated_uses(5, 20, 0.6) == 0.6
    monkeypatch.setattr(bosses, "hit_radius", lambda stats=None, reading="headline": (0.5, ""))
    stats = {"_boss_power": (20, ""), "Speed": 0.6, "AverageHit": 1000.0, "HitChance": 100.0}
    main = SimpleNamespace(name="Rain of Steel")
    # as the main skill: each use's swords Heavy Stun often enough (0.5 a sword): it keeps going; rarely, nothing else: 0
    # (GEMR33: the stand-in's Heavy Stuns scale with its own hits, Speed; a constant part is the other skills')
    monkeypatch.setattr(models, "heavy_stun_rate", lambda s: (0.5 * s["Speed"], "test"))
    mods, notes, _ = rain.rain_model(SimpleNamespace(), main, stats)
    on = rain.swords_on_boss(0.5)
    assert mods[0]["value"] == pytest.approx(100 * (on - 1), rel=1e-3) and "enough" in notes[0]["basis"]
    monkeypatch.setattr(models, "heavy_stun_rate", lambda s: (0.01 * s["Speed"], "test"))
    mods, notes, _ = rain.rain_model(SimpleNamespace(), main, stats)
    assert mods[0]["value"] == pytest.approx(-100) and "no Glory" in notes[0]["basis"]
    # (GEMR33) the other skills' Heavy Stuns alone (0.3 a second): 12 Glory a second, 0.3 uses of its 0.6
    monkeypatch.setattr(models, "heavy_stun_rate", lambda s: (0.3, "test"))
    mods, notes, _ = rain.rain_model(SimpleNamespace(), main, stats)
    assert mods[0]["value"] == pytest.approx(100 * (on / 2 - 1), rel=1e-3) and "0.300 uses a second" in notes[0]["basis"]


def test_rain_of_steel_through_skill_model_on_real_stats(engine):
    from types import SimpleNamespace

    from builder.preview.skills import FIELDS, skill_model
    from builder.search import models

    preview.install(engine, BuildRequest(preview_1_0=True))
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addItem", raw="Rarity: Normal\nCorroded Longsword\n")
    engine.call("addSkillGroup", text="Rain of Steel 13/0 1", main=True)
    stats = engine.call("stats", fields=list(dict.fromkeys([*models.MODEL_FIELDS, *FIELDS])))
    assert stats["Speed"] == pytest.approx(1.3 * 0.5, rel=0.01)  # (its 50% of base: PoB scores THIS skill)
    gems = {g["name"]: g for g in preview.gems()}
    build = SimpleNamespace(ctx=SimpleNamespace(gems=gems), objective=SimpleNamespace(), call=engine.call)
    mods, notes, _ = skill_model(build, SimpleNamespace(name="Rain of Steel"), {**stats, "_boss": None})
    rain_notes = [n for n in notes if n["label"].startswith("Rain of Steel")]
    assert len(rain_notes) == 1 and "Glory" in rain_notes[0]["basis"]
    assert any(m.get("name") == "DPS" and m.get("type", m.get("kind")) for m in mods)  # (the gate's DPS MORE)


def test_the_installer_and_the_bases_call_news1s_traps_when_present(monkeypatch):
    """(AUDIT67 A67-9) preview.install and add_bases call NEWS1's traps.py (its trap weapon type and bases); on a branch
    without it, nothing."""
    from types import SimpleNamespace

    calls = []
    fake = SimpleNamespace(install=lambda engine: calls.append("install"),
                           add_bases=lambda data: calls.append("bases") or data)
    ran = []
    engine = SimpleNamespace(lua=SimpleNamespace(run=lambda *a: ran.append(a[1])))
    monkeypatch.setattr(preview, "_traps", lambda: fake)
    assert preview.install(engine, BuildRequest()) and ran == ["preview_1_0"] and calls == ["install"]
    monkeypatch.setattr(preview, "base_rows", lambda: [])  # (the traps call only: no preview base row's template here)
    data = SimpleNamespace(bases=[])
    preview.add_bases(data)
    assert calls == ["install", "bases"]
    monkeypatch.setattr(preview, "_traps", lambda: None)
    preview.install(engine, BuildRequest())
    assert calls == ["install", "bases"]


def test_impaling_blade_iii_one_sword_a_10_s_cooldown_impaling_five_times(monkeypatch):
    from types import SimpleNamespace

    from builder import rules10
    from builder.preview import supports

    # (R10 GEMR6: the preview's provisional sword numbers stay on the 0.5 / preview path; under 1.0
    # r10_gemr1.impaling_blade reads PoB's own 1.0 sword rows, test_gemr1_quench)
    monkeypatch.setattr(rules10, "on", lambda: False)
    from builder.search import models

    def build_with(support):
        groups = [{"index": 1, "enabled": True, "skills": [{"name": "Boneshatter"}],
                   "gems": [{"name": "Boneshatter"}, {"name": support}]}]
        return SimpleNamespace(ctx=SimpleNamespace(gems={"Boneshatter": {"skillTypes": ["Attack", "Melee", "MeleeSingleTarget"]}}),
                               call=lambda what, **kw: {"groups": {"groups": groups}}[what])

    stats = {"AverageHit": 1000.0, "Speed": 2.0, "HitChance": 100.0, "LedgerBaseMultiplier": 2.56,
             "PhysicalHitAverage": 1000.0, "LedgerImpaleChance": 0}
    main = SimpleNamespace(name="Boneshatter")
    _, notes, three = supports.support_model(build_with("Impaling Blade III"), main, stats)
    note = next(n for n in notes if n["label"].startswith("Impaling Blade III"))
    assert "10 s cooldown" in note["basis"] and "every 10 s" in note["play"]
    # 256% against the main's 256%: x1 its hit, once every 10 s, and 5 Impales Extracted later
    assert three == pytest.approx(0.1 * 1000 + 0.1 * models.IMPALE_STORED * 1000 * 5)
    _, _, two = supports.support_model(build_with("Impaling Blade II"), main, stats)
    assert two == pytest.approx(0.2 * 1000 * 343 / 256 + 0.2 * models.IMPALE_STORED * 1000 * 343 / 256)


def test_each_pending_note_names_its_owning_lane_under_1_0(monkeypatch):
    """AUDIT67 A67-3: under the 1.0 rules the tree, jewel-socket, support and jewel-craft notes are still true: each
    stays, naming the R10 lane that closes it."""
    from builder.preview import flags

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert {f["key"]: f["owner"] for f in flags.FLAGS} == {
        "tree": "TREE1", "jewel_sockets": "TREE1", "supports": "GEM77 / GEMB1", "jewel_craft": "TREE1",
        "balance": "every R10 lane"}
    result = {"summary": {}, "radius_jewels": [1], "groups": [{"gems": [{"name": "Chain II"}]}]}
    pending = {i["title"]: i["how"] for i in preview.checklist_items(result)}
    assert "(TREE1)" in pending["1.0 changes pending (jewel sockets)"]
    assert "(GEM77 / GEMB1)" in pending["1.0 changes pending (support gems)"]


def test_cyclone_needs_dual_swords_or_a_two_hand_sword():
    """The manager, 8 Dec 19:43: Cyclone's requirement (poe2db: Dual Swords or a Two Hand Sword) is this lane's. PoB's
    weaponTypes pass a single One Hand Sword: model.weapon_rule refuses it (the main skill's DPS x0)."""
    from builder.preview.weapon_rule import allowed, weapon_rule_model

    rule = [["Two Hand Sword"], ["One Hand Sword", "One Hand Sword"]]
    assert allowed(rule, ["Two Hand Sword"]) and allowed(rule, ["One Hand Sword", "One Hand Sword"])
    assert not allowed(rule, ["One Hand Sword"]) and not allowed(rule, ["One Hand Sword", "Dagger"])

    def build(*types):
        return SimpleNamespace(equipped={f"Weapon {i}": SimpleNamespace(type=t) for i, t in enumerate(types, 1)})

    cyclone = SimpleNamespace(name="Cyclone")
    mods, notes = weapon_rule_model(build("One Hand Sword"), cyclone)
    assert mods[0]["value"] == -100 and "Two Hand Sword" in notes[0]["basis"]
    assert weapon_rule_model(build("One Hand Sword", "One Hand Sword"), cyclone) == ([], [])
    assert weapon_rule_model(build("One Hand Sword"), SimpleNamespace(name="Slicing Winds")) == ([], [])


def test_pob_charges_cyclone_and_blade_plunge_a_second(engine):
    """AUDIT67 A67-8: Mana a second (channelled): PoB's ManaPerMinute, not a cost a use. (E0, 25 Dec: the live gems' own,
    Cyclone 2,957 a minute at level 20, Blade Plunge 1,805 at 13; the reveal showed 27.9 a second for the second.)"""
    preview.install(engine, BuildRequest(preview_1_0=True))
    dual = ["Rarity: Normal\nBroadsword\n", "Rarity: Normal\nBroadsword\n"]
    for skill, items, per_second in (("Cyclone 20/0 1", dual, 2957 / 60),
                                     ("Blade Plunge 13/0 1", ["Rarity: Normal\nCorroded Longsword\n"], 1805 / 60)):
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        for raw in items:
            engine.call("addItem", raw=raw)
        engine.call("addSkillGroup", text=skill, main=True)
        out = engine.call("stats", fields=["ManaCost", "ManaPerSecondCost"])
        # (PoB floors a cost to whole Mana, CalcOffence 2243 m_floor: 49.3 shows as 49; a cost a use was 49 x 5.1 uses)
        assert not out.get("ManaCost") and out["ManaPerSecondCost"] == math.floor(per_second), skill


def test_the_installer_takes_a_spirit_buff_with_no_damage(engine, monkeypatch):
    """FROM NEWS1 (the manager, 8 Dec 19:45; PoB's gem-line pattern takes letters only, SkillsTab.lua 700): a row with a Spirit reservation (model.spirit) and no damage_pct / mana
    installs, and PoB reserves its Spirit (Grim Bargain, Cloak of Darkness, Scrap Collector come this way)."""
    from builder.preview import lua as preview_lua

    row = {"name": "Newd Test Buff", "grantedEffectId": "PreviewNewd1TestBuffPlayer",
           "id": "Metadata/Items/Gems/Preview/SkillGemNewd1TestBuff", "gemType": "Buff", "support": False,
           "tags": ["buff", "persistent", "intelligence", "grants_active_skill"], "tagString": "Buff, Persistent",
           "skillTypes": ["OngoingSkill", "HasReservation", "Buff", "Persistent"], "reqStr": 0, "reqDex": 0,
           "reqInt": 50, "tier": 1, "description": "test",
           "model": {"shown_level": 1, "spirit": 30, "baseFlags": [], "constantStats": [], "stats": []}}
    monkeypatch.setattr(preview_lua, "gem_rows", lambda: [row])
    preview_lua.installer.cache_clear()
    try:
        engine.lua.run("PREVIEW_1_0_INSTALLED = nil", "newd1_test")
        engine.lua.run(preview_lua.installer(), "newd1_test_buff")
    finally:
        preview_lua.installer.cache_clear()
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    before = engine.call("stats", fields=["SpiritUnreserved"])["SpiritUnreserved"]
    engine.call("addSkillGroup", text="Newd Test Buff 1/0 1")
    after = engine.call("stats", fields=["SpiritUnreserved", "ManaCost"])
    assert before - after["SpiritUnreserved"] == pytest.approx(30) and not after.get("ManaCost")


def test_pob_scales_the_added_attack_time_with_attack_speed(engine):
    """RESEARCH101 R101-5 (HIGH; 1.0.0 line 852): Added Attack Time joins the weapon's base time and attack speed
    shortens both: Sand Scour on a 1.55 sword with 20% increased Attack Speed is 1.2 / (1 / 1.55 + 0.25), not
    1 / (1 / 1.55 / 1.2 + 0.25) (0.5's Total Attack Time)."""
    preview.install(engine, BuildRequest(preview_1_0=True))
    gloves = "Rarity: Rare\nNewd Grip\nStocky Mitts\n--------\n20% increased Attack Speed\n"
    # (E0, 25 Dec: the live Bloodied Blade also has 90% of base attack speed, attackSpeedMultiplier -10)
    for name, added, of_base in (("Sand Scour", 0.25, 1.0), ("Bloodied Blade", 0.5, 0.9)):
        speed = _stats(engine, f"{name} 20/0 1", ["Rarity: Normal\nDark Blade\n", gloves])["Speed"]
        assert speed == pytest.approx(1.2 / (1 / (_attack_rate("Dark Blade", 1.45) * of_base) + added), rel=0.01), name


def test_buried_blades_and_sand_disks_come_from_the_builds_own_makers(monkeypatch):
    """The manager, 8 Dec: BUILD the Buried Blades model (Rain of Steel's swords leave them) and Sand Disks, for
    Seething Metal (row 72) and GEMB1's Eroding Sands / Quench. No maker: 0. RESEARCH101 R101-52..54: a Blade Plunge
    release explodes every Blade once (used up); Rain of Steel's Blades count only within reach of the boss; Sand Stance
    comes from the Sand Scour cycle, fed by Frenzy Charges and Heavy Stuns, 0 without."""
    from builder.preview import buried, plunge, rain
    from builder.search import live_stats, models

    # R101-53's table (even spread, storm centred on the boss): 0.4 m boss: 7.6 / 10.2 / 3.0; 0.3 m: 7.2
    assert rain.in_storm(0.4 + 1.7, 18) == pytest.approx(7.6, abs=0.1)
    assert rain.in_storm(0.4 + 2.3, 18) == pytest.approx(10.2, abs=0.1)
    assert rain.swords_on_boss(0.4, 18) == pytest.approx(3.0, abs=0.1) and rain.in_storm(0.3 + 1.7, 18) == pytest.approx(7.2, abs=0.1)
    rates = {}
    monkeypatch.setattr(buried, "_uses", lambda build, main, stats, name: (rates.get(name, 0.0), "test", {}))
    monkeypatch.setattr(buried, "_rain_uses", lambda build, main, stats: (rates.get("Rain of Steel", 0.0),
                                                                           "test" if "Rain of Steel" in rates else ""))
    monkeypatch.setattr(buried, "_boss_radius", lambda stats: 0.4)
    main = SimpleNamespace(name="Slicing Winds")
    none = buried.blade_supply(None, main, {})
    assert none.rate == 0 and none.alive == 0 and "0" in none.how()
    rates.update({"Earthrend": 0.5})
    one = buried.blade_supply(None, main, {})
    base = plunge.blade_limit()  # (REL11: the live build's Limit: 10 in 1.0.0, 12 from 1.0.1)
    assert base == 10 or live_stats.since_1_0_1()
    assert one.rate == 0.5 and one.alive == pytest.approx(4.0) and one.limit == base
    rates.update({"Rain of Steel": 0.1})  # only the Blades within 2 m of the boss (not all 15, 1.0); +5 to the limit (GEMR33: 1.0's 15)
    near = rain.in_storm(0.4 + 2.0)
    both = buried.blade_supply(None, main, {})
    assert near < 15 and both.rate == pytest.approx(0.5 + 0.1 * near) and both.limit == base + 5
    assert both.alive == pytest.approx(4 + 0.1 * near * 8)
    rates["Blade Plunge"] = 2.0  # 3 plunges in 1.5 s: every Blade lives until the release (0.75 s on average)
    plunged = buried.blade_supply(None, main, {})
    n = plunge.best_channel(2.0, base)[0]  # (3 plunges under a Limit of 10: 1.5 s, 6 Blades a second)
    assert plunged.alive == pytest.approx((0.5 + 0.1 * near + min(base, 3 * n) / (n / 2.0)) * n / 2.0 / 2)
    # the release explodes the other makers' Blades once each, primed (3 plunges): 2.3 m reach, 150% more (1.0; MECHR7:
    # each explosion the plunge's hit x the 1.0 Explosion / plunge multipliers at gem level 20, 1.20 / 0.94)
    monkeypatch.setattr(buried, "models_number", lambda stats: 2.0)
    combo, how = buried.plunge_combo_dps(None, SimpleNamespace(name="Blade Plunge"), {}, 155.0)
    assert combo == pytest.approx((0.5 + 0.1 * rain.in_storm(0.4 + 2.3)) * 155 * 1.2 / 0.94 * 2.5) and "primed" in how
    del rates["Rain of Steel"], rates["Earthrend"]
    assert buried.plunge_combo_dps(None, SimpleNamespace(name="Blade Plunge"), {}, 155.0)[0] == 0
    rates.clear()
    rates["Sand Scour"] = 2.0
    disks = buried.disk_supply(None, main, {})
    assert disks.rate == 0 and disks.with_stance == 0  # (no Frenzy Charge and no Heavy Stun: 0)
    monkeypatch.setattr(models, "heavy_stun_rate", lambda stats: (0.4, "test"))
    scour = buried.disk_supply(None, SimpleNamespace(name="Sand Scour"), {})
    # (MECHR4: the 1.0 text: Sand Scour's disks come from a use that Consumes a Frenzy Charge; a Heavy Stun enters Sand
    # Stance but fires none)
    assert scour.with_stance == pytest.approx(0.4) and scour.rate == 0
    monkeypatch.setattr(models, "heavy_stun_rate", lambda stats: (5.0, "test"))
    assert buried.disk_supply(None, SimpleNamespace(name="Sand Scour"), {}).with_stance == pytest.approx(1.0)  # (uses / 2)


def test_seething_metal_installs_as_a_spirit_buff_and_counts_0_dps_until_its_damage_is_known(monkeypatch):
    from builder.preview import buried

    row = next(r for r in preview.gem_rows() if r["name"] == "Seething Metal")
    assert row["model"]["spirit"] == 30 and "damage_pct" not in row["model"]
    monkeypatch.setattr("builder.preview.duplicity._group", lambda build, name: {"index": 2} if name == "Seething Metal" else None)
    monkeypatch.setattr(buried, "blade_supply", lambda *a, **k: buried.Supply(rate=1.8, makers=[("Rain of Steel", 1.8, "t")]))
    mods, notes, added = buried.seething_model(None, SimpleNamespace(name="Slicing Winds"), {})
    assert not mods and added == 0 and "0.50 swords a second" in notes[0]["basis"] and "WAITS-1.0-DATA" in notes[0]["basis"]


def test_pob_reserves_seething_metals_spirit(engine):
    preview.install(engine, BuildRequest(preview_1_0=True))
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    before = engine.call("stats", fields=["SpiritUnreserved"])["SpiritUnreserved"]
    engine.call("addSkillGroup", text="Seething Metal 1/0 1")
    assert before - engine.call("stats", fields=["SpiritUnreserved"])["SpiritUnreserved"] == pytest.approx(30)


def test_a_gem_index_built_before_the_preview_install_still_finds_the_preview_gems():
    """TRAIN171's blocker (POE2T16454, test_usage in file order): a bridge call before Gems() installs the preview
    (usageRules, gemDeltas on a shared engine) built the bridge's by-name gem index without the preview gems, so the
    search's support what-ifs raised 'unknown gem Amplification'. The failing order on a fresh engine: index first,
    then the install, then a what-if with a preview support."""
    from builder.pob.engine import PobEngine

    fresh = PobEngine()
    try:
        fresh.call("newBuild")
        fresh.call("setLevel", level=90)
        fresh.call("equip", slot="Weapon 1", raw="Rarity: Normal\nWithered Wand\n", fields=[])
        fresh.call("addSkillGroup", text="Spark 20/0 1", main=True, fullDPS=True)
        spark = next(g for g in fresh.call("groups")["groups"] if g["gems"] and g["gems"][0]["name"] == "Spark")
        case = {"group": spark["index"], "slot": len(spark["gems"]) + 1}
        fresh.call("gemDeltas", cases=[{**case, "gem": "Precision I"}], fields=["FullDPS"], skipEHP=True)  # (the index)
        assert preview.install(fresh, BuildRequest(preview_1_0=True))
        results = fresh.call("gemDeltas", cases=[{**case, "gem": "Overchannel"}], fields=["FullDPS"], skipEHP=True)
        assert len(results["results"]) == 1
    finally:
        fresh.close()
