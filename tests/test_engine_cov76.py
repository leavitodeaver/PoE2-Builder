"""COV76-V9 (real PoB): Bitter Dead's Rune set DoT at its rune's share of the fight; the probe prints PoB's numbers."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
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


def _settled(engine, main: str) -> Search:
    payload = make_payload(BuildRequest(main_skill=main))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle_still()
    return search


def test_bitter_dead_rune_dot_goes_with_its_uptime(engine):
    search = _settled(engine, "Bitter Dead")
    note = next(n for n in search.assumptions.active
                if n["label"].startswith("Bitter Dead's rune damage at the share of the fight"))
    build = search.assumptions.build
    stats = build.call("stats", fields=["TotalDPS", "TotalDot", "CombinedDPS", "Speed"])
    sets = [(s.get("label"), s.get("TotalDot"), s.get("CombinedDPS")) for s in build.call(
        "setRates", index=next(g["index"] for g in build.groups()
                              if any(k["name"] == "Bitter Dead" for k in g["skills"])), active=1)["sets"] or []]
    print("PROBE", note, stats, sets)
    assert note["entry"] == "model-cov76-bitter-rune-dot-uptime"
    if note["value"] == "x0.00":  # (no Corpse: the Rune set's DoT is cut to 0)
        rune = next(dot for label, dot, _ in sets if label == "Rune")  # (the main set, Bitter Dead, has no DoT)
        assert number_or_zero(rune) < 1e-6  # (POE2T16208 before the fix: 121.75)


def number_or_zero(value):
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def test_set_and_group_limited_lines_reach_a_skills_own_damage_over_time(engine):
    """COV76 (the manager 9 Dec 02:09): PoB's dotCfg carries no skillCond, so the bridge mirrors its BridgeStatSet /
    BridgeGroup flags onto the skill's own ModList conditions; a Rune-set or group-scoped line now moves the Rune DoT."""
    from builder.search import models

    search = _settled(engine, "Bitter Dead")
    build = search.assumptions.build
    base = [m for m in search.assumptions.mods if m.get("tag") != models.BITTER_DOT_ENTRY]
    index = next(g["index"] for g in build.groups() if any(k["name"] == "Bitter Dead" for k in g["skills"]))

    def dot(mods):  # (the Rune set's own TotalDot from setRates: the build's main set, Bitter Dead, has none;
        # POE2T16212: Rune 121.75 with the uptime line left out)
        build.call("setAssumptions", mods=mods, fields=[])
        return number_or_zero(next((r.get("TotalDot") for r in build.call("setRates", index=index, active=1)["sets"]
                                    or [] if r.get("label") == "Rune"), 0))

    tags = sorted({str(m.get("tag")) for m in search.assumptions.mods})
    whole = dot(base)
    group = next(g["index"] for g in build.groups() if any(k["name"] == "Bitter Dead" for k in g["skills"]))
    by_set = models.line("1% less Damage", 50.0, skill="Bitter Dead", sets=["Rune"])
    by_group = {**models.line("1% less Damage", 50.0, skill="Bitter Dead"), "group": group}
    other_set = models.line("1% less Damage", 50.0, skill="Bitter Dead", sets=["Explosion"])
    got = {name: dot(base + [m]) for name, m in (("set", by_set), ("group", by_group), ("other", other_set))}
    build.call("setAssumptions", mods=search.assumptions.mods, fields=[])
    print("PROBE", whole, got, len(base), len(search.assumptions.mods), tags)
    assert whole > 0
    assert got["set"] == pytest.approx(whole * 0.5, rel=1e-3)
    assert got["group"] == pytest.approx(whole * 0.5, rel=1e-3)
    assert got["other"] == pytest.approx(whole, rel=1e-3)  # (another set's line stays off the Rune)


def test_fluke_refunds_its_triggered_spell_at_pobs_trigger_rate(engine):
    """COV76-V23 (real PoB): a Cast on Dodge + Frostbolt + Fluke group: PoB flags Frostbolt triggered with a Speed (its
    trigger rate), and fluke_refunds gives back 10% of its Mana cost at that rate (skill_use_rate read 0 before)."""
    from builder.search import assumptions

    search = _settled(engine, "Spark")
    build = search.assumptions.build
    gems = [{"name": n, "level": 20, "quality": 0} for n in ("Cast on Dodge", "Frostbolt", "Fluke")]
    added = build.set_group(gems=gems, label="COV76 Fluke", fullDPS=True)
    search.resolve()
    rows = build.call("useRates", indices=[added["index"]], actives=[2])["rates"]
    refunds = assumptions.fluke_refunds(build, "Spark", 1.0)
    print("PROBE", rows, [(r.pool, r.per_second, getattr(r, "how", "")) for r in refunds])
    build.remove_group(added["index"])
    row = rows[0]
    assert row.get("triggered") and float(row.get("speed") or 0) > 0 and float(row.get("manaCost") or 0) > 0
    got = sum(r.per_second for r in refunds if r.pool == "Mana")
    assert got == pytest.approx(0.1 * float(row["manaCost"]) * float(row["speed"]), rel=1e-3)


def test_a_dot_mains_own_uptime_follows_each_what_ifs_rate(engine):
    """COV76 bt1 (real PoB): an Essence Drain main's LedgerAddedDPS carries TotalDot x (min(1, Duration x Speed) - 1)
    from the bridge's DERIVED.owndot, and a what-if that slows its casts (90% less Cast Speed) cuts it from its own
    output."""
    from builder.search import models

    search = _settled(engine, "Essence Drain")
    build = search.assumptions.build
    mods = search.assumptions.mods
    assert any(m.get("fn") == models.OWN_DOT_FN for m in mods)

    def read(extra):
        build.call("setAssumptions", mods=mods + extra, fields=[])
        return build.call("stats", fields=["TotalDot", "Duration", "Speed", "LedgerAddedDPS", "LedgerUseShare"])

    def own(out):
        dot, duration, speed = (number_or_zero(out.get(k)) for k in ("TotalDot", "Duration", "Speed"))
        # (BUILDTEST5 bt29 / A67-141: the search's own use cuts installed at the settle, e.g. its cost cap: POE2T16270
        # read x0.408 on this build)
        k = models.own_dot_use_share(out.get("LedgerUseShare"))
        return dot * (min(1.0, duration * speed * k) - 1.0)

    others = models.added_total([m for m in mods if m.get("fn") != models.OWN_DOT_FN])
    base = read([])
    slow = read([models.line("1% less Cast Speed", 90.0)])
    build.call("setAssumptions", mods=mods, fields=[])
    print("PROBE", base, slow, others)
    assert number_or_zero(slow.get("Speed")) < number_or_zero(base.get("Speed"))
    assert own(slow) < 0  # (a cast every ~8+ s against a ~5 s drain)
    for out in (base, slow):
        assert number_or_zero(out.get("LedgerAddedDPS")) == pytest.approx(others + own(out), abs=1.0)


def test_a_dot_mains_cost_cap_reaches_its_own_dot(engine):
    """BUILDTEST5 bt29 (real PoB, an OVERCOUNT): the cost cap's line (Assumptions.mana_cap: raw_mod("DPS", "MORE",
    100 x (scale - 1), main, tag=MANA_CAP_TAG)) sets PoB's DpsMultiplier, which PoB never applies to Essence Drain's one
    DoT instance: TotalDot stays whole. DERIVED.owndot now reads it as fewer uses: x0 takes the whole DoT out of
    LedgerAddedDPS; x0.05 leaves Duration x Speed x 0.05 of it."""
    from builder.search import assumptions as assumptions_mod
    from builder.search import models

    search = _settled(engine, "Essence Drain")
    build = search.assumptions.build
    mods = [m for m in search.assumptions.mods if m.get("tag") != assumptions_mod.MANA_CAP_TAG]
    assert any(m.get("fn") == models.OWN_DOT_FN for m in mods)
    others = models.added_total([m for m in mods if m.get("fn") != models.OWN_DOT_FN])

    def read(scale, tag=assumptions_mod.MANA_CAP_TAG):
        extra = [] if scale is None else [models.raw_mod("DPS", "MORE", 100 * (scale - 1), "Essence Drain", tag=tag)]
        build.call("setAssumptions", mods=mods + extra, fields=[])
        return build.call("stats", fields=["TotalDot", "Duration", "Speed", "DpsMultiplier", "LedgerAddedDPS",
                                           "CombinedDPS", "LedgerUseShare"])

    whole, unpaid, part = read(None), read(0.0), read(0.05)
    pressed = read(0.05, assumptions_mod.PRESS_CAP_TAG)  # (main_cap's Combo / walking share: a use cut too)
    other = read(0.05, None)  # (AUDIT78 A67-141: an untagged "DPS" MORE is no use cut: the DoT stays whole)
    build.call("setAssumptions", mods=search.assumptions.mods, fields=[])
    print("PROBE", whole, unpaid, part, pressed, other, others)
    assert number_or_zero(part.get("LedgerUseShare")) == pytest.approx(0.05, rel=1e-6)
    assert other.get("LedgerUseShare") is None
    assert number_or_zero(other.get("DpsMultiplier")) == pytest.approx(0.05, rel=1e-6)
    assert number_or_zero(other.get("LedgerAddedDPS")) == pytest.approx(number_or_zero(whole.get("LedgerAddedDPS")),
                                                                         abs=1.0)
    assert number_or_zero(pressed.get("LedgerAddedDPS")) == pytest.approx(number_or_zero(part.get("LedgerAddedDPS")),
                                                                           abs=1.0)
    dot = number_or_zero(whole.get("TotalDot"))
    assert dot > 0
    # PoB itself: the cap's line moves DpsMultiplier but not the DoT (the overcount)
    assert number_or_zero(unpaid.get("DpsMultiplier")) == pytest.approx(0.0, abs=1e-9)
    assert number_or_zero(unpaid.get("TotalDot")) == pytest.approx(dot, rel=1e-6)
    # the bridge: x0 takes the whole DoT out; x0.05 keeps min(1, Duration x Speed x 0.05)
    assert number_or_zero(unpaid.get("LedgerAddedDPS")) == pytest.approx(others - dot, abs=1.0)
    duration, speed = number_or_zero(part.get("Duration")), number_or_zero(part.get("Speed"))
    assert duration * speed * 0.05 < 1
    assert number_or_zero(part.get("LedgerAddedDPS")) == pytest.approx(
        others + dot * (duration * speed * 0.05 - 1), abs=1.0)


@pytest.mark.parametrize("main", ["Profane Ritual", "Detonate Dead"])
def test_a_dot_main_used_zero_times_loses_its_own_dot(engine, main):
    """BUILDTEST5 (real PoB; the manager's 9 Dec 07:30 / 12:41 order, SEARCHD12's POE2T17144: Profane Ritual and
    Detonate Dead read Speed 0, 'nothing to target', on the boss and kept ~1,700 DPS of DoT and ailments). MECH148's
    setNoUseAilments takes the ailments; under the same conditions it now marks LedgerNoUse and DERIVED.owndot takes the
    skill's own DoT whole. A probe: where PoB gives the main a rate or no DoT, it prints and checks only the mark."""
    from builder.search import models

    search = _settled(engine, main)
    build = search.assumptions.build
    mods = search.assumptions.mods
    out = build.call("stats", fields=["TotalDot", "Duration", "Speed", "HitSpeed", "Cooldown", "LedgerNoUse",
                                      "LedgerAddedDPS", "CombinedDPS", "DpsMultiplier"])
    others = models.added_total([m for m in mods if m.get("fn") != models.OWN_DOT_FN])
    has_source = any(m.get("fn") == models.OWN_DOT_FN for m in mods)
    print("PROBE", main, out, others, has_source)
    speed = number_or_zero(out.get("HitSpeed")) or number_or_zero(out.get("Speed"))
    if speed > 0 or out.get("Cooldown"):
        assert not out.get("LedgerNoUse")
        return
    assert number_or_zero(out.get("LedgerNoUse")) == 1
    dot = number_or_zero(out.get("TotalDot"))
    if dot > 0 and number_or_zero(out.get("Duration")) > 0:
        assert has_source
        assert number_or_zero(out.get("LedgerAddedDPS")) == pytest.approx(others - dot, abs=1.0)
