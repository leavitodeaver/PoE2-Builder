"""RECHECK5B (11 Dec 2026): the 1.0 re-check fixes (files 27312575)."""
import pytest

from builder.search import models


def test_rakiatas_flow_under_1_0_inverts_only_at_the_empowered_share(monkeypatch):
    """1.0's SupportRakiatasFlowPlayer: empowered_skills_treat_enemy_resistances_as_negated..._chance 100. PoB's 0.5 data
    gives the old every-hit stat: it comes off, the Empowered share goes on (main skill only); 0.5 unchanged."""
    from builder.search import conditions

    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = conditions.rakiata_empowered_mods(100.0, 0.0, 0.0, "no Empowering skill", "Ice Nova")
    assert [(m["name"], m["value"]) for m in mods] == [("HitsInvertEleResChance", pytest.approx(-1.0))]
    assert mods[0] == models.raw_mod("HitsInvertEleResChance", "CHANCE", -1.0, skill="Ice Nova")
    assert notes[0]["value"] == "0% of Ice Nova's hits" and "Empowered" in notes[0]["basis"]
    assert conditions.rakiata_empowered_mods(100.0, 0.0, 0.25, "x", "Ice Nova")[0][0]["value"] == pytest.approx(-0.75)
    assert conditions.rakiata_empowered_mods(100.0, 0.0, 1.0, "x", "Ice Nova")[0] == []  # (all Empowered: PoB's own)
    # (a 1.0 PoB data regen: the new stat, which PoB doesn't map: the share goes on)
    assert conditions.rakiata_empowered_mods(0.0, 100.0, 0.4, "x", "Ice Nova")[0][0]["value"] == pytest.approx(0.4)
    assert conditions.rakiata_empowered_mods(0.0, 0.0, 0.4, "x", "Ice Nova") == ([], [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert conditions.rakiata_empowered_mods(100.0, 0.0, 0.0, "x", "Ice Nova") == ([], [])


def test_rakiatas_flow_is_hooked_before_the_curse_notes_read_the_chance():
    """The Assumptions hook reads both stat ids and sets build.inverted_main before the curse notes' R90-5 row."""
    import inspect

    from builder.search import assumptions

    src = inspect.getsource(assumptions.Assumptions.models)
    hook = src.index("conditions_mod.rakiata_empowered_mods(")
    assert src.index("conditions_mod.RAKIATA_10_STAT") < hook < src.index("conditions_mod.invert_row(")
    assert "boosted_share(" in src[src.index("conditions_mod.RAKIATA_10_STAT"):hook]


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_pob_with_no_empowered_use_scores_rakiatas_flow_as_no_inversion(engine, monkeypatch):
    """Real PoB: Ice Nova + Rakiata's Flow against a 30% Cold resistance. With the 1.0 correction at share 0 it scores as
    Ice Nova without the support's inversion (the support's other stats: none but its cost); at share 1 every hit inverts.
    (MECHR61, 22 Dec 2026: the "every hit inverted" side was PoB's own reading of the 0.5 stat; the 1.0 gem data carries
    only the new stat, which PoB maps to nothing, so PoB alone inverts no hit, and our correction at share 1 does. Both
    data sets are held to what PoB does by itself.)"""
    from builder.search import conditions

    monkeypatch.delenv("POE2_RULES", raising=False)

    def fresh(gems):  # (one group per build: setGroup adds a group, it doesn't replace the last one)
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("setConfig", vars={"enemyColdResist": 30}, fields=[])
        engine.call("setGroup", gems=gems, main=True, fullDPS=True, fields=[])

    def dps(mods):
        engine.call("setAssumptions", mods=mods, fields=[])
        return models.number(engine.call("stats", fields=["TotalDPS"]).get("TotalDPS"))

    try:
        nova = {"name": "Ice Nova", "level": 20, "quality": 0}
        fresh([nova])
        plain = dps([])
        fresh([nova, {"name": "Rakiata's Flow", "level": 1, "quality": 0}])
        row = next(s for s in engine.call("activeSkills", supportStats=[conditions.INVERT_STAT,
                                                                         conditions.RAKIATA_10_STAT])["skills"]
                   if s["name"] == "Ice Nova")
        old = models.number(row["supportStats"].get(conditions.INVERT_STAT))
        new = models.number(row["supportStats"].get(conditions.RAKIATA_10_STAT))
        alone = dps([])
        full = dps(conditions.rakiata_empowered_mods(old, new, 1.0, "x", "Ice Nova")[0])
        none = dps(conditions.rakiata_empowered_mods(old, new, 0.0, "x", "Ice Nova")[0])
        half = dps(conditions.rakiata_empowered_mods(old, new, 0.5, "x", "Ice Nova")[0])
        print("PROBE rakiata", {"old": old, "new": new, "plain": plain, "alone": alone, "full": full, "none": none, "half": half})
        assert old == 100 or new == 100
        assert alone == pytest.approx(full if old == 100 else plain, rel=1e-3)  # (0.5's data: every hit; 1.0's: none)
        assert full > plain * 1.5  # (30% resistance inverted: x1.3 / x0.7)
        assert none == pytest.approx(plain, rel=1e-3)
        assert half == pytest.approx((none + full) / 2, rel=1e-3)
    finally:
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("setConfig", vars={"enemyColdResist": 0}, fields=[])
        engine.call("newBuild")


def test_pob_reports_the_curse_slots_dominate_checks(engine):
    """AUDIT80 A80-18: new_nodes' Dominate reads bridge.cursesInflicted's slotNames / slotsUsed / curseLimit; with one
    hand-cast curse on real PoB the boss's one slot is full (PoB's default limit 1)."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    try:
        engine.call("setGroup", gems=[{"name": "Despair", "level": 20, "quality": 0}], main=False, fullDPS=False,
                    fields=[])
        slots = engine.call("cursesInflicted") or {}
        print("PROBE curse slots", slots)
        assert models.number(slots.get("curseLimit")) == 1
        assert models.number(slots.get("slotsUsed")) >= 1
        assert "Despair" in ([str(n) for n in slots.get("slotNames") or []]
                             or [str(c.get("name")) for c in slots.get("curses") or []])
    finally:
        engine.call("newBuild")
