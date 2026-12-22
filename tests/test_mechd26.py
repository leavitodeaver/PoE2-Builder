"""MECHD26: Skyfall's Verisium Infusions are shared with the elemental consumers their own element doesn't cover
(RESEARCH60 R60-7, MEDIUM: "only uncovered uses compete with Skyfall"); before, Skyfall had the whole Verisium supply
(a small OVERCOUNT where the build makes few of a consumer's element)."""
import pytest

from builder.search import conditions


class _Build:
    archon_losses = None

    def __init__(self, gems):
        self.gems = gems

    def call(self, name, **_):
        assert name == "groups"
        return {"groups": [{"index": 1, "gems": [{"name": n} for n in self.gems]}]}


def _cond(monkeypatch, gems, main, uses, supply):
    c = conditions.Conditions.__new__(conditions.Conditions)
    c.build, c.main_skill = _Build(gems), main
    monkeypatch.setattr(c, "_group_uses", lambda groups, names: {n: uses[n] for n in names if n in uses})
    monkeypatch.setattr(c, "_chosen_use", lambda n: 0.0)
    monkeypatch.setattr(c, "_infusion_supply", lambda lines, bomb=False, elements=None: ({"Fire": 0.0, "Cold": 0.0, "Lightning": 0.0, "Any": 1.0,
                                                               **supply}, []))
    return c


def test_uncovered_elemental_uses_compete_for_verisium(monkeypatch):
    # Fireball (main, 2 casts/s, 0.5 Fire Infusions/s) leaves 1.5/s uncovered; Arc at 1/s with 2 Lightning/s: covered
    c = _cond(monkeypatch, ["Fireball", "Arc", "Skyfall"], "Fireball", {"Arc": 1.0}, {"Fire": 0.5, "Lightning": 2.0})
    short, how = c.verisium_shortfall([], {"Speed": 2.0})
    assert short == pytest.approx(1.5) and "Fireball 1.50/s" in how and "Arc" not in how and "R60-7" in how
    # (its share of the fight: Speed x _main_share)
    assert c.verisium_shortfall([], {"Speed": 2.0, "_main_share": 0.5})[0] == pytest.approx(0.5)


def test_multi_element_consumers_take_what_the_single_ones_leave(monkeypatch):
    # Ice Nova takes 1 of the 1.5 Cold; Firestorm (any element) finds the 0.5 left and 0.25 Fire: 1 - 0.75 uncovered
    c = _cond(monkeypatch, ["Ice Nova", "Firestorm"], "Ice Nova", {"Firestorm": 1.0}, {"Cold": 1.5, "Fire": 0.25})
    assert c.verisium_shortfall([], {"Speed": 1.0})[0] == pytest.approx(0.25)


def test_no_elemental_consumer_no_competition(monkeypatch):
    c = _cond(monkeypatch, ["Skyfall"], "Skyfall", {}, {})
    assert c.verisium_shortfall([], {"Speed": 3.0}) == (0.0, "")


def test_a_flat_chance_to_be_shocked_rolls_on_lightning_hits_only():
    """RESEARCH101 R101-101 (MEDIUM-HIGH): "+X% chance to be Shocked" applies only to hits that can Shock (Lightning); every
    landed hit is the row (MECHD25's headline before: an OVERCOUNT of the downside)."""
    from builder.search import boss_hits

    base = {"enemySkillTime": 1.0, "Life": 4000.0, "AilmentThreshold": 4000.0, "LightningTakenHit": 1000.0}
    ash = boss_hits.self_ailments(["+50% chance to be Shocked"], {**base, "_boss": "Arbiter of Ash"})
    assert ash[2] == 0.0 or boss_hits.type_shares("Arbiter of Ash").get("Lightning", 0.0) > 0
    divinity = boss_hits.self_ailments(["+50% chance to be Shocked"], {**base, "_boss": "Arbiter of Divinity"})
    note = divinity[3][0]
    assert divinity[2] > 0 and "R101-101" in note["basis"] and "Row, every landed hit" in note["basis"]
    assert "+0%" not in note["basis"]


def test_grim_feast_revives_no_minion_above_its_stored_life_cap():
    """The manager 10:33 (MECHD26's lead): Grim Resurrection revives "as many as possible with total maximum Life equal
    to or less than the Life stored", capped by the gem level's grim_remnant_max_health_stored, so a kind whose minion
    has more Life than the cap never revives this way (an OVERCOUNT before at low gem levels / for huge minions)."""
    from builder.search import models

    feast = models.Skill(name=models.GRIM_FEAST, group=3)
    skel = models.Skill(name="Skeletal Warrior", group=1, summon={"limit": 6, "persistent": True})
    big = models.Skill(name="Bone Construct", group=2, summon={"limit": 2, "persistent": True})
    skills, reviving = [feast, skel, big], [skel, big]
    plain = models.grim_feast_revives(skills, 1.0)[0]
    assert plain == models.grim_feast_revives(skills, 1.0, (60000.0, {1: 4000.0, 2: 50000.0}, 35), reviving)[0]
    capped, how = models.grim_feast_revives(skills, 1.0, (10643.0, {1: 4000.0, 2: 50000.0}, 35), reviving)
    assert capped == __import__("pytest").approx(0.35 * 6 / 8) and "Bone Construct (50,000 Life)" in how
    assert models.grim_feast_revives(skills, 1.0, (10643.0, {}, None), reviving)[0] == plain  # (no Life read: as before)


def test_ruzhan_counts_each_distinct_damaging_skill_used_recently():
    """RESEARCH101 R101-97 (MEDIUM): Ruzhan's "for each damaging Skill you've used Recently" counts distinct skills, so
    the build's other pressed damaging skills add to the main one's (each min(1, 4 s x its rate)); each use is the row."""
    from builder.search import models

    head, uses, how = models.ruzhan_recent(2.0, {"Flame Wall": 0.125, "Comet": 1.0})
    assert head == __import__("pytest").approx(1.0 + 0.5 + 1.0) and uses == __import__("pytest").approx(4 * 3.125)
    assert "Flame Wall 0.5" in how and "R101-97" in how
    assert models.ruzhan_recent(0.0, {"Comet": 1.0})[0] == 1.0  # (a minion main: its side skills still count)
    assert models.ruzhan_recent(0.0, {})[0] == 0.0


def test_apocalypse_hailstorm_bolts_land_over_its_area_on_the_boss():
    """MECHD26 (the one rule, as Firestorm's bolts): Hailstorm's 9 bolts land evenly over its 2.0 m area with 0.8 m
    blasts, so a boss of hit radius r takes 9 x ((0.8 + r) / 2.0)^2 of them; no boss: all 9 (the row, as before)."""
    import pytest

    from builder.search import bosses, models

    boss = {"_boss": bosses.DEFAULT}
    r = bosses.hit_radius(boss)[0]
    plain = {m["skill"]: m["value"] for m in models.apocalypse_model(1.0, "t")[0] if m["key"] == "triggerRate"}
    mods, notes = models.apocalypse_model(1.0, "t", boss=boss)
    got = {m["skill"]: m["value"] for m in mods if m["key"] == "triggerRate"}
    land = min(1.0, ((0.8 + r) / 2.0) ** 2)
    assert got["Hailstorm"] == pytest.approx(plain["Hailstorm"] * land) and got["Meteor"] == plain["Meteor"]
    assert "land evenly over its 2.00 m area" in notes[0]["basis"]
    wide = {m["skill"]: m["value"] for m in models.apocalypse_model(1.0, "t", boss=boss, hail=(1.0, 0.8))[0]
            if m["key"] == "triggerRate"}
    assert wide["Hailstorm"] == pytest.approx(plain["Hailstorm"] * min(1.0, (0.8 + r) ** 2))
