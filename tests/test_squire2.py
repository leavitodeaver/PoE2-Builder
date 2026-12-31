"""(SQUIRE2) The Squire judged by his real worth, and what reaches any Linked or Banner-near minion (builder/search/squire.py).
No PoB: stand-in builds only, none of them a real player's."""
import re

import pytest

from builder import ROOT, rules10
from builder.search import models, squire
from builder.search.models import Skill


@pytest.fixture(autouse=True)
def on_1_0(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)


# --- 1. he lives as long as he should (U141, U142) ---------------------------------------------------------------------

class LinkBuild:
    """One summon group (a Squire, or `limit` Skeletal Warriors) and, with `link`, a Holyflame Link in group 2."""
    ROW = {"minionLife": 2400.0, "minionLifeRegen": 0.0, "minionMelee": True, "minionRange": 6, "minionLevel": 90,
           "minionDefence": {"EnergyShield": 0, "Armour": 0, "FireResist": 30, "ColdResist": 30, "LightningResist": 30,
                             "ChaosResist": 0}}

    def __init__(self, link=0.0, taken=1.0, name="Summon Squire", main=1):
        self.link, self.name, self.main, self.ctx = link, name, main, None
        self.row = {**self.ROW, "minionDefence": models.with_taken(self.ROW["minionDefence"], taken)}

    def main_group(self):
        return {"index": self.main}

    def groups(self):
        out = [{"index": 1, "enabled": True, "gems": [{"name": self.name, "level": 20, "quality": 0}],
                "skills": [{"name": self.name}]}]
        if self.link:
            out.append({"index": 2, "enabled": True, "gems": [{"name": "Holyflame Link", "level": 18, "quality": 0}],
                        "skills": [{"name": "Holyflame Link"}]})
        return out

    def call(self, method, **kw):
        if method == "sourceLines":
            return {"lines": []}
        if method == "getConfig":
            return {"input": {"enemyDistance": 30}}
        if method == "summary":
            return {"level": 95}
        if method == "stats":
            return {"Life": 5000.0, "enemySkillTime": 0.0, "Ward": 0.0, "PresenceRadius": 60.0}
        if method == "activeSkills":
            skills = [{"name": self.name, "group": 1}]
            if self.link:
                skills.append({"name": "Holyflame Link", "group": 2,
                               "levelStats": {squire.LINKED_TAKEN: self.link} if kw.get("levelStats") else {}})
            return {"skills": skills}
        assert method == "useRates", method
        return {"rates": [{"index": i, "active": a, **self.row} for i, a in zip(kw["indices"], kw["actives"])]}


def killed(build, limit=1):
    from builder.search.assumptions import Assumptions, minion_boss_kill_rates
    found = [Skill(build.name, group=1, summon={"limit": limit, "duration": 0, "persistent": True, "melee": True})]
    return minion_boss_kill_rates(build, found, Assumptions(build).minion_rows(found), "Xesht, We That Are One")[(build.name, 1)]


def test_a_minion_that_takes_80_percent_less_damage_dies_far_less():
    before, now = killed(LinkBuild())[0], killed(LinkBuild(taken=0.2))[0]
    assert before > 0 and now < 0.6 * before


def test_the_linked_minion_takes_less_damage_and_the_row_without_it_is_the_old_reading():
    plain, _, plain_at = killed(LinkBuild())
    rate, how, at = killed(LinkBuild(link=-52.0))
    assert rate < plain and "takes 52% less damage (1 of its 1)" in how
    assert at[squire.NO_LINK] == pytest.approx(plain)
    assert squire.NO_LINK not in plain_at


def test_two_links_cover_two_of_several_minions():
    plain = killed(LinkBuild(name="Skeletal Warrior Minion"), limit=5)[0]
    five = killed(LinkBuild(link=-52.0, name="Skeletal Warrior Minion"), limit=5)[0]
    alone = squire.linked_kills(lambda d, *a, **k: (d["PhysicalTaken"] if "PhysicalTaken" in d else 1.0, ""), 0.48, 1)({})[0]
    assert alone == pytest.approx(0.48)
    assert squire.linked_kills(lambda d, *a, **k: (d.get("PhysicalTaken", 1.0), ""), 0.48, 5)({})[0] == pytest.approx(
        (0.48 + 4) / 5)
    assert squire.linked_kills(lambda d, *a, **k: (d.get("PhysicalTaken", 1.0), ""), 0.48, 5, 2)({})[0] == pytest.approx(
        (2 * 0.48 + 3) / 5)
    assert 0.5 * plain < five < plain  # (FIX1, U334: two Links stand at once, seen in game)


def test_you_link_the_main_skills_minion_first_then_where_a_link_covers_the_most():
    copies = {("Skeletal Warrior Minion", 1): 9, ("Summon Squire", 3): 1}
    assert squire.linked_copies(LinkBuild(main=1), copies) == {("Skeletal Warrior Minion", 1): 1, ("Summon Squire", 3): 1}
    assert squire.linked_copies(LinkBuild(main=7), copies) == {("Summon Squire", 3): 1, ("Skeletal Warrior Minion", 1): 1}
    assert squire.linked_copies(LinkBuild(), {}) == {}
    # (seen in game, 30 Dec 2026: the Squire and a tamed beast Linked at once; no third Link was seen)
    assert squire.linked_copies(LinkBuild(), {("Summon Squire", 3): 1, ("Companion: A", 4): 1, ("Companion: B", 5): 1}) == {
        ("Summon Squire", 3): 1, ("Companion: A", 4): 1}
    assert squire.linked_copies(LinkBuild(), {("Summon Squire", 3): 1}) == {("Summon Squire", 3): 1}
    assert squire.linked_copies(LinkBuild(), {("Skeletal Brute", 2): 3, ("Skeletal Cleric", 4): 4}) == {("Skeletal Brute", 2): 2}


def test_no_link_asks_the_engine_nothing():
    build = LinkBuild()
    build.call = lambda *a, **k: pytest.fail("asked")
    assert squire.link_taken(build) == (1.0, "")


@pytest.mark.parametrize("game", ["27491293", "27643583"])
def test_the_games_own_numbers_of_the_squire_and_the_link(game):
    folder = ROOT / "data" / "pob-data-1_0" / f"game-{game}" / "Data" / "Skills" / "other.lua"
    if not folder.is_file():
        pytest.skip(f"no engine data of game {game} here")
    text = folder.read_text(encoding="utf-8")

    def entry(skill):
        start = text.index(f'skills["{skill}"] = {{')
        return text[start:text.index("\n}", start)]
    assert '"active_skill_minion_damage_taken_+%_final", -80' in entry("SquireCompanionPlayer")
    link = entry("HolyflameLinkPlayer")
    assert f'"{squire.LINKED_TAKEN}"' in link and re.search(r"\[20\] = \{ \d+, \d+, -54,", link)
    bridge = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert 'data.skillStatMap["active_skill_minion_damage_taken_+%_final"] = {' in bridge


# ---- 2. What he does: his own rotation (U143, U145, U140)

SPIN = {"name": "Whirling Assault", "hit": 100.0, "time": 1.4, "strike": True, "area": True,
        "hits": squire.HITS_A_USE["Whirling Assault"], "counted": 100.0 / 1.4}
BELL = {"name": "Tempest Bell", "hit": 250.0, "time": 0.5, "cooldown": 0.5, "combo": 4.0, "strike": False, "area": True,
        "wave": {"hit": 60.0, "every": 0.3, "limit": 10, "lasts": 6.0, "allowed": 3, "ramp": 0.0}}


def test_whirling_assault_lands_the_game_files_eight_hits_a_use():
    got = squire.rotation([SPIN])
    assert got["dps"] == pytest.approx(8 * 100 / 1.4, rel=1e-6)
    assert got["hits"] == pytest.approx(8 / 1.4, rel=1e-6)
    assert squire.rotation([{**SPIN, "hits": None}])["dps"] == pytest.approx(100 / 1.4, rel=1e-6)  # (a plain skill: one)


def _sets(**labels):
    return [{"label": k.replace("_", " "), "AverageDamage": d, "CastRate": r, "Speed": r} for k, (d, r) in labels.items()]


def test_his_other_skills_land_every_hit_of_a_use():
    rapid = squire.parts_of("Rapid Assault", _sets(Normal_Strikes=(10.0, 1.0), Final_Strike=(30.0, 1.0), Explosion=(99.0, 1.0)))
    got = squire.rotation([{**SPIN, "name": "Rapid Assault", "hit": 10.0, "time": 1.0, **rapid}])
    assert got["dps"] == pytest.approx(5 * 10 + 30) and got["hits"] == pytest.approx(6)
    blade = squire.parts_of("Bloodied Blade", _sets(Strikes=(10.0, 1.0), Explosion=(99.0, 1.0)))
    assert squire.rotation([{**SPIN, "hit": 10.0, "time": 1.0, **blade}])["dps"] == pytest.approx(20)
    slam = squire.parts_of("Rolling Slam", _sets(Rolling_Slam=(1.0, 1.0), First_Slam=(10.0, 1.0), Second_Slam=(40.0, 1.0)))
    assert squire.rotation([{**SPIN, "hit": 10.0, "time": 1.0, **slam}])["dps"] == pytest.approx(50)
    assert squire.parts_of("Boneshatter", _sets(Strike=(10.0, 1.0)))["hits"] is None  # (one hit a use)
    assert "lands" not in squire.parts_of("Rapid Assault", _sets(Normal_Strikes=(10.0, 1.0)))  # (a set missing: one hit)


def test_a_series_goes_step_by_step_and_starts_again_after_another_skill():
    ice = squire.parts_of("Ice Strike", _sets(Normal_Strikes=(10.0, 1.0), Third_Strike=(40.0, 0.5)))
    move = {**SPIN, "name": "Ice Strike", "hit": 10.0, "time": 1.0, **ice}
    assert squire.rotation([move])["dps"] == pytest.approx((10 + 10 + 40) / 4, rel=0.02)  # (1 + 1 + 2 seconds)
    slow = {"name": "Boneshatter", "hit": 300.0, "time": 1.0, "strike": True, "area": True}
    assert squire.rotation([move, slow])["dps"] == pytest.approx(310 / 2, rel=0.02)  # (never past its first step)
    drill = squire.parts_of("Perforate", [{"label": n, "AverageDamage": d, "CastRate": 1.0} for n, d in
                                          (("Strikes", 10.0), ("Hidden", 20.0), ("Hidden", 30.0), ("Drill", 5.0), ("Blood Waves", 99.0))])
    assert squire.rotation([{**move, **drill}])["dps"] == pytest.approx((10 + 20 + 35) / 3, rel=0.02)
    _, (note,), _ = squire.rotation_model("Summon Squire", 2, [{**move, "counted": 10.0}])
    assert "in a series of 10, 10, 40" in note["basis"]


def test_his_bell_waits_for_his_own_strikes_and_rings_from_his_hits():
    got = squire.rotation([SPIN, BELL])
    # four spins, a Bell: 6.1 s a round, one Combo a use however many hits it lands
    assert got["uses"]["Tempest Bell"] == pytest.approx(got["uses"]["Whirling Assault"] / 4, rel=0.03)
    # a Bell takes 10 hits: eight in the next spin, two in the one after; one shockwave per 0.3 s of them
    assert 3 <= got["waves"] / got["uses"]["Tempest Bell"] <= 5
    # a skill that isn't an Area Attack rings nothing (the lower reading, as for your own Bell)
    assert squire.rotation([{**SPIN, "area": False}, BELL])["waves"] == 0


def _boosted(move, every=3.0, **more):
    return {**move, "boost": {f"Ancestral Call II on {move['name']}": every}, **more}


def test_two_ancestral_spirits_repeat_a_boosted_use_at_half():
    spin = {**SPIN, "time": 1.9}
    plain, both = squire.rotation([spin]), squire.rotation([_boosted(spin)])
    assert both["boosts"]["Whirling Assault"] == pytest.approx(1 / 3.8, rel=0.02)  # (every second spin of 1.9 s)
    assert both["dps"] == pytest.approx(plain["dps"] * 1.5, rel=0.02)  # (two at 50% less: such a use counts twice)
    assert squire.rotation([_boosted(spin)], spirits=1)["dps"] == pytest.approx(plain["dps"] * 1.25, rel=0.02)
    assert squire.rotation([_boosted(spin)], spirits=0)["dps"] == pytest.approx(plain["dps"])
    assert both["hits"] == pytest.approx(plain["hits"])  # (the spirits' Hits give no Rage and no Souls here)


def test_a_boosted_bell_is_three_bells_and_each_skill_has_its_own_timer():
    one, three = squire.rotation([SPIN, BELL]), squire.rotation([SPIN, _boosted(BELL)])
    assert three["waves"] == pytest.approx(3 * one["waves"], rel=0.01) and three["uses"] == one["uses"]  # (no Combo from it)
    # its landing twice, and the two spirits' shockwaves at half
    more = one["uses"]["Tempest Bell"] * 250 + one["waves"] * 60
    assert three["dps"] == pytest.approx(one["dps"] + more, rel=0.01)
    # no more Bells than he may have, his own first
    alone = [SPIN, _boosted({**BELL, "wave": {**BELL["wave"], "allowed": 1}})]
    assert squire.rotation(alone)["waves"] == pytest.approx(squire.rotation([SPIN, alone[1] | {"boost": {}}])["waves"])
    both = squire.rotation([_boosted(SPIN), _boosted(BELL)])["boosts"]
    assert both["Tempest Bell"] == pytest.approx(three["boosts"]["Tempest Bell"]) and both["Whirling Assault"] > 0.2


def test_a_hair_more_speed_never_jumps_his_damage():
    """(POE2T38424: three spins took just about the boost's 3 s, and the build's DPS flipped by 10% and never came to rest)"""
    assert squire.due_share(0.7) == 1.0 and squire.due_share(1.5) == pytest.approx(0.5)
    assert squire.due_share(3.0) == pytest.approx((1 / 3 + 1 / 4) / 2)
    assert squire.due_share(0.0) == 1.0
    for ring in (False, True):
        per_use = []
        for n in range(41):
            at = 0.9 + n * 0.005
            got = squire.rotation([_boosted({**SPIN, "time": at}), _boosted(BELL)], ring=ring)
            per_use.append(got["dps"] / got["uses"]["Whirling Assault"])
        # (2.3% is left where a spin fits one more of a Bell's shockwaves, one per 0.3 s: that step is there without a boost too)
        assert all(abs(b / a - 1) < 0.03 for a, b in zip(per_use, per_use[1:])), per_use


def test_the_lower_reading_of_the_spirits_on_his_bells_counts():
    """Their Hits may ring his Bells: more shockwaves, and a Bell's 10 Hits gone sooner."""
    moves = [_boosted(SPIN), _boosted(BELL)]
    ways = [squire.rotation(moves, ring=ring)["dps"] for ring in (False, True)]
    assert ways[0] != pytest.approx(ways[1])
    _, (note,), got = squire.rotation_model("Summon Squire", 2, moves)
    assert got["dps"] == pytest.approx(min(ways))
    assert "Ancestral Call II: two ancestral spirits repeat Whirling Assault" in note["basis"]
    assert "Without them x" in note["basis"] and "one of the two reaching the boss" in note["basis"]
    assert "ancestral" not in squire.rotation_model("Summon Squire", 2, [SPIN, BELL])[1][0]["basis"]


def test_what_a_boost_takes_and_what_it_leaves_out():
    from types import SimpleNamespace

    def gem(*types):
        return {"skillTypes": list(types)}

    ctx = SimpleNamespace(gems={
        "Whirling Assault": gem("Attack", "Melee", "MeleeSingleTarget"), "Boneshatter": gem("Attack", "Melee", "MeleeSingleTarget"),
        "Tempest Bell": gem("Attack", "Melee", "HasUsageCondition", "SpecialAncestralBoost"),
        "Rolling Slam": gem("Attack", "Melee", "Slam"), "Seismic Cry": gem("Warcry"),
        "A finisher": gem("Attack", "MeleeSingleTarget", "HasUsageCondition"), "A trigger": gem("Attack", "MeleeSingleTarget", "Triggered")})
    call = {"Summon Squire", "Ancestral Call II"}
    assert list(squire.boosts_of(ctx, "Whirling Assault", call)["boost"].values()) == [3.0]
    assert list(squire.boosts_of(ctx, "Tempest Bell", {"Ancestral Call I"})["boost"].values()) == [5.0]
    for name in ("Rolling Slam", "Seismic Cry", "A finisher", "A trigger"):
        assert squire.boosts_of(ctx, name, call) == {}, name
    assert squire.boosts_of(ctx, "Whirling Assault", {"Summon Squire"}) == {}
    # the spear's own line: one timer for all his Strikes
    line = ["Strikes are Ancestrally Boosted, no more than once every 6 seconds"]
    own = [squire.boosts_of(ctx, n, set(), line)["boost"] for n in ("Whirling Assault", "Boneshatter")]
    assert own[0] == own[1] and list(own[0].values()) == [6.0]
    slow = {"name": "Boneshatter", "hit": 300.0, "time": 1.0, "strike": True, "area": True}
    got = squire.rotation([{**SPIN, "boost": own[0]}, {**slow, "boost": own[1]}])
    assert sum(got["boosts"].values()) <= 1 / 6 + 0.01


def test_ancestral_crescendo_boosts_a_series_last_step():
    ice = squire.parts_of("Ice Strike", _sets(Normal_Strikes=(10.0, 1.0), Third_Strike=(40.0, 0.5)))
    move = {**SPIN, "name": "Ice Strike", "hit": 10.0, "time": 1.0, **ice, "boost": {}, "final": True}
    assert squire.rotation([move])["dps"] == pytest.approx((10 + 10 + 40 * 2) / 4, rel=0.02)
    assert squire.rotation([{**SPIN, "final": True}])["boosts"] == {}  # (no series, no Final Strike)


def test_the_search_tries_the_spirits_supports_on_his_group_for_real():
    his = _squire_group("Whirling Assault")
    assert squire.spirit_scouts(his) == {"Ancestral Call I", "Ancestral Call II", "Ancestral Crescendo"}
    assert squire.spirit_scouts({"index": 1, "enabled": True, "gems": [_gem("Whirling Assault")]}) == set()
    assert squire.spirit_scouts(None) == set()


@pytest.mark.parametrize("game", ["27491293", "27643583"])
def test_ancestral_calls_own_data_takes_his_strikes_and_his_bell(game):
    """The support's text says no Skills used by Minions; its type lists hold nothing his skills have (a video shows it on him)."""
    folder = ROOT / "data" / "pob-data-1_0" / f"game-{game}" / "Data" / "Skills"
    if not folder.is_dir():
        pytest.skip(f"no engine data of game {game} here")
    text = (folder / "sup_str.lua").read_text(encoding="utf-8")
    entry = text[text.index('skills["SupportAncestralCallPlayerTwo"]'):][:1600]
    need, out = (re.search(rf"{key} = {{(.*?)}}", entry).group(1) for key in ("requireSkillTypes", "excludeSkillTypes"))
    assert set(re.findall(r"SkillType\.(\w+)", need)) == {"Strike", "SpecialAncestralBoost"}
    named = set(re.findall(r"SkillType\.(\w+)", out))
    assert named == {*squire.NO_BOOST, "HasUsageCondition", "IsTempestBell", "NOT", "AND"}
    assert re.search(r'"ancestral_call_spirit_strike_interval_ms", (\d+)', entry).group(1) == "3000"
    others = "".join(p.read_text(encoding="utf-8") for p in folder.glob("*.lua"))
    squires = others[others.index('skills["SquireCompanionSupport"]'):][:3000]
    assert re.search(r"addSkillTypes = {(.*?)}", squires).group(1).strip() == ""


def test_a_combo_skill_alone_deals_nothing():
    """(MISSING12, U197: it was left at PoB's number at will, though nothing feeds it: held at 1% now)"""
    assert squire.rotation([BELL])["dps"] == 0
    (mod,), _, _ = squire.rotation_model("Summon Squire", 2, [{**BELL, "counted": 5.0}])
    assert mod["value"] == pytest.approx(-99)


def test_two_plain_attacks_take_turns_and_a_warcry_costs_its_time():
    slow = {"name": "Boneshatter", "hit": 300.0, "time": 1.0, "strike": True, "area": True}
    cry = {"name": "Seismic Cry", "hit": 0.0, "time": 1.0, "every": 8.0}
    both = squire.rotation([{**SPIN, "hits": None}, slow])
    assert both["uses"]["Boneshatter"] == pytest.approx(both["uses"]["Whirling Assault"], rel=0.02)
    assert both["dps"] == pytest.approx(400 / 2.4, rel=0.02)
    cried = squire.rotation([slow, cry])
    assert cried["uses"]["Seismic Cry"] == pytest.approx(1 / 8, rel=0.05)
    assert cried["dps"] == pytest.approx(300 * 7 / 8, rel=0.02)


def test_the_rotation_is_one_factor_on_the_companions_own_group():
    mods, notes, got = squire.rotation_model("Summon Squire", 2, [SPIN, BELL])
    (mod,) = mods
    assert (mod["name"], mod["type"], mod["skill"], mod["group"]) == ("DPS", "MORE", "Summon Squire", 2)
    assert mod["minion"]  # (POE2T38409: on you it reached nothing; PoB reads his DPS from his own mods)
    assert 1 + mod["value"] / 100 == pytest.approx(got["dps"] / SPIN["counted"])
    assert "8 hits" in notes[0]["basis"] and "none of yours" in notes[0]["basis"]


def _gem(name, *types, support=False):
    return {"name": name, "enabled": True, "support": support, "skillTypes": list(types)}


GEMS = {"Whirling Assault": {"skillTypes": ["Attack", "Melee", "Area"], "weaponTypes": ["Staff"]},
        "Tempest Bell": {"skillTypes": ["Attack", "Melee", "Area", "HasUsageCondition"], "weaponTypes": ["Staff"]},
        "Seismic Cry": {"skillTypes": ["Warcry"]}, "Summon Squire": {"skillTypes": ["Meta"]}}


def _squire_group(*names):
    return {"index": 2, "enabled": True, "gems": [_gem("Summon Squire"), *(_gem(n) for n in names)]}


def test_his_skills_are_his_and_yours_stay_yours(monkeypatch):
    from builder import rules10
    from builder.search import conditions

    monkeypatch.setattr(rules10, "on", lambda: True)
    his, mine = _squire_group("Tempest Bell", "Whirling Assault"), {"index": 3, "enabled": True, "gems": [_gem("Tempest Bell")]}
    assert squire.own_skill(his, "Tempest Bell", GEMS) and not squire.own_skill(mine, "Tempest Bell", GEMS)
    assert not squire.own_skill(his, "Summon Squire", GEMS)
    assert squire.own_strikes(his, "Tempest Bell", GEMS.get) == [squire.SWING, "Whirling Assault"]  # (FIX1, U328: his weapon's own)
    assert squire.own_strikes(_squire_group("Tempest Bell"), "Tempest Bell", GEMS.get) == [squire.SWING]
    # the bridge gives a Bell or a Warcry after the plain Attacks: so does the reader of "its first skill"
    monkeypatch.setattr(conditions, "rules10_on", lambda: True)
    assert conditions.companion_firsts([his], GEMS) == {2: ("Whirling Assault", "Summon Squire")}
    assert conditions.companion_firsts([_squire_group("Seismic Cry")], GEMS) == {2: ("Seismic Cry", "Summon Squire")}


def test_the_hits_a_use_of_your_skills_leave_his_alone(monkeypatch):
    """(MISSING6's strikes.side gives a side Whirling Assault its eight Hits; his are in his own rotation, HITS_A_USE)"""
    from types import SimpleNamespace

    from builder import rules10
    from builder.search import strikes

    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.delenv(strikes.SWITCH, raising=False)
    yours = {"index": 3, "enabled": True, "fullDPS": True, "gems": [_gem("Whirling Assault")]}
    his = _squire_group("Whirling Assault")
    for group in (yours, his):
        group["skills"] = [{"name": "Whirling Assault"}]

    def side(*groups):
        build = SimpleNamespace(groups=lambda: list(groups), main_group=lambda: {"index": 1}, call=lambda method, **args: {
            "useRates": {"rates": [{"weapons": "one"}]},
            "setRates": {"chosen": "Whirling Assault", "sets": [{"label": "Whirling Assault", "TotalDPS": 100.0, "Speed": 1.0}]},
        }[method])
        return strikes.side(SimpleNamespace(build=build), None)[0], build.side_strikes

    mods, hits = side(yours)
    assert [m["value"] for m in mods] == [700.0] and hits[3][0] == 8
    assert side(his) == ([], {})


def test_his_warcries_count_at_his_own_pace(monkeypatch):
    from builder import rules10
    from builder.search import conditions

    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(conditions, "rules10_on", lambda: True)
    group = _squire_group("Whirling Assault", "Seismic Cry")
    row = {"index": 2, "name": "Summon Squire", "minionSpeed": 0.7,
           "companionUses": {"Whirling Assault": 0.6, "Seismic Cry": 0.125}}
    got = conditions.event_rates([group], GEMS, "x", set(), 0.0, lambda i: [row], ["when you use a Warcry"])
    assert got["Warcry"][0] == pytest.approx(0.125)
    row.pop("companionUses")  # (not read: 0 as before, never the Attack's pace)
    got = conditions.event_rates([group], GEMS, "x", set(), 0.0, lambda i: [row], ["when you use a Warcry"])
    assert got["Warcry"][0] == 0


# ---- 3 and 4. His own Rage and Souls (U149); what reaches him from you (U150)

SOUL_LINES = ["Eat a Soul when you Hit an enemy with an Open Weakness", "Reveal Weaknesses against Rare and Unique enemies"]


def test_the_rage_on_his_items_climbs_to_its_maximum_and_starts_again_after_a_death():
    assert squire.rage_held(1, 6.0, 30, 150) == pytest.approx(30 * (1 - 15 / 300))  # (2 a second: 15 s to 30)
    assert squire.rage_held(1, 6.0, 30, 10) == pytest.approx(10)  # (dead after 10 s: half of the 20 it reached)
    assert squire.life_stretch(1.0, 200) == 200 and squire.life_stretch(0.8, 200) == pytest.approx(32)
    (mod,), notes = squire.own_rage("Summon Squire", 2, ["Gain 1 Rage on Melee Hit"], 6.0, 150.0)
    assert (mod["name"], mod["type"], mod["minion"], mod["modFlags"], mod["group"]) == ("Damage", "MORE", True, ["Attack"], 2)
    assert mod["value"] == pytest.approx(28.5) and notes
    assert squire.own_rage("Summon Squire", 2, ["+20 to maximum Life"], 6.0, 150.0) == ([], [])


def test_his_items_lines_are_path_of_buildings_own():
    """(A67-631: the raw text says "{enchant}{rune}Gain 1 Rage on Melee Hit", or only "Rune: <name>": it gave no Rage)"""
    from types import SimpleNamespace

    asked = []
    build = SimpleNamespace(squire_gear={"Gloves": object()}, call=lambda method, **args: asked.append(method) or {
        "lines": ["Gain 1 Rage on Melee Hit"]})
    texts = squire.his_lines(build)
    assert asked == ["squireLines"] and squire.own_rage("Summon Squire", 2, texts, 6.0, 150.0)[0]
    assert squire.his_lines(SimpleNamespace(squire_gear={})) == [] and squire.his_lines(SimpleNamespace()) == []


def test_a_mark_is_cast_once_while_it_lasts():
    """(A67-635: at its 0.5 s cooldown he cast it between all his Attacks: x0.88, AUDIT112's real run)"""
    assert squire.every_of({"Mark"}, 0.5, 8.0) == 8.0 and squire.every_of({"Mark"}, 0.5, 0.0) == squire.BONUS_WINDOW
    assert squire.every_of({"Warcry"}, 8.0, 4.0) == 8.0 and squire.every_of({"Attack", "Melee"}, 4.0, 2.0) == 0.0
    strike = {"name": "Boneshatter", "hit": 100.0, "time": 0.92, "strike": True, "area": True}
    mark = {"name": "Freezing Mark", "hit": 0.0, "time": 0.5, "cooldown": 0.5, "every": squire.every_of({"Mark"}, 0.5, 8.0)}
    alone, both = squire.rotation([strike]), squire.rotation([strike, mark])
    assert both["uses"]["Boneshatter"] >= 0.9 * alone["uses"]["Boneshatter"] and both["uses"]["Freezing Mark"] > 0.1


def test_his_souls_need_a_weakness_to_hit():
    mods, notes = squire.own_souls("Summon Squire", 2, SOUL_LINES, 6.0, 150.0)
    speed, more = mods
    assert (speed["name"], speed["type"], speed["minion"]) == ("Speed", "INC", True) and 20 < speed["value"] < 50
    assert more["value"] == pytest.approx(100 * (1 / (0.45 / 1.2 + 0.55) - 1))  # (U190: 8.1, 45% of the Life, not of the time: 9.0)
    assert squire.own_souls("Summon Squire", 2, SOUL_LINES[:1], 6.0, 150.0) == ([], [])  # (nothing reveals one: 0)
    yours, _ = squire.own_souls("Summon Squire", 2, SOUL_LINES[:1], 6.0, 150.0, yours=0.45)
    assert [m["name"] for m in yours] == ["Speed"]  # (you reveal it: he eats, the 20% is yours)
    on_map, _ = squire.own_souls("Summon Squire", 2, SOUL_LINES, 6.0, 1800.0, rares=0.2)
    assert on_map[1]["value"] == pytest.approx(0.2 * more["value"], rel=1e-4)


class _LinkBuild:
    def __init__(self, link=True, life=3000):
        self.link, self.life = link, life

    def groups(self):
        return [{"index": 5, "enabled": True, "gems": [{"name": "Holyflame Link"}] if self.link else []}]

    def main_group(self):
        return None

    def call(self, method, **kw):
        if method == "activeSkills":
            return {"skills": [{"name": "Holyflame Link", "levelStats": dict(zip(squire.LINK_FIRE, (49, 69, 2)))}]}
        return {"Life": self.life}


def test_the_links_fire_is_on_the_linked_minions_only():
    mods, (note,) = squire.link_fire(_LinkBuild(), {("Summon Squire", 2): 1.0, ("Companion: A", 4): 1.0, ("Skeletal Warrior", 3): 4.0})
    assert [(m["name"], m["value"], m["skill"], m["group"], m["modFlags"]) for m in mods] == [
        (field, value, name, group, ["Attack"]) for name, group in (("Summon Squire", 2), ("Companion: A", 4))
        for field, value in (("FireMin", 109), ("FireMax", 129))]
    assert note["links"] == 2 and "Summon Squire and Companion: A" in note["play"]
    four, _ = squire.link_fire(_LinkBuild(life=1), {("Skeletal Warrior", 3): 4.0})  # (two of four: half each)
    assert four[0]["value"] == pytest.approx(49.02 / 2, rel=1e-3)
    assert squire.link_fire(_LinkBuild(link=False), {("Summon Squire", 2): 1.0}) == ([], [])


def test_your_banners_stand_for_your_minions_too():
    lua = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert lua.count("bridge.installMinionBanners()") == 2  # (written, and called at start-up)
    assert 'modLib.createMod("Condition:BannerPlanted", "FLAG", true' in lua
    assert "bridge.modFlagBits(mod.modFlags)" in lua


def test_a_note_without_its_basis_never_costs_the_result():
    """(POE2T38419: the notes of an item that grants bonuses hold a label and a value alone)"""
    from builder.report.checklist import checklist

    rows = [{"label": "An item: what it gives", "value": "Life"}, {"label": "Souls*", "value": 3.0, "basis": "why", "confidence": "LOW"}]
    said = [item["why"] for item in checklist({"assumptions": rows})]
    assert said[0] == "Assumed Life; PoB doesn't model it."
    assert "(why)" in said[1] and said[1].endswith("Confidence: LOW.")


def _paste(*groups):
    return {"skillGroups": [{"index": i + 1, "enabled": True, "main": i == len(groups) - 1, "fromItem": False,
                             "gems": [{"name": n, "support": False} for n in names]} for i, names in enumerate(groups)]}


def test_a_pasted_squire_gets_a_start_of_his_own(monkeypatch):
    """(PoB reads him 0, as no code holds his gear: three skills that deal a little took every start)"""
    from types import SimpleNamespace

    from builder.search import skeletons

    code = _paste(["Blade"], ["Summon Squire", "Whirl", "Bell"], ["Raise Shield"], ["Cry"], ["Shield Skill"])
    assert skeletons.paste_main_candidates(code, "Shield Skill") == ["Blade", "Summon Squire", "Raise Shield", "Cry"]
    alone = _paste(["Summon Squire"], ["Shield Skill"])  # (no skill of his: he fights with nothing)
    assert skeletons.paste_main_candidates(alone, "Shield Skill") == ["Summon Squire"]
    monkeypatch.setattr(skeletons, "seed_skeletons", lambda ctx, facts, name: ([SimpleNamespace(label=name, main_skill=name)], []))
    monkeypatch.setattr(skeletons, "required_damage_starts", lambda *a: ([], []))
    request = SimpleNamespace(main_skill=None, origin=None, focus=None, require=SimpleNamespace(skills=[]))
    monkeypatch.setattr(skeletons, "central_of", lambda request: None)
    from builder.search import screen_rank

    monkeypatch.setattr(screen_rank, "required_weapon_kinds", lambda ctx: [])
    monkeypatch.setattr(screen_rank, "minion_main_wanted", lambda request: False)
    monkeypatch.setattr(screen_rank, "main_kinds_wanted", lambda request: [])
    ctx = SimpleNamespace(request=request, compiled=SimpleNamespace(filters=SimpleNamespace(forbidden_gems=set())))
    saved = SimpleNamespace(label="Shield Skill", main_skill="Shield Skill")
    readings = {"Blade": 900.0, "Raise Shield": 50.0, "Cry": 5.0}
    starts, _ = skeletons.free_main_skills(ctx, code, saved, readings, [])
    assert [s.main_skill for s in starts] == ["Summon Squire", "Blade", "Raise Shield", "Cry"]
    ctx.compiled.filters.forbidden_gems = {"Summon Squire"}
    starts, _ = skeletons.free_main_skills(ctx, code, saved, readings, [])
    assert "Summon Squire" not in [s.main_skill for s in starts]


def test_check_a_build_reads_his_damage_not_only_the_saved_skills(monkeypatch):
    """(POE2T38417: with his items on the form the number stayed the saved skill's)"""
    from builder.pob import codes
    from builder.web import app

    xml = ('<PathOfBuilding2><Skills activeSkillSet="1"><SkillSet id="1"><Skill enabled="true"><Gem nameSpec="Summon Squire" '
           'gemId="SkillGemX" enabled="true"/><Gem nameSpec="Whirl" gemId="SkillGemX" enabled="true"/></Skill></SkillSet></Skills>'
           '</PathOfBuilding2>')
    calls = []

    class Pool:
        def broadcast(self, method, **args):
            calls.append((method, args))
            if method == "facts":
                return [{**_paste(["Summon Squire", "Whirl"], ["Shield Skill"]), "stats": {"CombinedDPS": 397.0, "FullDPS": 0}, "items": [],
                         "className": "Duelist", "ascendClassName": "Knight", "level": 95, "allocated": 1, "ascendancyAllocated": 1,
                         "warnings": []}]
            if method == "stats":
                return [{"Minion.CombinedDPS": his, "Minion.TotalDPS": his}]
            return [{}]

    monkeypatch.setattr(app.engine, "_pool", Pool())
    from builder.search import pasted_items

    monkeypatch.setattr(pasted_items, "correct_loaded", lambda call, *a: None)
    monkeypatch.setattr(app, "player_buttons", lambda facts: [])
    monkeypatch.setattr(app, "result_with_code", lambda code: None)
    his = 17000.0
    read = app.inspect(app.InspectBody(code=codes.encode(xml)))
    assert ("setGroup", {"index": 1, "main": True, "mainActiveSkill": 1}) in calls
    assert read["stats"]["Minion.CombinedDPS"] == 17000.0 and read["mainSkill"] == "Shield Skill"
    assert read["squire"]["dps"] == 17000.0 and read["squire"]["saved_dps"] == 397.0
    his = 0.0  # (nobody said what he wears: the saved skill's number, and the note that his gear is missing)
    read = app.inspect(app.InspectBody(code=codes.encode(xml)))
    assert read["squire"]["dps"] is None and "gear is missing" in read["squire"]["note"]
    assert not read["stats"].get("Minion.CombinedDPS")


def test_a_wrapper_put_on_before_every_calculation_goes_on_once():
    """(installDerived runs before every calculation: without a mark of its own each run would wrap the last wrapper again,
    and every build would score slower the longer its search lasts)"""
    lua = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    block = lua.split("function bridge.installMinionBanners()", 1)[1].split("\nend\n", 1)[0]
    guard, mark, wrap = (block.index(text) for text in ("if calcs.ledgerMinionBanners or", "calcs.ledgerMinionBanners = true",
                                                        "calcs.buildActiveSkillModList = function"))
    assert guard < mark < wrap and block.count("calcs.buildActiveSkillModList = function") == 1


# ---- Step 3: each Banner grants Inspiring Leader's resistances (U146)

def test_every_banner_line_rides_on_the_banners_own_aura():
    lua = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    block = lua.split("function bridge.installMinionBanners()", 1)[1].split("\nend\n", 1)[0]
    for stat in ("base_skill_buff_banner_attack_speed_+%_to_apply", models.DREAD_MAX_RES_STAT, models.DREAD_AILMENT_STAT):
        assert stat in block, stat
    source = (ROOT / "builder" / "search" / "assumptions.py").read_text(encoding="utf-8")
    assert "br_scale" not in source  # (PoB scales each Banner's resistances itself: never twice)
    (mod,), _ = models.banner_res_model(["Banners also grant +25% to all Elemental Resistances for affected targets"], True)
    assert mod["line"] == "Banners also grant +25% to all Elemental Resistances" and mod["scale"] == 1


def test_his_iron_grip_and_iron_will_are_the_right_way_round():
    raw = "Rarity: RARE\nGale Grasp\nOrnate Gauntlets\nIron Will\n+20 to maximum Life"
    fixed = squire.his_item(raw).split("\n")
    assert "1% increased Spell Damage per 2 Strength" in fixed and "Iron Will" not in fixed and fixed[-1] == "+20 to maximum Life"
    assert "1% increased Projectile Attack Damage per 2 Strength" in squire.his_item("Iron Grip")
    assert squire.his_item(None) is None and squire.his_item(squire.his_item(raw)) == squire.his_item(raw)
