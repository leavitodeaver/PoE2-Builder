"""TRAIN195's own small mends: a djinn's Command required as a passive (A67-659), a skill the screen never reached, and the ancestral
spirits beside a Cyclone's waves and disks (A67-661). Pure: no PoB."""
from __future__ import annotations

import pytest

from builder.request.schema import BuildRequest
from builder.search import mechr1, missing10, models, skeletons
from builder.search import run as run_module

KELARI, RUZHAN = models.DJINNS["Kelari"], models.DJINNS["Ruzhan"]


def _context(**require):
    from builder.data import GameData
    from builder.search.context import Context, make_payload

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    ctx = Context(make_payload(BuildRequest(name="p", level=93, class_name="Sorceress", ascendancies=["Disciple of Varashta"], require=require)))
    if "Kelari's Deception" not in ctx.granted_by:
        pytest.skip("a tree without the djinns' Commands")
    return ctx


@pytest.mark.parametrize("passives, tried", [
    (["Kelari's Deception"], {KELARI: "Kelari's Deception"}),  # (a djinn's Command: before, nothing was asked for)
    (["Ruzhan's Fury"], {RUZHAN: "Ruzhan's Fury"}),
    (["Barya of Kelari"], {KELARI: "Barya of Kelari"}),
    (["Kelari's Deception", "Barya of Kelari"], {KELARI: "Barya of Kelari"}),  # (his own passive is the one named)
])
def test_a_djinns_command_required_as_a_passive_asks_for_its_djinn(passives, tried):
    assert skeletons.granted_by_request(_context(passives=passives)) == tried


def test_nothing_required_asks_for_nothing():
    assert skeletons.granted_by_request(_context()) == {}
    assert skeletons.granted_by_request(_context(skills=["Kelari's Deception"])) == {}  # (by its name: request_mains' part)


def test_how_a_note_says_it():
    assert skeletons.granted_words(KELARI, "Kelari's Deception") == "whose Command your required Kelari's Deception grants"
    assert skeletons.granted_words(KELARI, "Barya of Kelari") == "which your required Barya of Kelari grants"
    assert skeletons.granted_words("Queen's Procession", "Devotion to the King") == "which your required Devotion to the King grants"


def _screen(dps, **require):
    """The open screen of a 60 s run; dps(skill) answers a setup, None: no setup ever comes back."""
    _context()
    made, seen = run_module.Run(BuildRequest(name="p", level=93, class_name="Sorceress", ascendancies=["Disciple of Varashta"],
                                             require=require), seconds=60.0, workers=1), []
    made.now = 0.0
    made.elapsed = lambda: made.now
    made.warm_workers = lambda pool, purpose="": None

    class Pool:
        def run_tasks(self, tasks, should_cancel=None, on_progress=None, on_result=None):
            for _, args in tasks:
                seen.extend(s["main_skill"] for s in args["skeletons"])
            if dps is None:
                while not should_cancel():
                    made.now += 5.0
                return [None] * len(tasks)
            return [[{"skeleton": s, "dps": dps(s["main_skill"]), "rank": dps(s["main_skill"])} for s in args["skeletons"]] for _, args in tasks]

    made.skeletons(Pool())
    return made, seen


def test_the_djinn_is_screened_first_and_searched_beside_the_best(monkeypatch):
    monkeypatch.setattr(run_module, "SHORTLIST_SKILLS", 1)
    made, seen = _screen(lambda skill: {KELARI: 5.0, "Arc": 900.0}.get(skill, 0.0), passives=["Kelari's Deception"])
    assert seen[0] == KELARI and made.payload["screen_shortlist"] == ["Arc", KELARI]
    assert any(n.startswith(f"{KELARI} (whose Command your required Kelari's Deception grants) is also searched") for n in made.notes)


@pytest.mark.parametrize("skills, words", [
    ([], f"went on with {KELARI}, whose Command your required Kelari's Deception grants"),
    (["Arc"], f"went on with Arc, which your request names; {KELARI}, whose Command your required Kelari's Deception grants"),
])
def test_a_granted_skill_the_screen_never_reached_is_searched_all_the_same(skills, words):
    """No setup came back in time: before, a run that names no skill ended with no main skill, though a required passive grants one."""
    made, _ = _screen(None, passives=["Kelari's Deception"], skills=skills)
    assert made.payload["screen_shortlist"] == [*skills, KELARI] and made.screen_extended
    assert next(r for r in made.unfinished if r["step"] == "skill screen")["detail"].endswith(words)


# --- A67-661: a Cyclone's blood waves and sand disks come once, whatever its ancestral spirits repeat ------------------------------------
def _set(label, hit, speed=2.0, bleed=0.0):
    return {"label": label, "Speed": speed, "TotalDPS": hit, "BleedDPS": bleed}


def _more(mods, name="DPS"):
    return next(m["value"] for m in mods if m["name"] == name)


BOTH = {"plain": 0.4, "both": 0.6}  # (of the channel's time)
WAVES, DISKS = 300.0 / 2 / 0.62, 150.0 / 2 / 0.333  # (hits a channel second, as PoB's rows read with the spirits' line on them)


@pytest.mark.parametrize("name", ["Cyclone", "Arctic Cyclone"])
def test_the_main_cyclones_waves_and_disks_are_not_the_spirits(name):
    sets = [_set(name, 1000.0), _set("Blood-Enhanced", 300.0), _set("Sand-Enhanced", 150.0)]
    each, (told,) = mechr1.stance_variant_model(name, name, sets, BOTH, by_time=True)
    once, (note,) = mechr1.stance_variant_model(name, name, sets, BOTH, by_time=True, echo=1.5)
    assert _more(each) == pytest.approx(100 * 0.6 * (WAVES + DISKS) / 1000, rel=1e-3)  # (no spirits: as before)
    assert _more(once) == pytest.approx(100 * 0.6 * (WAVES + DISKS) / 1.5 / 1000, rel=1e-3)
    assert f"if each sent its own, UNVERIFIED, {told['value'].split()[0]} total" in note["basis"] and "UNVERIFIED, x" not in told["basis"]


def test_a_side_cyclone_on_its_plain_set_reads_the_same():
    sets = [_set("Cyclone", 1000.0, bleed=100.0), _set("Blood-Enhanced", 300.0, bleed=40.0), _set("Sand-Enhanced", 150.0)]
    left = {"blood": 0.05, "sand": 0.05}  # (0.05 entries a second x 6 s of a channel that is half the fight: 60% of it)
    each, told, much = mechr1.side_channel_stance("Cyclone", "Cyclone", sets, dict(left), 0.05, 1.0)
    once, note, less = mechr1.side_channel_stance("Cyclone", "Cyclone", sets, dict(left), 0.05, 1.0, echo=1.5)
    assert _more(each) == pytest.approx(100 * 0.6 * (WAVES + DISKS) / 1000, rel=1e-3) and _more(once) == pytest.approx(_more(each) / 1.5, rel=1e-3)
    bleed = 0.5 * 0.6 * 40.0 / 2 / 0.62  # (its Ailments are held at your own hit's already)
    assert less - bleed == pytest.approx((much - bleed) / 1.5)
    assert f"if each sent its own, UNVERIFIED, {told['value'].split()[0]}." in note["basis"] and "ancestral" not in told["basis"]


def test_a_side_cyclone_on_a_stance_set_reads_the_same():
    sets = [_set("Cyclone", 1000.0), _set("Blood-Enhanced", 300.0)]
    each, _ = mechr1.side_stance_more("Cyclone", "Blood-Enhanced", sets, 0.5, 1.0)
    once, note = mechr1.side_stance_more("Cyclone", "Blood-Enhanced", sets, 0.5, 1.0, echo=1.5)
    waves = 0.5 / 0.62  # (in one use of half a second)
    assert _more(each) == pytest.approx(100 * ((500 + 0.5 * waves * 150) / 150 - 1), rel=1e-4)
    assert _more(once) == pytest.approx(100 * ((500 + 0.5 * waves * 100) / 150 - 1), rel=1e-4) and "UNVERIFIED, x1.50" in note["value"]


@pytest.mark.parametrize("name, base, final, added, words", [
    ("Perforate", "Strikes", "Drill", "Blood Waves", "Blood Waves"), ("Charged Slash", "Base", "Readied Spin", "Projectiles", "Projectiles")])
def test_what_comes_from_a_hit_stays_the_spirits_with_the_other_reading_a_row(name, base, final, added, words):
    sets = [_set(base, 200.0), _set(final, 300.0), _set(added, 100.0), _set("Final Strike", 200.0)]
    plain, (told,) = mechr1.stance_variant_model(name, base, sets, {"blood": 1.0})
    held, (note,) = mechr1.stance_variant_model(name, base, sets, {"blood": 1.0}, echo=2.0)
    assert held == plain and note["value"] == told["value"] and "ancestral" not in told["basis"]
    assert f"The ancestral spirits' {words} are counted" in note["basis"]
    low, high = float(note["basis"].split("if they come once a use, UNVERIFIED, x")[1].split()[0]), float(note["value"].split()[0][1:])
    assert low == pytest.approx(high - 0.5 * 50 / 0.5 / 200, abs=0.002)  # (half of the added set's one hit a use)


def test_a_side_perforates_waves_say_it_too():
    sets = [_set("Strikes", 200.0), _set("Drill", 300.0), _set("Blood Waves", 100.0)]
    plain, _ = mechr1.side_stance_more("Perforate", "Blood Waves", sets, 0.5, 1.0)
    held, note = mechr1.side_stance_more("Perforate", "Blood Waves", sets, 0.5, 1.0, echo=2.0)
    assert held == plain and "if they come once a use, UNVERIFIED, x0.50 on the Blood Waves's hits" in note["value"]


def test_the_lists_name_sets_that_exist_and_never_the_same_skill():
    assert not set(missing10.ONCE_A_USE) & set(missing10.EITHER_WAY)
    for table in (missing10.ONCE_A_USE, missing10.EITHER_WAY):
        for name, parts in table.items():
            adds = {a for kinds in (mechr1.STANCE_VARIANTS, mechr1.FRENZY_VARIANTS) for _, added in (kinds.get(name) or {}).values() for a in added}
            assert parts <= adds or name == "Gladiator's Prowess", name


def test_the_side_channel_hands_the_spirits_over():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "builder/search/assumptions.py").read_text(encoding="utf-8")
    assert text.count("mechr1.side_channel_stance(") == 3 and text.count("echo=mr48sc_echo") + text.count("mr67sw_path, mr48sc_echo") == 3
