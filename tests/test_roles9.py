"""ROLES9 (RESEARCH129 applied to the charm advice): the missing charge sources, flask-only lines never offered, damage
charms only when their trigger fires in the fight, and Slowing Potency in the Slow weakness. Pure: stand-in builds."""
from types import SimpleNamespace

import pytest

from tests.test_roles8 import _gain, sources  # noqa: F401 (the fixture)


def _tried(rows):
    return {r["source"]: r for r in rows if "with" in r}


def test_own_suffix_is_tried_on_each_worn_non_unique_charm_and_restored(sources):  # noqa: F811
    """RESEARCH129 (3): a charm's own "Gains 0.15 / 0.2 / 0.25 Charges per Second" (FlaskFillChargesPerMinute1-3) is
    tried on the worn charms at the top tier; a unique charm can't take it; the build restored."""
    make, charm_feed = sources
    search = make({})
    search.build.equipped["Charm 2"] = SimpleNamespace(name="Valako's Roar", raw="Rarity: UNIQUE\nValako's Roar",
                                                       base="Topaz Charm", price=0.0, confidence=None, unique=True)
    put = []
    real = search.gear.put
    search.gear.put = lambda slot, option: (put.append((slot, option.raw)), real(slot, option))
    rows = charm_feed.charge_source_round(search, deadline=1e18)
    own = next(r for r in rows if r.get("kind") == "own")
    assert own["range"] == (0.15, 0.25) and own["value"] == "0.25"
    assert put == [("Charm 1", "Gains 0.25 Charges per Second")]  # (the unique charm left alone)
    assert search.build.equipped["Charm 1"].raw == ""  # (restored)
    assert any("at the top tier (its range 0.15-0.25 a second" in n for n in charm_feed.source_notes(rows))


def test_a_charm_with_its_own_charge_suffix_gets_none_added(sources):  # noqa: F811
    make, charm_feed = sources
    build = make({}).build
    build.equipped["Charm 1"].raw = "Rarity: MAGIC\nRuby Charm of the Foliage\nGains 0.15 Charges per Second"
    build.equipped["Charm 2"].raw = "Rarity: NORMAL\nTopaz Charm"
    copies = charm_feed.own_suffix_copies(build, ["Charm 1", "Charm 2"], "Gains 0.25 Charges per Second")
    assert [(s, o.raw) for s, o in copies] == [("Charm 2", "Rarity: MAGIC\nTopaz Charm\nGains 0.25 Charges per Second")]


def test_a_wrapped_item_option_is_copied_as_an_item_option():
    """POE2T33706: a charm held in a wrapper that forwards to an ItemOption (copy.copy failed on it)."""
    from builder.search import charm_feed
    from builder.search.context import ItemOption

    base = ItemOption(name="Ruby Charm", base="Ruby Charm", type="Charm", sub_type=None, raw="Rarity: NORMAL\nRuby Charm",
                      unique=False, price=0.0, confidence="owned", level=1)

    class Wrap:
        def __init__(self, b):
            self._b = b

        def __getattr__(self, name):
            return getattr(object.__getattribute__(self, "_b"), name)

    build = SimpleNamespace(equipped={"Charm 1": Wrap(base)})
    (slot, twin), = charm_feed.own_suffix_copies(build, ["Charm 1"], "Gains 0.25 Charges per Second")
    assert isinstance(twin, ItemOption) and twin.raw.endswith("\nGains 0.25 Charges per Second") and twin.name == "Ruby Charm"


def test_kill_only_sources_read_zero_in_a_fight_without_adds(sources):  # noqa: F811
    """RESEARCH129 (1)/(3): the 21-35% on-kill suffix and Bounty give charges only on kills: not tried in a fight
    with no adds, said why; with adds the suffix is tried, ranked by its own charges at the fight's kills."""
    make, charm_feed = sources
    rows = charm_feed.charge_source_round(make({}), deadline=1e18)
    assert not any(r.get("kind") == "own_kill" for r in rows)
    # (ROLES10: Bounty, the 1.0 support; Charm Bounty can't be had, context.GONE_GEMS)
    assert any("Bounty support" in r["source"] and "nothing else to kill: 0 here" in r["why"] for r in rows)


def test_kill_sources_are_tried_when_the_fight_has_kills(sources, monkeypatch):  # noqa: F811
    from builder.search import flasks

    make, charm_feed = sources
    monkeypatch.setattr(flasks.Charges, "of", classmethod(
        lambda cls, build: SimpleNamespace(charm=0.0, charm_limit=2, add_kills=0.4)))
    rows = charm_feed.charge_source_round(make({}), deadline=1e18)
    kill = next(r for r in rows if r.get("kind") == "own_kill")
    assert kill["range"] == (21.0, 35.0)
    # (ROLES10: with kills Bounty is tried in the main skill; this stand-in has no main group: said why)
    assert any("Bounty support" in r["source"] and "no main skill group" in r["why"] for r in rows)


def test_scalers_need_charges_to_multiply(sources):  # noqa: F811
    """RESEARCH129 (3): 'increased Charm Charges gained' multiplies the charges gained: with none made it is tried on the
    source that gave the most (here Elevore's 1/s), never alone at 0."""
    make, charm_feed = sources
    elevore = SimpleNamespace(name="Elevore", raw="Charms gain 1 charge per Second", base="Hunter Hood", price=1.0,
                              confidence=None)
    search = make({"Helmet": [elevore]})
    rows = charm_feed.charge_source_round(search, deadline=1e18)
    scale = [r for r in rows if r.get("kind") == "scale"]
    # the belt is required (Bijouborne): only the jewel scaler is tried, on Elevore's charges
    assert [r["source"] for r in scale] == ["a jewel's 'increased Charm Charges gained' (JewelCharmChargesGained) "
                                            "(with Elevore)"]
    assert scale[0]["with"]["charges"] == pytest.approx(1.0) and scale[0]["value"] == "12%"
    assert not hasattr(search.build, charm_feed.CHARM_GAIN_TRIAL)
    alone = charm_feed.charge_source_round(make({}), deadline=1e18)
    # (no item source; the line sources are tried, so the best line carries the scaler)
    assert all("(with " in r["source"] for r in alone if r.get("kind") == "scale")


def test_flask_only_lines_are_never_charm_sources():
    """RESEARCH129 (3), MEDIUM (PoB + poe2db agree; UNVERIFIED in game): the flask-only lines never count as a charm
    charge source in the offer's item reading."""
    from builder.search import charm_feed

    for line in ("Flasks gain 0.5 charges per Second", "Flasks gain a Charge every 3 seconds",
                 "Gain a Flask Charge when you deal a Critical Hit", "30% increased Flask Charges gained"):
        assert charm_feed.item_charges(line) == 0.0 and charm_feed.FLASK_ONLY_LINES.search(line)
    assert charm_feed.item_charges("Charms gain 0.5 charges per Second") == 0.5
    assert any("Zerphi" in name and where == "Belt" and high == 0.5 for name, where, _, high in charm_feed.LINE_SOURCES)


def test_flask_only_generation_never_reaches_a_charm():
    """flasks.charges_per_second: a charm's charges read gain.charm (CharmChargesGenerated), never gain.flask or
    flask_on_crit (FlaskChargesGenerated / FlaskChargeOnCritChance)."""
    from builder.search import flasks

    gain = flasks.Charges(flask=5.0, flask_on_crit=100.0, crit_rate=3.0, flask_gain_inc=200.0)
    assert flasks.charges_per_second({"kind": "Charm"}, gain, None) == 0.0
    assert flasks.charges_per_second({"kind": "Flask"}, gain, "Life") > 0.0


def test_charges_of_adds_the_gain_trial_only_while_set():
    import inspect

    from builder.search import flasks

    src = inspect.getsource(flasks.Charges.of)
    assert 'getattr(build, "charm_gain_trial", 0.0)' in src and "charm_gain_inc=gain.charm_gain_inc + float(scale)" in src


def _dps_search(sources, monkeypatch, mapping=False):
    from builder.search import flasks, packs

    make, charm_feed = sources
    gold = SimpleNamespace(name="Rite of Passage", raw="Rarity: UNIQUE\nRite of Passage\nGolden Charm\nUsed when you "
                           "kill a Rare or Unique enemy", base="Golden Charm", price=0.0, confidence=None)
    ruby = SimpleNamespace(name="Ngamahu's Chosen", raw="Ruby Charm\nUsed when you take Fire damage from a Hit",
                           base="Ruby Charm", price=0.0, confidence=None)
    curse = SimpleNamespace(name="Cleansing Charm", raw="Cleansing Charm\nUsed when you become Cursed",
                            base="Cleansing Charm", price=0.0, confidence=None)
    search = make({"Charm 1": [gold, ruby, curse], "Charm 2": [gold, ruby, curse]})
    search.build.call = lambda name, **kw: (_gain({k: 100 for k in ("Ignite", "Freeze", "Shock", "Bleed", "Poison",
                                                                     "Chill")}, stun=(100.0, 1e9))
                                            if name == "chargeGain" else {"FullDPS": 500.0} if name == "stats" else {})
    search.ctx.request.dps_gate = 1000.0
    monkeypatch.setattr(flasks, "uses_per_second",
                        lambda info, gain, raw, pool: (0.0 if "cursed" in raw.lower() or "kill" in raw.lower() else 0.01, ""))
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: mapping)
    search.gear.deltas = lambda slot, raws: [(11.0 if "Golden" in r or "Fire" in r else 10.0, {}) for r in raws]
    settle = search.gear.settle

    def settle_gain():  # (the full try: the Ruby's Rage raises the score)
        settle()
        if any(o is not None and o.name == "Ngamahu's Chosen" for o in search.build.equipped.values()):
            search.build.score += 1.0
    search.gear.settle = settle_gain
    return search, charm_feed


def test_a_dps_charm_flat_on_the_full_try_is_not_offered(sources, monkeypatch):  # noqa: F811
    """POE2T33707: the what-if had a charm higher, the full try read +0.0%: not offered for the DPS weakness."""
    search, charm_feed = _dps_search(sources, monkeypatch)
    search.gear.settle = lambda: None  # (no score change on the full try)
    rows = charm_feed.weakness_round(search, deadline=1e18)
    assert rows[0]["weakness"] == "DPS" and not rows[0].get("charm")
    assert "when tried on the full build (Ngamahu's Chosen: +0.0%" in rows[0]["why"]
    assert "Rite of Passage: a Golden Charm fires only" in rows[0]["why"]


def test_dps_weakness_never_offers_a_golden_charm_against_a_lone_boss(sources, monkeypatch):  # noqa: F811
    """RESEARCH129 (5): Rite of Passage fires only on a Rare / Unique kill: on a lone boss, at its death. The DPS row
    offers only a charm whose trigger fires in the fight (the Ruby on the boss's Fire hits), never Cleansing (no curse)."""
    search, charm_feed = _dps_search(sources, monkeypatch)
    rows = charm_feed.weakness_round(search, deadline=1e18)
    assert rows[0]["weakness"] == "DPS" and rows[0]["charm"] == "Ngamahu's Chosen"
    kept, unfired = charm_feed.fires_in_fight(search, search.gear.candidates("Charm 1"))
    assert [o.name for o in kept] == ["Ngamahu's Chosen"] and set(unfired) == {"Rite of Passage", "Cleansing Charm"}
    why = charm_feed.unfired_why(unfired)
    assert "Rite of Passage: a Golden Charm fires only when you kill a Rare or Unique" in why
    assert "1 charm(s) whose trigger never fires" in why


def test_a_mapping_request_keeps_the_golden_charm(sources, monkeypatch):  # noqa: F811
    search, charm_feed = _dps_search(sources, monkeypatch, mapping=True)
    kept, _ = charm_feed.fires_in_fight(search, search.gear.candidates("Charm 1"))
    assert "Rite of Passage" in [o.name for o in kept]


def test_slowing_potency_shrinks_the_slow_weakness():
    """Row 4: Chill is a Slow (KeywordPopups); "N% reduced Slowing Potency of Debuffs on You" scales the Slow weakness,
    "Your speed is unaffected by Slows" removes it."""
    from builder.search import charm_feed

    class B:
        def __init__(self, lines):
            self.lines = lines

        def call(self, name, **kw):
            if name == "chargeGain":
                return _gain({"Chill": 20})
            if name == "sourceLines":
                return {"lines": [{"text": t} for t in self.lines]}
            return {}

    slow = lambda lines: next(w for w in charm_feed.build_weaknesses(B(lines), SimpleNamespace())  # noqa: E731
                              if w["weakness"] == "Slow")
    assert slow([])["weight"] == pytest.approx(0.8)
    got = slow(["50% reduced Slowing Potency of Debuffs on You", "10% reduced Slowing Potency of Debuffs on You"])
    assert got["weight"] == pytest.approx(0.8 * 0.4) and "-60%" in got["how"]
    assert slow(["Your speed is unaffected by Slows"])["weight"] == 0.0
    assert slow(["Your speed is Unaffected by Slows while Sprinting"])["weight"] == pytest.approx(0.8)
