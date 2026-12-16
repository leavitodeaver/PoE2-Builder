"""ROLES3: a curse socketed in an item-granted meta (Bijouborne's Cast on Charm Use) is read as triggered, not cast by
hand (conditions.curse_gems; POE2T28924)."""
from types import SimpleNamespace

from builder.search import conditions as c
from builder.search import models

GROUPS = [{"index": 3, "gems": [{"name": "Cast on Charm Use"}, {"name": "Dominate"},
                                {"name": "Heightened Curse", "support": True}]}]
DOMINATE = {"skillTypes": ["AppliesCurse", "Spell"]}
COCU = {"skillTypes": ["Meta", "Triggers", "GeneratesEnergy"]}


def test_without_the_granted_meta_the_curse_reads_cast_by_hand():
    # the old reading (Context.gems leaves item-granted skills out): no meta in the group, so "cast by hand"
    use = models.curse_uses(GROUPS, {"Dominate": DOMINATE}, {}, 2.0, rates={"Dominate": 0.0})[0]
    assert use.by_hand and use.share > 0


def test_with_the_granted_meta_a_zero_trigger_rate_is_zero():
    gems = {"Dominate": DOMINATE, "Cast on Charm Use": COCU}
    use = models.curse_uses(GROUPS, gems, {}, 2.0, rates={"Dominate": 0.0})[0]
    assert not use.by_hand and use.share == 0.0 and "triggered by Cast on Charm Use" in use.how
    fed = models.curse_uses(GROUPS, gems, {"_curse_durations": {"Dominate": 9.0}}, 2.0, rates={"Dominate": 0.05})[0]
    assert abs(fed.share - 0.45) < 1e-9  # (its own rate x its duration)


def test_curse_gems_reads_all_gems(monkeypatch):
    ctx = SimpleNamespace(gems={"Dominate": DOMINATE}, all_gems={"Dominate": DOMINATE, "Cast on Charm Use": COCU})
    assert "Cast on Charm Use" in c.curse_gems(ctx)
    assert c.curse_gems(SimpleNamespace(gems={"Dominate": DOMINATE})) == {"Dominate": DOMINATE}
    monkeypatch.setenv("POE2_CURSE_ALL_GEMS", "0")
    assert "Cast on Charm Use" not in c.curse_gems(ctx)


# ---- A67-358 (AUDIT98 HOLD on dfcb55db7): the Mana cap's line charged at the main's time share t
from builder.search import assumptions as a


def test_cap_line_carries_the_time_share_and_readers_get_uses_of_the_full_pace():
    line = a.cap_line(0.5, "Ice Strike", 0.7)  # (cut_t = paid / (t x spend) = 0.5: paid = 0.35 of the full spend)
    assert line["time"] == 0.7 and "time" not in a.cap_line(0.5, "X")
    mods = [line]
    assert abs(a.Assumptions.held_cost_cut(mods, "Ice Strike") - 0.35) < 1e-9  # (uses / PoB's full pace)
    assert abs(a.Assumptions.held_cost_cut(mods, "Ice Strike", charged=True) - 0.5) < 1e-9  # (the line's own)


def test_main_time_share_takes_t_once():
    line = a.cap_line(0.4, "Ice Strike", 0.7)
    build = SimpleNamespace(objective=SimpleNamespace(press_scales={"Ice Strike": 0.7}, busy=lambda: 0.0))
    a.publish_cost_cut(SimpleNamespace(), [])  # (no main named: nothing published)
    build.main_cost_cut_of = ("Ice Strike", 1)
    a.publish_cost_cut(build, [line])
    assert abs(build.main_cost_cut - 0.28) < 1e-9 and abs(build.main_cost_cut_charged - 0.4) < 1e-9
    share = a.main_time_share(build, SimpleNamespace(name="Ice Strike"), hits=False)
    assert abs(share - 0.28) < 1e-9  # (0.7 x 0.4: what the Mana pays, the binding one; not 0.7 x 0.28)


def test_readers_switch_off(monkeypatch):
    monkeypatch.setattr(a, "MANA_CAP_READERS", False)
    assert "time" not in a.cap_line(0.4, "Ice Strike", 0.7)


# ---- A67-359 (AUDIT98, residual OVER on 23437f420): the press hold's fit
def _fit_self(rows):
    return SimpleNamespace(build=SimpleNamespace(press_mana_rows=rows, press_mana_fit={}))


def test_press_fit_takes_the_main_hits_and_unheld_spend_off_first():
    me = _fit_self([("Glacial Cascade", 30.0)])
    # income after the drain 25 (5 of it the main's own hits), presses 36 of which 6 are a Command's (unheld)
    words = a.Assumptions.press_fit(me, 25.0, 36.0, 5.0)
    assert abs(me.build.press_mana_fit["Glacial Cascade"] - (25 - 5 - 6) / 30) < 1e-9 and "Mind over Matter" in words


def test_press_fit_none_when_the_income_pays():
    me = _fit_self([("Glacial Cascade", 20.0)])
    assert a.Assumptions.press_fit(me, 25.0, 20.0, 3.0) == "" and me.build.press_mana_fit == {}


def test_press_fit_switch_off_reads_as_before(monkeypatch):
    monkeypatch.setattr(a, "PRESS_FIT_AFTER_DRAIN", False)
    me = _fit_self([("Glacial Cascade", 30.0)])
    a.Assumptions.press_fit(me, 25.0, 36.0, 5.0)
    assert abs(me.build.press_mana_fit["Glacial Cascade"] - 25 / 36) < 1e-9
