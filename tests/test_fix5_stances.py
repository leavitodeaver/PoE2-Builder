"""(FIX5, U500) The stance rules bring a skill's Bleeding, Ignite and Poison to the average of its uses. Pure: stand-in setRates rows,
and PoB's own arithmetic for them (CalcOffence 5254, 5349-5406, 6109, 6139) in `pob`."""
import pytest

from builder import rules10
from builder.search import mechr1, strikes

KINDS = {"BleedDPS": "Bleed", "IgniteDPS": "Ignite", "PoisonDPS": "Poison"}


@pytest.fixture(autouse=True)
def rules_of_1_0(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(mechr1, "STANCE_AILMENTS", True)


def row(label, hit, speed=1.0, stacks=1.0, **more):
    return {"label": label, "TotalDPS": hit, "Speed": speed, **{f"{k}StackPotential": stacks for k in KINDS.values()}, **more}


def pob(mods, r):
    """What PoB makes of `r` (a set's row read without the rule's lines) with the rule's lines on it."""
    def more(name, keyword=None, flag=None):
        out = 1.0
        for m in mods:
            if (m.get("name") == name and m.get("type") == "MORE" and (not m.get("keywordFlags") or keyword in m["keywordFlags"])
                    and (not m.get("modFlags") or flag in m["modFlags"])):
                out *= 1 + m["value"] / 100
        return out
    dps, out = more("DPS"), {"TotalDPS": r["TotalDPS"] * more("DPS")}
    for field, kind in KINDS.items():
        full = r[f"{kind}StackPotential"]
        out[field] = r.get(field, 0.0) * more("AilmentEffect", kind) * min(1.0, full * dps) / min(1.0, full)
    out["TotalDot"] = r.get("TotalDot", 0.0) * more("Damage", None, "Dot") * (dps if r.get("DotCanStack") else 1.0)
    return out


@pytest.mark.parametrize("stacks", [0.4, 1.0, 30.0])
def test_the_main_skills_bleeding_is_the_average_of_its_uses(stacks):
    # Perforate: half its uses the Strikes (Bleeding 10 a second), half the Drill (110), one second each
    sets = [row("Strikes", 100.0, stacks=stacks, BleedDPS=10.0, PoisonDPS=20.0), row("Drill", 40.0, BleedDPS=110.0, PoisonDPS=5.0)]
    mods, _ = mechr1.stance_variant_model("Perforate", "Strikes", sets, {"plain": 0.5, "ready": 0.5})
    got = pob(mods, sets[0])
    assert got["TotalDPS"] == pytest.approx(70.0, abs=0.01)
    assert got["BleedDPS"] == pytest.approx(60.0, abs=0.01) and got["PoisonDPS"] == pytest.approx(12.5, abs=0.01)


def test_a_fall_reaches_the_bleeding_and_the_old_line_did_not(monkeypatch):
    # scored on the Drill, one use in ten: the Bleeding may not stay the Drill's
    sets = [row("Strikes", 100.0, BleedDPS=10.0), row("Drill", 120.0, BleedDPS=110.0)]
    shares = {"plain": 0.9, "ready": 0.1}
    mods, _ = mechr1.stance_variant_model("Perforate", "Drill", sets, shares)
    assert pob(mods, sets[1])["BleedDPS"] == pytest.approx(20.0, abs=0.01)
    monkeypatch.setattr(mechr1, "STANCE_AILMENTS", False)
    old, _ = mechr1.stance_variant_model("Perforate", "Drill", sets, shares)
    assert pob(old, sets[1])["BleedDPS"] == pytest.approx(110.0 * 0.85, abs=0.01)  # (102 hit of 120: the DPS MORE alone)


def test_a_kind_the_scored_set_lacks_is_added_and_the_rest_keep_their_line():
    sets = [row("Strikes", 100.0, BleedDPS=10.0), row("Drill", 100.0, BleedDPS=10.0, IgniteDPS=40.0)]
    mods, _ = mechr1.stance_variant_model("Perforate", "Strikes", sets, {"plain": 0.5, "ready": 0.5})
    assert [m["value"] for m in mods if m["kind"] == "Derived"] == [pytest.approx(2000, abs=1)]  # (hundredths of 20 a second)
    assert pob([m for m in mods if m["kind"] != "Derived"], sets[0])["BleedDPS"] == pytest.approx(10.0)


@pytest.mark.parametrize("stacks", [0.5, 1.0])
def test_a_side_skills_hits_and_ailments_come_out_once_beside_its_ground(stacks):
    # Blood-Enhanced: 60 hit + 40 Bleed a use, a ground of 100 a second; a quarter of the uses in its stance, the rest plain (60 hit)
    sets = [row("Strike", 60.0), row("Blood-Enhanced", 60.0, stacks=stacks, BleedDPS=40.0, TotalDot=100.0, Duration=2.0)]
    mods, note = mechr1.side_stance_more("Worldcutter", "Blood-Enhanced", sets, 0.25, 1.0)
    got = pob(mods, sets[1])
    assert got["TotalDPS"] == pytest.approx(60.0) and got["BleedDPS"] == pytest.approx(10.0, abs=0.001)
    assert got["TotalDot"] == pytest.approx(50.0, abs=0.001)  # (0.25 uses a second x 2 s)
    assert "each by its own line" in note["value"]


def test_a_plain_uses_ailment_the_scored_set_lacks_is_named():
    sets = [row("Strike", 20.0, BleedDPS=40.0), row("Blood-Enhanced", 60.0)]
    mods, note = mechr1.side_stance_more("Worldcutter", "Blood-Enhanced", sets, 0.25, 1.0)
    assert pob(mods, sets[1])["TotalDPS"] == pytest.approx(30.0) and "30 ailment DPS of its other uses not counted" in note["value"]


@pytest.mark.parametrize("stacks", [0.3, 1.0])
def test_a_side_channels_ailments_follow_its_waves(stacks):
    sets = [row("Cyclone", 1000.0, 2.0, stacks, IgniteDPS=500.0), row("Blood-Enhanced", 300.0, 2.0, IgniteDPS=400.0)]
    left = {"blood": 0.05, "sand": 0.0}
    mods, _, _ = mechr1.side_channel_stance("Cyclone", "Cyclone", sets, left, 0.0, 1.0)
    share, got = 0.05 * 6 / 0.5, pob(mods, sets[0])
    assert got["TotalDPS"] == pytest.approx(1000 + share * 150 / 0.62, abs=0.1)
    assert got["IgniteDPS"] == pytest.approx(500 + share * 200 / 0.62, abs=0.1)


def test_a_series_kinds_add_up_to_its_ailments():
    for name, labels in strikes.SERIES_SETS.items():
        sets = [{"index": n, "label": label, "TotalDPS": 100.0 + n, "Speed": 1.0 + n / 10, "BleedDPS": 7.0 * n, "PoisonDPS": 3.0 + n}
                for n, label in enumerate(labels, 1)]
        for dual in (False, True):
            got = strikes.series_kinds(name, sets, dual)
            assert got[:2] == strikes.series(name, sets, dual)
            assert [sum(k.values()) for k in got[2:]] == [pytest.approx(got[0][1]), pytest.approx(got[1][1])]


def over_full(dps, stacks=54.8, most=1, low=10.0, high=30.0, crit=0.05):
    """(FIX6, U852) PoB's Bleeding where more stacks than fit are made: the strongest ones' roll and crit share (CalcOffence 5140-5192)."""
    made = stacks * dps
    potential = made / most
    roll = (made - (most - 1) / 2) / (made + 1) if potential > 1 else 0.5
    share = 1 - (1 - crit) ** max(potential, 1)
    hit = low + (high - low) * roll
    return (hit * (1 - share) + 2 * hit * share) * min(made, most)


@pytest.mark.parametrize("stacks", [0.1, 0.8, 1.5, 54.8])
def test_an_ailment_over_its_cap_follows_the_engine(monkeypatch, stacks):
    asked = []

    def at(x):
        asked.append(x)
        return {"BleedDPS": over_full(x, stacks)}
    sets = [row("Strikes", 100.0, stacks=stacks, BleedDPS=over_full(1.0, stacks)), row("Drill", 500.0, BleedDPS=110.0)]
    sets[0][mechr1.AT_DPS] = at
    shares = {"plain": 0.5, "ready": 0.5}

    def real(mods):  # (what the engine makes of the lines)
        lifted = next(1 + m["value"] / 100 for m in mods if m["name"] == "DPS")
        own = next((1 + m["value"] / 100 for m in mods if m["name"] == "AilmentEffect"), 1.0)
        return own * over_full(lifted, stacks)
    want = (over_full(1.0, stacks) + 110.0) / 2
    mods, _ = mechr1.stance_variant_model("Perforate", "Strikes", sets, shares)
    assert real(mods) == pytest.approx(want, rel=1e-4)
    assert len(asked) == (1 if stacks * 3 > 1 else 0)  # (the engine is asked once, and only where the stacks pass full)
    if stacks > 1:
        del sets[0][mechr1.AT_DPS]  # (=0: the cap alone)
        assert real(mechr1.stance_variant_model("Perforate", "Strikes", sets, shares)[0]) > want * 1.005


def test_the_rows_ask_for_their_own_set_alone(monkeypatch):
    asked = []

    def call(method, **kw):
        asked.append((method, kw))
        return {"sets": [{"label": "Strikes", "BleedDPS": 9.0}] if "only" in kw else [{"label": "Strikes", "BleedDPS": 3.0}, {"label": ""}]}
    build = type("Build", (), {"call": staticmethod(call)})()
    sets = mechr1.stance_sets(build, 2, 1, "tag")
    assert asked == [("setRates", {"index": 2, "active": 1, "without": ["tag"]})] and mechr1.AT_DPS not in sets[1]
    assert sets[0][mechr1.AT_DPS](3.9681)["BleedDPS"] == 9.0
    assert asked[1][1] == {"index": 2, "active": 1, "without": ["tag"], "only": "Strikes", "dps": 296.81}
    monkeypatch.setattr(mechr1, "STANCE_STACKS", False)
    assert mechr1.AT_DPS not in mechr1.stance_sets(build, 2, 1, "tag")[0]
