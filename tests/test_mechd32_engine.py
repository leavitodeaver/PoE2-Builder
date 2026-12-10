"""MECHD32 (10 Dec) in real PoB: Escalating Mayhem and the Hazard shred read the build's Hazards through NEWS1's shared
reader (models.hazard_sources): a side Spearfield beside a Boneshatter main counts (the old HAZARD_SKILLS reader took
only a Hazard main or a triggered Hazard skill: 0 here)."""
import pytest

from builder.search import models

LINES = ["10% increased Damage for each Hazard triggered Recently, up to 50%",
         "Enemies affected by your Hazards Recently have 25% reduced Armour"]


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_a_side_hazard_skill_feeds_mayhem_and_the_shred(engine):
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("addSkillGroup", text="Spearfield 20/0 1")
    real = build.call

    def with_lines(op, *args, **kwargs):
        got = real(op, *args, **kwargs)
        if op == "sourceLines":
            got = {**got, "lines": list(got["lines"]) + [{"text": t, "source": "tree:hazards3"} for t in LINES]}
        return got

    build.call = with_lines
    try:
        search.settle()
        search.settle()
        notes = {str(n.get("label")): n for n in search.assumptions.active or []}
        mayhem = notes.get("Escalating Mayhem: hazards set off recently")
        shred = next((n for k, n in notes.items() if k.startswith("Enemies affected by your Hazards Recently")), None)
        assert mayhem is not None and shred is not None  # (the settle's models pass reads both through the shared rows)
        unpressed = models.hazard_sources(build, None, {}, texts=LINES)
        assert [(r["name"], r["main"], r["placed"]) for r in unpressed] == [("Spearfield", False, 0.0)]
        assert mayhem["value"] == 0  # (a side Hazard skill the search presses 0 times sets nothing off: 0, said)
        # the search's press round picks a side skill's rate (models.press_choices): Spearfield every 2 s
        setattr(build.objective, models.PRESS_CHOICES, {"Spearfield": 0.5})
        rows = models.hazard_side_counts(build, models.hazard_sources(build, None, {}, texts=LINES), {})
        print("PROBE rows", [(r["name"], round(r["placed"], 4), r["rearm"], r["main"], r.get("per_use"),
                              r.get("per_use_how")) for r in rows])
        per = rows[0].get("per_use") or 1.0  # (A67-70: its own spears a use, from its group's area)
        placed = rows[0]["placed"] * per * (1 + rows[0]["rearm"])
        assert rows[0]["placed"] == pytest.approx(0.5) and per >= 1.0
        main = models.Skill("Boneshatter", group=1, attack=True)
        mods, notes_m = models.escalating_mayhem_model(LINES, {}, main, {}, rows)
        print("PROBE mayhem", mods, notes_m[0]["basis"][:200])
        assert mods == [models.line("1% increased Damage", min(50.0, 10 * placed * models.RECENTLY))]
        assert "Spearfield" in notes_m[0]["basis"]
        assert models.escalating_mayhem_model(LINES, {}, main, {})[0] == []  # (the old list's reading: 0)
        mods, _ = models.hazard_shred_model(LINES, {}, main, {}, frozenset(), rows)
        assert mods and mods[0]["value"] < 0
    finally:
        build.call = real


def test_a_side_spearfield_reads_its_own_area_for_its_spears_a_use(engine):
    """(AUDIT69 A67-70) on an Explosive Spear build a side Spearfield's useRates row carries its area (PoB's
    AreaOfEffectRadius): hazard_side_counts reads its spears a use from it, as the main's count does (1 a use on the
    worst-case 0.3 m boss; more on a large boss)."""
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Explosive Spear", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Explosive Spear"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("addSkillGroup", text="Spearfield 20/0 1")
    search.settle()
    rows = models.hazard_sources(build, None, {}, texts=[])
    small = models.hazard_side_counts(build, rows, {})[0]
    big = models.hazard_side_counts(build, rows, {"_boss": "Atziri, the Fell Serpent"})[0]
    print("PROBE side", small.get("per_use"), small.get("per_use_how"), big.get("per_use"))
    assert "made a use" in small["per_use_how"] and small["per_use"] >= 1.0
    assert big["per_use"] > small["per_use"]
