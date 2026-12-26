"""COV-B's passive-line models (builder/search/passive_models.py): No Mercy from the build's Hit share, Rhythm of Ice
from the main spell's echoed casts."""

from __future__ import annotations

import pytest

from builder.ledger import model_entry, translate
from builder.search import passive_models as pm
from builder.search.models import UNIT, Inputs, Skill

NO_MERCY = "Deal up to 40% more Damage to Enemies based on their missing Concentration"
WITCHBANE = ["Enemies have Maximum Concentration equal to 30% of their Maximum Life",
             "Break enemy Concentration on Hit equal to 100% of Damage Dealt"]
RHYTHM = "6% increased Cast Speed per Spell Echoed Recently, up to 30%"


@pytest.fixture
def pob_cadence(monkeypatch):
    """"When hit" benefits at the test's own enemySkillTime (0.7 s if none): these tests check their model at a given
    cadence; since MECHC11 the models read bosses.benefit_skill_time (one hit per boss skill use), tested on its own."""
    from builder.search import bosses
    monkeypatch.setattr(bosses, "benefit_skill_time", lambda stats, stand=True: float((stats or {}).get("enemySkillTime") or 0.7))


def test_no_mercy_average_follows_the_hit_share():
    """RESEARCH8's numbers: Hits only x1.329 (82% of 40%, not the old flat 90%); half Hits x1.265; a fifth x1.128."""
    assert pm.no_mercy_more(40, 1.0) == pytest.approx(32.9, abs=0.1)
    assert pm.no_mercy_more(40, 0.5) == pytest.approx(26.5, abs=0.1)
    assert pm.no_mercy_more(40, 0.2) == pytest.approx(12.8, abs=0.1)
    assert pm.no_mercy_more(40, 0.0) == 0.0
    assert pm.no_mercy_more(40, 1.0) < 36.0  # below the retired entry's 90% of the maximum
    assert pm.hit_share({"TotalDPS": 500, "CombinedDPS": 1000}) == 0.5
    assert pm.hit_share({"TotalDPS": 500}) == 0.0


def test_no_mercy_model_needs_witchbane_and_derives_from_the_build():
    inputs = Inputs(flags={"NoMercy"})
    stats = {"TotalDPS": 1000, "CombinedDPS": 2000}
    mods, notes = pm.no_mercy_model(inputs, stats, [NO_MERCY, *WITCHBANE])
    derived = next(m for m in mods if m["kind"] == "Derived")
    assert derived["fn"] == "noMercy" and derived["value"] == round(pm.no_mercy_more(40, 0.5) * UNIT)
    assert derived["args"] == {"maximum": 40.0, "concentration": 30.0, "broken": 100.0}
    lines = [m for m in mods if m["kind"] == "Line"]
    assert lines[0]["per"] == "NoMercyMore" and {"var": "Witchbane"} in lines[0]["when"]
    assert notes[0]["value"] == "26.5%" and notes[0]["confidence"] == "theory"
    mods, notes = pm.no_mercy_model(inputs, stats, [NO_MERCY])  # no Witchbane: no Concentration to miss
    assert mods == [] and notes[0]["value"] == "not counted"
    assert pm.no_mercy_model(Inputs(), stats, [NO_MERCY, *WITCHBANE]) == ([], [])


def test_rhythm_of_ice_counts_the_main_spells_echoes():
    spell = Skill("Frost Bomb", group=1, spell=True)
    cascadable = {"Spell", "Cascadable", "Area"}
    # Spell Echo on the main spell: every use Echoes; 1.25 uses/s reach the 30% cap, 1/s gives 24%
    assert pm.echo_chance(spell, cascadable, {"Spell Echo"}, [])[0] == 1.0
    assert pm.rhythm_speed(6, 30, 1.0, 1.0) == pytest.approx(24.0)
    assert pm.rhythm_speed(6, 30, 2.0, 1.0) == 30.0
    # Zarokh's Refrain: its 5 s cooldown caps the uses: 0.2/s x 4 s x 6% = 4.8%
    assert pm.echo_chance(spell, cascadable, {"Zarokh's Refrain"}, [])[1] == "Zarokh's Refrain"
    assert pm.rhythm_speed(6, 30, 2.0, 1.0, cooldown=5.0) == pytest.approx(4.8)
    # Now and Again's 20% chance without an Echo support: 2 uses/s x 0.2 x 4 s x 6% = 9.6%
    chance, _ = pm.echo_chance(spell, cascadable, set(), ["Cascadable Spells have 20% chance to Echo"])
    assert chance == pytest.approx(0.2) and pm.rhythm_speed(6, 30, 2.0, chance) == pytest.approx(9.6)
    # nothing Echoes: a spell that isn't Cascadable, a triggered one, one cast by a totem, or no Echo source
    assert pm.echo_chance(spell, {"Spell"}, {"Spell Echo"}, [])[0] == 0.0
    assert pm.echo_chance(Skill("Frost Bomb", group=1, spell=True, triggered=True), cascadable, {"Spell Echo"}, [])[0] == 0.0
    # (MECHB35) a triggered Cascadable spell keeps Now and Again's chance (Echo supports still skip it)
    fired = Skill("Frost Bomb", group=1, spell=True, triggered=True)
    assert pm.echo_chance(fired, cascadable, {"Spell Echo"}, ["Cascadable Spells have 20% chance to Echo"])[0] == pytest.approx(0.2)
    assert pm.echo_chance(spell, cascadable, set(), ["Cascadable Spells have 20% chance to Echo"], by_totem=True)[0] == 0.0
    assert pm.echo_chance(spell, cascadable, {"Spell Echo"}, [], by_totem=True)[0] == 0.0
    assert pm.echo_chance(spell, cascadable, set(), [])[0] == 0.0


def test_rhythm_of_ice_model_lines():
    spell = Skill("Frost Bomb", group=1, spell=True)
    inputs = Inputs(flags={"RhythmOfIce"})
    mods, notes = pm.rhythm_model(inputs, {"Speed": 1.0}, [RHYTHM], spell, {"Spell", "Cascadable"}, {"Spell Echo"})
    derived = next(m for m in mods if m["kind"] == "Derived")
    assert derived["fn"] == "rhythmOfIce" and derived["value"] == 24 * UNIT
    assert derived["args"] == {"per": 6.0, "cap": 30.0, "chance": 1.0, "seals": 0.0}
    assert notes[0]["value"] == "24.0%"
    mods, notes = pm.rhythm_model(inputs, {"Speed": 3.0}, [RHYTHM], spell, {"Spell", "Cascadable"}, set())
    assert next(m for m in mods if m["kind"] == "Derived")["value"] == 0 and notes[0]["value"] == "not counted"


def test_the_ledger_routes_both_lines_to_the_models():
    for text, model, flag in ((NO_MERCY, "no_mercy", "flag:NoMercy"), (RHYTHM, "rhythm_of_ice", "flag:RhythmOfIce")):
        entry = model_entry(text)
        assert entry is not None and entry.raw["model"] == model
        assert translate(text)[1] == [flag]  # the old flat entries are retired


def test_slow_magnitude_is_one_model_entry_on_passives_and_uniques_alike():
    """AUDIT6 A6-1: one entry owns the line, PoB's unique range and a rolled value included. MECH95: a model entry (the
    boss-Slow model reads it, models.slow_magnitude_mods); its old Chill-magnitude stand-in counted the Chill twice."""
    for text in ("Debuffs you inflict have (12-30)% increased Slow Magnitude",
                 "Debuffs you inflict have 22% increased Slow Magnitude"):
        entry = model_entry(text)
        assert entry is not None and entry.id == "passives-slow-magnitude-chill"
        assert entry.raw["model"] == "slow_magnitude"
        assert translate(text) is None


def test_engine_applies_the_derived_values(tmp_path):
    """On a real build (Stormweaver Spark, all Hits), No Mercy's derived more Damage and Rhythm of Ice's cast speed reach
    PoB's numbers through the bridge (DERIVED.noMercy / DERIVED.rhythmOfIce), with their conditions on."""
    import faulthandler

    from builder.data import GameData
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    try:
        engine = PobEngine()
        payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
        skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
        search = Search(engine, None, payload, skeleton.as_dict(), 0)
        search.setup(quests=False)
        build = search.build
        fields = ["CombinedDPS", "TotalDPS", "Speed"]
        base = list(search.assumptions.mods)
        before = build.call("setAssumptions", mods=base, fields=fields)["stats"]
        share = pm.hit_share(before)
        assert share > 0.9
        conditions = [{"kind": "Condition", "name": n} for n in ("NoMercy", "Witchbane", "RhythmOfIce")]
        mercy, _ = pm.no_mercy_model(Inputs(flags={"NoMercy"}), before, [NO_MERCY, *WITCHBANE])
        spell = Skill("Spark", group=1, spell=True)
        rhythm, _ = pm.rhythm_model(Inputs(flags={"RhythmOfIce"}), before, [RHYTHM], spell, {"Spell", "Cascadable"},
                                    {"Spell Echo"})
        after = build.call("setAssumptions", mods=base + conditions + mercy, fields=fields)["stats"]
        more = pm.no_mercy_more(40, share)
        assert after["CombinedDPS"] / before["CombinedDPS"] == pytest.approx(1 + more / 100, rel=0.01)
        faster = build.call("setAssumptions", mods=base + conditions + rhythm, fields=fields)["stats"]
        assert faster["Speed"] > before["Speed"] * 1.05
        build.call("setAssumptions", mods=base, fields=fields)
    finally:
        if enabled:
            faulthandler.enable()


def test_emboldening_casts_and_enhancing_attacks_read_the_counts():
    emboldening = "12% increased Attack Damage for each different Non-Instant Spell you've used in the past 8 seconds"
    enhancing = "12% increased Spell Damage for each different Non-Instant Attack you've used in the past 8 seconds"
    assert translate(emboldening)[1] == ["flag:EmboldeningCasts"] and model_entry(enhancing).raw["model"] == "different_skills"
    mods, notes = pm.different_skills_model(Inputs(flags={"EmboldeningCasts", "EnhancingAttacks"}), [emboldening, enhancing])
    assert [(m["line"], m["scale"], m["per"]) for m in mods] == [
        ("1% increased Attack Damage", 12.0 / UNIT, "DifferentNonInstantSpells8s"),  # (RAMP5: the count comes x UNIT)
        ("1% increased Spell Damage", 12.0 / UNIT, "DifferentNonInstantAttacks8s")]
    assert [n["value"] for n in notes] == ["12% x the count"] * 2  # (MECHB4's count is on main: no "0 until" label)
    assert all("until" not in n["basis"] for n in notes)
    assert pm.different_skills_model(Inputs(), [emboldening]) == ([], [])


@pytest.mark.usefixtures("pob_cadence")
def test_rhythm_of_ice_counts_comet_and_skyfall_quality_and_tuls_avalanche():
    """A9-3 (COVB5): Comet's and Skyfall's own quality gives 0.5% chance to Echo per quality (GrantedEffectQualityStats),
    summed with Now and Again; Tul's Avalanche makes one Echo per Seal, a Seal every 2 Blocks of the boss's hits."""
    cascadable = {"Spell", "Cascadable", "Area"}
    comet = Skill("Comet", group=1, spell=True)
    assert pm.echo_chance(comet, cascadable, set(), [], quality=20)[0] == pytest.approx(0.10)
    assert pm.echo_chance(comet, cascadable, set(), ["Cascadable Spells have 20% chance to Echo"], quality=20)[0] \
        == pytest.approx(0.30)
    assert pm.echo_chance(Skill("Skyfall", group=1, spell=True), cascadable, set(), [], quality=10)[0] == pytest.approx(0.05)
    assert pm.echo_chance(Skill("Frost Bomb", group=1, spell=True), cascadable, set(), [], quality=20)[0] == 0.0
    # 1.5 casts/s at 10%: 0.15 Spells Echoed a second, 0.6 in 4 s x 6% = 3.6%
    assert pm.rhythm_speed(6, 30, 1.5, 0.10) == pytest.approx(3.6)
    # Tul's Avalanche: boss hit every 0.7 s, none evaded, 35% blocked: 0.5 Blocks/s, 0.25 Seals/s
    stats = {"enemySkillTime": 0.7, "EvadeChance": 0, "EffectiveBlockChance": 35, "Speed": 2.0}
    spell = Skill("Frost Bomb", group=1, spell=True)
    seals = pm.seal_rate(spell, cascadable, {"Tul's Avalanche"}, stats)
    assert seals == pytest.approx(0.25)
    assert pm.seal_rate(spell, cascadable, set(), stats) == 0.0
    assert pm.seal_rate(spell, cascadable, {"Tul's Avalanche"}, {**stats, "Cooldown": 2.0}) == 0.0  # can't support it
    assert pm.seal_rate(spell, cascadable, {"Tul's Avalanche"}, stats, by_totem=True) == 0.0
    # 2 casts/s, 0.25 Seals/s: 1 Spell Echoed in 4 s, 6%; with a 10% chance: 0.2 + 0.9 x 0.25 = 0.425/s, 10.2%
    assert pm.rhythm_speed(6, 30, 2.0, 0.0, seals=seals) == pytest.approx(6.0)
    assert pm.rhythm_speed(6, 30, 2.0, 0.1, seals=seals) == pytest.approx(10.2)
    assert pm.echoed_per_second(0.1, 0.0, 0.25) == pytest.approx(0.1)  # never more Echoes than uses
    mods, notes = pm.rhythm_model(Inputs(flags={"RhythmOfIce"}), stats, [RHYTHM], spell, cascadable, {"Tul's Avalanche"})
    derived = next(m for m in mods if m["kind"] == "Derived")
    assert derived["args"]["seals"] == pytest.approx(0.25) and derived["value"] == round(6.0 * UNIT)
    assert "Tul's Avalanche" in notes[0]["basis"]
    # A13-4: no Seals from Tul's Avalanche on a spell that already gains Seals (a Seal-family support, or HasSeals)
    families = {"Unleash": {"Seal"}, "Tul's Avalanche": {"SpellEcho", "Seal"}, "Controlled Destruction": set()}.get
    assert pm.seal_rate(spell, cascadable, {"Tul's Avalanche", "Controlled Destruction"}, stats,
                        families=families) == pytest.approx(0.25)
    assert pm.seal_rate(spell, cascadable, {"Tul's Avalanche", "Unleash"}, stats, families=families) == 0.0
    assert pm.seal_rate(spell, cascadable | {"HasSeals"}, {"Tul's Avalanche"}, stats, families=families) == 0.0
    mods, notes = pm.rhythm_model(Inputs(flags={"RhythmOfIce"}), stats, [RHYTHM], spell, cascadable,
                                  {"Tul's Avalanche", "Unleash"}, families=families)
    derived = next(m for m in mods if m["kind"] == "Derived")
    assert derived["args"]["seals"] == 0.0 and derived["value"] == 0
    assert "already gains Seals from Unleash" in notes[0]["basis"]


def test_arcane_surge_on_crit_tree_lines_drop_pobs_parse():
    """MECHC3 / COVB5: PoB turns "N% chance to Gain Arcane Surge when you deal a Critical Hit" into Arcane Surge held
    whenever you've crit recently. A `pob_wrong` entry with nothing in its place has the bridge drop the node's parsed
    modifier (the Arcane Surge uptime model rates the line); its tree nodes are the 5% smalls and Aspiring Genius."""
    from builder.data import GameData
    try:
        data = GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    found = pm.wrong_tree_lines(data.tree["nodes"])
    surge = [f for f in found if f["entry"] == "passives-wrong-arcane-surge-on-crit"]
    assert {f["id"] for f in surge} >= {2244, 54067, 27388}
    assert all(f["lines"] == [] and "Arcane Surge" in f["drop"] for f in surge)
    from builder.ledger import wrong
    # item text: switched off with no replacement since COV7 (ledger.items.corrected_item writes it {disabled})
    assert wrong("10% chance to Gain Arcane Surge when you deal a Critical Hit")[1] is None


def test_engine_drops_the_arcane_surge_on_crit_parse(tmp_path):
    """With Aspiring Genius allocated and Crit Recently on, PoB's Arcane Surge comes only from the uptime box: turning
    the box on still raises cast speed (PoB's own parse would have held it on already)."""
    import faulthandler

    from builder.data import GameData
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    try:
        engine = PobEngine()
        payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
        skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
        search = Search(engine, None, payload, skeleton.as_dict(), 0)
        search.setup(quests=False)
        build = search.build
        assert any(c.get("drop") and c["id"] == 27388 for c in search.ctx.passive_corrections)
        assert engine.call("parseLines", lines=["10% chance to Gain Arcane Surge when you deal a Critical Hit"]
                           )["results"][0]["supported"]  # PoB parses it: without the drop it would count
        build.allocate(add=[27388])
        assert any(n["id"] == 27388 for n in build.call("allocatedNodes")["nodes"])
        build.set_config({"conditionCritRecently": True, "buffArcaneSurge": False})
        off = build.call("stats", fields=["Speed"])["Speed"]
        build.set_config({"buffArcaneSurge": True})
        on = build.call("stats", fields=["Speed"])["Speed"]
        assert on > off * 1.03
    finally:
        if enabled:
            faulthandler.enable()


REINVIGORATION = "Regenerate 1% of maximum Life per Second if you've used a Life Flask in the past 10 seconds"
ARCANE_MIXTURES = "10% increased Cast Speed if you've used a Mana Flask Recently"


def test_flask_used_lines_follow_the_builds_flask_uses():
    """COVB7 (MECHC3's find): PoB turns these on whenever the flask's effect is counted; here they count for the share
    of the fight a flask was used within the window (10 s, or Recently: 4 s), from flasks.uses_per_second."""
    assert pm.flask_used_share(0.05, 10.0) == pytest.approx(0.5)
    assert pm.flask_used_share(0.5, 4.0) == 1.0
    assert pm.flask_used_share(0.0, 10.0) == 0.0
    mods, notes = pm.flask_used_model([REINVIGORATION, ARCANE_MIXTURES],
                                      {"Life": (0.05, "x"), "Mana": (0.125, "y")})
    assert [(m["line"], m["scale"]) for m in mods] == [("Regenerate 1% of maximum Life per second", 0.5),
                                                      ("1% increased Cast Speed", 5.0)]
    assert "50%" in notes[0]["value"] and "without it 0" in notes[0]["play"]
    # Reverie (Cannot use Life Flasks): no uses, nothing counted, with the note saying why
    mods, notes = pm.flask_used_model([REINVIGORATION], {"Life": (0.0, "Life Flasks can't be used (Cannot use Life Flasks)")})
    assert mods == [] and "Cannot use Life Flasks" in notes[0]["basis"]
    assert pm.flask_used_model(["Regenerate 1% of maximum Life per second"], {}) == ([], [])


def test_flask_used_tree_lines_drop_pobs_parse():
    from builder.data import GameData
    try:
        data = GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    found = pm.wrong_tree_lines(data.tree["nodes"])
    life = {f["id"] for f in found if f["entry"] == "passives-wrong-life-flask-used-10s"}
    mana = {f["id"] for f in found if f["entry"] == "passives-wrong-mana-flask-used-recently"}
    assert 35809 in life
    # (MISSING13, U255) Arcane Mixtures says "Recently" on the old tree and "in the past 8 seconds" on the live one, which PoB doesn't
    # parse: nothing to drop there, and flask_used_model counts the line at its own window
    arcane = next(n["stats"] for n in data.tree["nodes"] if n["id"] == 46972)
    if any("Recently" in s for s in arcane):
        assert 46972 in mana
    else:
        mods, _ = pm.flask_used_model(arcane, {"Mana": (0.05, "x")})
        assert [(m["line"], m["scale"]) for m in mods] == [("1% increased Cast Speed", pytest.approx(10 * 0.05 * 8))]
    assert all(f["lines"] == [] for f in found if f["entry"].startswith("passives-wrong-") and "flask" in f["entry"])
    from builder.ledger import wrong
    # (on an item it's switched off too since COV11, item_off: flask_used_model reads item lines as well)
    assert wrong("Regenerate 1.5% of maximum Life per Second if you've used a Life Flask in the past 10 seconds")[1] is None


def test_engine_flask_used_lines_drop_and_rate(tmp_path):
    """Reinvigoration allocated: the bridge drops PoB's UsingLifeFlask parse from node 35809, and the model reads the
    tree line from sourceLines and rates it from the build's flasks (none equipped here: 0, with the note)."""
    import faulthandler

    from builder.data import GameData
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    try:
        engine = PobEngine()
        payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
        skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
        search = Search(engine, None, payload, skeleton.as_dict(), 0)
        search.setup(quests=False)
        build = search.build
        assert any(c.get("drop") and c["id"] == 35809 for c in search.ctx.passive_corrections)
        build.allocate(add=[35809])
        texts = [e["text"] for e in build.call("sourceLines")["lines"]]
        assert REINVIGORATION in texts or any(t.lower() == REINVIGORATION.lower() for t in texts)
        uses = pm.flask_uses(build)
        assert set(uses) == {"Life", "Mana"}
        mods, notes = pm.build_models(build, Inputs(), texts, [], None, {})
        flask = [n for n in notes if "Life Flask" in n["label"]]
        assert flask and (mods == [] or uses["Life"][0] > 0)
    finally:
        if enabled:
            faulthandler.enable()


HUNTER = ["50% increased Damage against Demons", "50% increased Duration of Ailments on Beasts",
          "50% increased Critical Hit Chance against Humanoids", "50% increased Immobilisation buildup against Constructs"]


def test_monster_category_lines_read_the_boss_one_category():
    """RESEARCH23 #138: one Monster Category per boss. Against the Arbiter of Ash (Demon) the Hunter's damage counts and
    its crit chance against Humanoids doesn't (never both); the King in the Mists splits 43% Humanoid / 57% Demon."""
    from builder.ledger import model_entry, translate
    for text in HUNTER + ["10% increased Damage against Demons", "30% increased damage against Undead Enemies"]:
        assert translate(text)[1] == ["flag:MonsterCategoryLines"] and model_entry(text).raw["model"] == "monster_category"
    inputs = Inputs(flags={pm.CATEGORY})
    mods, notes = pm.monster_category_model(inputs, HUNTER + ["10% increased Damage against Demons"], "Arbiter of Ash")
    assert [(m["line"], m["scale"]) for m in mods] == [("1% increased Damage", 60.0)]
    assert len(notes) == 4 and sum("off" in n["basis"] for n in notes) == 3
    mods, _ = pm.monster_category_model(inputs, HUNTER, "The King in the Mists")
    assert sorted((m["line"], m["scale"]) for m in mods) == [("1% increased Critical Hit Chance", 21.5),
                                                            ("1% increased Damage", 28.5)]
    mods, _ = pm.monster_category_model(inputs, ["30% increased damage against Undead Enemies"], "Olroth, Origin of the Fall")
    assert mods[0]["scale"] == 30.0
    mods, notes = pm.monster_category_model(inputs, HUNTER, "No Such Boss")
    assert mods == [] and notes[0]["confidence"] == "UNVERIFIED"
    assert pm.monster_category_model(Inputs(), HUNTER, "Arbiter of Ash") == ([], [])
    for name in ("Arbiter of Ash", "Xesht, We That Are One", "The Raven Trickster"):
        shares, _ = pm.boss_categories(name)
        assert sum(shares.values()) == pytest.approx(1.0) and not {"Demon", "Humanoid"} <= set(shares)


def test_flask_uses_read_the_requests_boss_through_charges_of(monkeypatch):
    """MECHC11 (MECHC9's note): flask_uses builds its charge gain with Charges.of(build), so the request's boss preset's
    add kills (half a flask charge per add, flasks.kill_charges) reach the tree's "if you've used a Flask" lines; before,
    Charges.from_bridge read none."""
    from types import SimpleNamespace

    from builder.search import flasks

    seen = []
    monkeypatch.setattr(flasks.Charges, "of", classmethod(lambda cls, build: seen.append(build) or "gain"))
    monkeypatch.setattr(flasks, "uses_per_second", lambda info, gain, raw, pool: (1.0 if gain == "gain" else 0.0, pool))
    flask = SimpleNamespace(raw="flask")
    build = SimpleNamespace(equipped={slot: flask for slot in flasks.FLASK_SLOTS},
                            call=lambda what, **_: {"results": [{}]})
    uses = pm.flask_uses(build)
    assert seen == [build] and all(u[0] == 1.0 for u in uses.values())
