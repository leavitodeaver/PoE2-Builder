"""TRAIN195's own small mends: a djinn's Command required as a passive (A67-659), a skill the screen never reached, and the ancestral
spirits beside a Cyclone's waves and disks (A67-661), a skill's own added damage under its name (U221), the time a press takes off a main
of many minions (U222), a required passive that the finish's last look cut off, the live tree's lines that start with a list bullet (U216). Pure: no PoB."""
from __future__ import annotations

import random
from types import SimpleNamespace

import pytest

from builder import clock
from builder.request.schema import BuildRequest
from builder.search import inner, involvement, last_look, mechr1, missing10, models, objective, skeletons
from builder.search import run as run_module
from builder.search.tree import Tree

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


# --- U213: "Modifiers to Attack Speed also apply to wave creation rate" (Cyclone's blood waves; the disks have no such line) ---------------
@pytest.mark.parametrize("speed_mod, wave", [(1.0, 0.62), (1.55, 0.4), (0.62, 1.0), (0.0, 0.62), (None, 0.62)])
def test_the_waves_interval_falls_with_attack_speed_and_the_disks_does_not(speed_mod, wave):
    for name in ("Cyclone", "Arctic Cyclone"):
        assert mechr1.add_every(name) == mechr1.ADD_EVERY[name] and mechr1.add_every(name, {"speedMod": speed_mod}) == pytest.approx({"Blood-Enhanced": wave, "Sand-Enhanced": 0.333})
    assert mechr1.add_every("Sword Slash", {"speedMod": speed_mod}) == {} and mechr1.ADD_EVERY["Cyclone"]["Blood-Enhanced"] == 0.62


def test_the_main_cyclones_waves_come_at_its_attack_speed():
    sets = [_set("Cyclone", 1000.0), _set("Blood-Enhanced", 300.0), _set("Sand-Enhanced", 150.0)]
    fixed, (told,) = mechr1.stance_variant_model("Cyclone", "Cyclone", sets, BOTH, by_time=True)
    fast, (note,) = mechr1.stance_variant_model("Cyclone", "Cyclone", sets, BOTH, by_time=True, wave_speed={"speedMod": 1.55})
    assert _more(fixed) == pytest.approx(100 * 0.6 * (WAVES + DISKS) / 1000, rel=1e-3)
    assert _more(fast) == pytest.approx(100 * 0.6 * (1.55 * WAVES + DISKS) / 1000, rel=1e-3)
    assert "A blood wave every 0.4 s: 0.62 s at your Attack Speed modifiers x1.55" in note["basis"] and "blood wave every" not in told["basis"]
    _, (sand,) = mechr1.stance_variant_model("Cyclone", "Cyclone", sets, {"plain": 0.4, "sand": 0.6}, by_time=True, wave_speed={"speedMod": 1.55})
    assert "blood wave every" not in sand["basis"]  # (no blood wave flies: nothing to say)


def test_a_side_cyclones_waves_come_at_its_attack_speed():
    sets = [_set("Cyclone", 1000.0), _set("Blood-Enhanced", 300.0, bleed=40.0), _set("Sand-Enhanced", 150.0)]
    left = {"blood": 0.05, "sand": 0.05}
    args = ("Cyclone", "Cyclone", sets), (0.05, 1.0)
    _, told, fixed = mechr1.side_channel_stance(*args[0], dict(left), *args[1])
    mods, note, fast = mechr1.side_channel_stance(*args[0], dict(left), *args[1], wave_speed={"speedMod": 1.55})
    assert _more(mods) == pytest.approx(100 * 0.6 * (1.55 * WAVES + DISKS) / 1000, rel=1e-3)
    assert fast - fixed == pytest.approx(0.5 * 0.6 * 0.55 * WAVES)  # (half the fight, 60% of it enhanced; the plain set has no Bleed)
    assert "a blood wave every 0.4 s (0.62 s at your Attack Speed modifiers x1.55), a sand disk every 0.333 s" in note["basis"]
    assert "a blood wave every 0.62 s, a sand disk every 0.333 s" in told["basis"]


def test_a_side_cyclone_scored_on_its_waves_set_reads_them_at_its_attack_speed():
    sets = [_set("Cyclone", 1000.0), _set("Blood-Enhanced", 300.0), _set("Sand-Enhanced", 150.0)]
    mods, note = mechr1.side_stance_more("Cyclone", "Blood-Enhanced", sets, 0.5, 1.0, wave_speed={"speedMod": 1.55})
    assert _more(mods) == pytest.approx(100 * ((500 + 0.5 * 1.55 * 0.5 / 0.62 * 150) / 150 - 1), rel=1e-4)
    assert "one every 0.4 s: 0.62 s at your Attack Speed modifiers x1.55" in note["value"]
    disks = [mechr1.side_stance_more("Cyclone", "Sand-Enhanced", sets, 0.5, 1.0, wave_speed={"speedMod": x}) for x in (1.0, 1.55)]
    assert disks[0] == disks[1]


@pytest.mark.parametrize("hands, told", [("alternate", True), ("both", True), ("main", False), (None, False)])
def test_the_gems_own_dual_wielding_line_slows_the_waves_and_the_other_reading_is_said(hands, told):
    row = {"speedMod": 0.65, "weapons": hands}
    assert mechr1.add_every("Cyclone", row)["Blood-Enhanced"] == pytest.approx(0.62 / 0.65)
    words = mechr1.wave_speed_text("Cyclone", row)
    assert words.startswith("0.62 s at your Attack Speed modifiers x0.65")
    assert ("its own 35% less while Dual Wielding in it; if that line doesn't slow the waves, UNVERIFIED, one every 0.62 s" in words) == told
    assert mechr1.wave_speed_text("Cyclone", {"speedMod": 1.0, "weapons": hands}) == "" == mechr1.wave_speed_text("Sword Slash", row)


def test_the_waves_own_hits_follow_the_same_interval():
    both = {"both": 0.5}
    waves, disks = 0.5 / (0.62 * 2.5), 0.5 * 7 / (0.333 * 2.5)
    assert missing10.stance_adds("Cyclone", both, 2.5, {"Sand-Enhanced": 7}, disks=True, wave_speed={"speedMod": 1.55}) == pytest.approx(1.55 * waves + disks)
    assert missing10.stance_adds("Sword Slash", {"blood": 0.5}, 2.5, wave_speed={"speedMod": 1.55}) == pytest.approx(0.5)  # (one wave a use, no interval)


def test_every_reader_of_the_interval_is_handed_the_speed():
    from pathlib import Path

    here = Path(__file__).resolve().parents[1] / "builder/search"
    text = (here / "assumptions.py").read_text(encoding="utf-8")
    for call, times in (("missing10.stance_adds(", 3), ("mechr1.stance_variant_model(", 1), ("mechr1.side_stance_more(", 1), ("mechr1.side_channel_stance(", 3)):
        parts = [p for p in text.split(call)[1:] if "mr4fv_sets" not in p[:120]]
        assert len(parts) == times, call
        for part in parts:  # (up to the call's own closing bracket)
            depth, end = 1, 0
            while depth:
                depth += {"(": 1, ")": -1}.get(part[end], 0)
                end += 1
            assert "wave_speed=" in part[:end] or part[:end].endswith("t195w_side)"), call
    assert not set(mechr1.FRENZY_VARIANTS) & set(mechr1.ADD_EVERY)  # (the Frenzy uses' own call: no interval there)
    used = [line for f in ("mechr1.py", "missing10.py") for line in (here / f).read_text(encoding="utf-8").splitlines()
            if "ADD_EVERY.get(" in line and not line.lstrip().startswith("#")]
    assert len(used) == 2 and all("ADD_EVERY.get(name, {})" in line for line in used)  # (add_every and its words; every other reader asks add_every)


# --- U221: an added source is named without the skill's apostrophe ("Queens Procession") --------------------------------------------------
QUEEN, SWARM = "Queen's Procession", "Queens Procession (computed outside PoB)"  # (the names POE2T38537's result holds)


def test_the_label_doesnt_call_the_main_skills_own_swarm_another_source():
    final = {"dps": 262670.2, "dps_sources": [{"name": SWARM, "dps": 250465.8, "share": 0.9535},
                                              {"name": "Void Illusion (computed outside PoB)", "dps": 12199.5, "share": 0.0464}]}
    assert run_module.damage_source("Ritualist", QUEEN, final) == (None, "Ritualist")
    note, label = run_module.damage_source("Ritualist", "Shadow Illusion", final)  # (another main: said as before, by the source's own name)
    assert label.endswith("damage mostly from Queens Procession (95%)") and note.startswith("WARNING")


def test_a_required_skill_is_credited_with_its_own_added_damage():
    assert involvement.is_main(QUEEN, SWARM) and involvement.is_main("Queen\u2019s Procession", SWARM)
    assert involvement.weight_of(QUEEN, {}, SWARM) == (1.0, "the main skill's own damage")
    assert involvement.weight_of(QUEEN, {}, "Void Illusion (computed outside PoB)")[0] == 0.0


def test_the_share_table_has_one_row_for_the_skill():
    rows = [{"name": n, "dps": dps, "weight": involvement.weight_of(QUEEN, {}, n)[0]} for n, dps in ((SWARM, 900.0), (QUEEN, 100.0))]
    table = involvement.skill_table(rows, [QUEEN])
    assert [(x["skill"], x["dps"]) for x in table["rows"]] == [(QUEEN, 1000.0)]


# --- U222: the time presses take is given back on the main's whole entry, so it is taken off the whole entry ------------------------------
HYENAS = "Cackling Companions"


def _scored(count_scale=1.0, busy=1.0, given_back=True, count=1, walk=1.0, ailment=0.0):
    """The Objective of POE2T38588's build: a main of ten minions (entry_scales), PoB's row for one, `busy` of the fight pressed away, and
    the ledger's scale on the main's entries (1 + busy where its damage needs no casts)."""
    o = objective.Objective.__new__(objective.Objective)
    back = 1.0 + busy if given_back else 1.0
    vars(o).update(base_full=True, added_dps=0.0, life_factor=1.0, uptime_factor=1.0, on_death=set(), whole_scales={}, main_entry=HYENAS, cull_scale=1.0,
                   entry_scales={HYENAS: count_scale}, press_busy=busy, glory_busy=0.0, upkeep_busy=0.0,
                   moving_scales={(HYENAS, None): walk} if walk != 1.0 else {},
                   press_scales={HYENAS: back, models.press_key("Best Ignite DPS", HYENAS): back} if given_back else {})
    rows = [{"name": HYENAS, "dps": 57.374, "count": count}] + ([{"name": "Best Ignite DPS", "source": HYENAS, "dps": ailment, "count": 1}] if ailment else [])
    return o, {"FullDPS": 57.374 * count + ailment, "Minion.CombinedDPS": 57.374 + ailment, "SkillDPS": rows}


@pytest.mark.parametrize("scale, count, walk, ailment", [(10.0, 1, 1.0, 0.0), (1.0, 1, 1.0, 0.0), (0.5, 1, 1.0, 0.0), (0.0, 1, 1.0, 0.0),
                                                         (1.0, 7, 1.0, 0.0), (10.0, 1, 0.8, 0.0), (10.0, 1, 1.0, 20.0)])
@pytest.mark.parametrize("busy", [0.0, 0.3, 1.0])
def test_a_main_that_needs_no_casts_reads_the_same_however_much_is_pressed(scale, count, walk, ailment, busy):
    o, stats = _scored(scale, busy, count=count, walk=walk, ailment=ailment)
    assert o.dps(stats) == pytest.approx(57.374 * scale * count * walk + ailment, abs=1e-6)
    if not ailment:  # (dps_sources and the share table read one entry at a time)
        row = stats["SkillDPS"][0]
        shown = row["dps"] * count * scale * (1.0 + busy) - objective.busy_back(o, row)
        assert shown == pytest.approx(57.374 * scale * count)


@pytest.mark.parametrize("busy", [0.3, 1.0])
def test_a_main_that_loses_the_time_loses_it_on_every_minion(busy):
    o, stats = _scored(10.0, busy, given_back=False)
    assert o.dps(stats) == pytest.approx(573.74 * (1.0 - busy), abs=1e-6)


def test_the_switch_puts_the_old_count_back(monkeypatch):
    monkeypatch.setattr(objective, "BUSY_OWN_SCALE", False)
    o, stats = _scored(10.0, 1.0)
    assert o.dps(stats) == pytest.approx(57.374 * 19)  # (1,090.1, what POE2T38588 showed)
    assert objective.busy_back(o, stats["SkillDPS"][0]) == pytest.approx(57.374)


# A required passive that two paths lead to: the finish's last look took both ----------------------------------------------------------

START, KEYSTONE, GOOD = 0, 5, 9
#   start - 1 - 2 - KEYSTONE - 4 - 3 - start   (two paths of two)      start - 8 - GOOD
LINKS = {(START, 1), (1, 2), (2, KEYSTONE), (KEYSTONE, 4), (4, 3), (3, START), (START, 8), (8, GOOD)}


class RingBuild:
    """A small tree with Path of Building's rules: a removal takes along what it cuts off from the start, an addition its shortest path."""

    def __init__(self, nodes, points, worth):
        self.nodes, self.points, self.worth, self.stats = set(nodes), points, worth, {}

    score = property(lambda self: self.worth_of(self.nodes))

    def worth_of(self, nodes):
        return sum(self.worth.get(n, 0.0) for n in nodes)

    @staticmethod
    def near(node):
        return [b if a == node else a for a, b in sorted(LINKS) if node in (a, b)]

    def reached(self, nodes):
        seen, todo = {START}, [START]
        while todo:
            for n in self.near(todo.pop()):
                if n in nodes and n not in seen:
                    seen.add(n)
                    todo.append(n)
        return seen - {START}

    locked = ()

    def call(self, name):
        if name == "lockedPassives":
            return {"ids": sorted(self.locked)}
        assert name == "allocatedNodes"
        return {"nodes": [{"id": n, "depends": sorted(self.nodes - self.reached(self.nodes - {n}))} for n in sorted(self.nodes)]}

    def node_deltas(self, cases):
        return [(self.worth_of(self.reached(self.nodes - set(case["remove"]))), {}) for case in cases]

    def allocate(self, add=(), remove=(), attribute=None):
        self.nodes = self.reached(self.nodes - set(remove))
        for target in add:
            paths = [[n] for n in (START, *sorted(self.nodes))] if target not in self.nodes else []
            while paths and paths[0][-1] != target:
                path = paths.pop(0)
                paths += [[*path, n] for n in self.near(path[-1]) if n not in path]
            self.nodes |= set(paths[0]) - {START} if paths else set()

    def snapshot(self):
        return set(self.nodes)

    def restore(self, snap):
        self.nodes = set(snap)


class RingTree:
    """The real Tree's own steps on that tree; growing takes the good passive when its path fits."""

    protected, held, take_out, kick = Tree.protected, Tree.held, Tree.take_out, Tree.kick
    branches, weakest_branches, remove_branch, recap_removed = Tree.branches, Tree.weakest_branches, Tree.remove_branch, Tree.recap_removed
    clear_variant, trim_to_budget = Tree.clear_variant, Tree.trim_to_budget
    allocated, way_round, reach, allocate_required, ascendancy = Tree.allocated, Tree.way_round, Tree.reach, Tree.allocate_required, None
    forbidden, class_name = frozenset(), "Monk"

    def __init__(self, build, required=(), sources=()):
        self.build, self.required, self.sources, self.attribute = build, set(required), set(sources), None
        self.checkpoint, self.resolve, self.candidates, self.round, self.allocations_since_full = None, None, {}, 0, 0

    def points_left(self):
        return self.build.points - len(self.build.nodes)

    def grow(self, deadline):
        if GOOD not in self.build.nodes and self.points_left() >= 2:
            self.build.allocate(add=[GOOD])

    def quick_fill(self, deadline, rank=40):
        for n in (1, 2, 3, 4):
            if self.points_left() > 0 and n in self.build.reached(self.build.nodes | {n}):
                self.build.nodes.add(n)

    def repair_floors(self, deadline, short):
        pass

    def attributes_round(self):
        return False

    def shortfall(self):
        return 0.0  # (as in the game: no shortfall names a required passive that is missing)


def _ring(**held):
    build = RingBuild({1, 2, 3, 4, KEYSTONE}, 5, {GOOD: 1.0})
    return SimpleNamespace(build=build, tree=RingTree(build, **held))


def test_each_path_alone_may_go_and_both_together_cut_the_passive_off():
    search = _ring(required=[KEYSTONE])
    assert {n for branch in search.tree.branches() for n in branch} == {1, 2, 3, 4}  # (every step of both paths, one at a time)
    assert not search.tree.remove_branch(frozenset({1, 2})) and search.build.nodes == {3, 4, KEYSTONE}
    assert search.tree.remove_branch(frozenset({3, 4})) and search.build.nodes in ({1, 2, KEYSTONE}, {3, 4, KEYSTONE})


def _regrow(tree):
    tree.clear_variant("weak:4")


def _kick(tree):
    tree.rng = random.Random(1)
    tree.kick(4)


def _over_budget(tree):
    tree.build.points, tree.build.worth = 3, {2: 0.1, 4: 0.1}  # (the first step of each path is the weakest)
    tree.trim_to_budget()


@pytest.mark.parametrize("step", [_regrow, _kick, _over_budget])
def test_no_step_that_takes_several_branches_from_one_list_cuts_it_off(step):
    search = _ring(required=[KEYSTONE])
    step(search.tree)
    assert KEYSTONE in search.build.nodes and len(search.build.nodes) == 3  # (one of its two paths is left)


@pytest.mark.parametrize("held", [{"required": [KEYSTONE]}, {"sources": [KEYSTONE]}])
def test_the_last_look_keeps_a_required_passive_that_two_paths_lead_to(held):
    search = _ring(**held)
    assert last_look.dead_passives(search, clock.now() + 60)
    assert KEYSTONE in search.build.nodes and GOOD in search.build.nodes  # (one path was enough; the other one's points went to the good one)
    assert len(search.build.nodes) == 5 and search.last_look_rows[0]["kept"]
    assert "a required passive's path first" in last_look.told(search.last_look_rows)


def test_a_round_that_ends_without_a_required_passive_is_not_kept(monkeypatch):
    monkeypatch.setattr(RingTree, "take_out", lambda self, branch: self.build.allocate(remove=sorted(branch)))
    search = _ring(required=[KEYSTONE])
    assert not last_look.dead_passives(search, clock.now() + 60)
    assert search.build.nodes == {1, 2, 3, 4, KEYSTONE} and not search.last_look_rows[0]["kept"]
    assert "a required passive went missing (put back)" in last_look.told(search.last_look_rows)


def test_a_passive_that_is_not_required_may_go_with_both_its_paths():
    search = _ring()
    assert last_look.dead_passives(search, clock.now() + 60)
    assert GOOD in search.build.nodes and "required" not in last_look.told(search.last_look_rows)


@pytest.mark.parametrize("gone", [True, False])
def test_the_finish_puts_a_required_passive_back_and_says_it(gone):
    trimmed = []
    search = SimpleNamespace(problems=[], tree=SimpleNamespace(ensure_required=lambda: gone, trim_to_budget=lambda: trimmed.append(1)))
    assert inner.Search.ensure_required_passives(search) is gone and inner.Search.ensure_required_passives(search) is gone
    assert len(search.problems) == gone and len(trimmed) == 2 * gone  # (said once)


# Lines of the live tree that start with a list bullet (U216) ---------------------------------------------------------------------------

# PoB's rules and our models' patterns are written without the bullet, so such a line is lost unless something expects it. Who reads each
# (the rest: a ledger entry, asked below). A line that is new here has no reader yet: write one, or name why none is needed.
BULLETS_READ = {
    "Hollow Palm Technique": "engine/bridge.lua joins the keystone's lines without their bullets (tests/test_engine_hollow_palm.py)",
    "Target: Cadigan's Forge": "builder/preview/infiltrator.py, by the passive's name; its Reservation: bridge.nodeGrantNoReservation",
}
# (3 until MISSING13's U225, a8d2a24ba: the Slams' 25% additional Aftershock has a model now, missing13.overgrown_totem)
BULLETS_OPEN = {"Tawhoa's Overgrowth": 2}  # (an Overgrown Totem's Fissures and Strikes: said in U225's row, not counted)


def test_every_bulleted_line_of_the_live_tree_has_a_reader():
    import json
    import re

    from builder import ledger
    from builder.pob import tree10

    path = tree10.GGG_TREE_DIR / tree10.source_10() / "data.json"
    if not path.is_file():
        pytest.skip("the tree's export is not in data/ggg-tree (data/ is not committed)")
    data, unread, seen = json.loads(path.read_text(encoding="utf-8")), {}, 0
    for node in [*data["nodes"].values(), *data["skillOverrides"].values()]:
        for line in "\n".join(node.get("stats") or []).split("\n"):
            line = re.sub(r"\[(?:[^\]|]*\|)?([^\]]*)\]", r"\1", line)  # ("[Attack|Attacks]" reads "Attacks")
            if not re.match("\\s*[\u2022\u25cf\u25e6\u2023\u2043\u00b7\u25aa]", line):
                continue
            seen += 1
            if node["name"] not in BULLETS_READ and ledger.translate(line, tree=True) is None and ledger.model_entry(line) is None:
                unread.setdefault(node["name"], []).append(line)
    assert seen >= 30
    assert {name: len(lines) for name, lines in unread.items()} == BULLETS_OPEN, unread


# --- A67-662: the way to a required passive goes round what the request bans -------------------------------------------------------

def _banning(*banned, links=None, names=None, required=("Wanted",), held=()):
    """A ring tree whose request bans passives and requires one by its name."""
    tree = _ring().tree
    tree.build.nodes = set(held)
    links = links or LINKS
    ids = {n for pair in links for n in pair}
    nodes = {i: {"id": i, "name": (names or {KEYSTONE: "Wanted"}).get(i, f"n{i}"), "type": "ClassStart" if i == START else "Normal",
                 "linked": sorted(b if a == i else a for a, b in links if i in (a, b))} for i in ids}

    def distances(class_name):
        far, todo = {START: 0}, [START]
        while todo:
            at = todo.pop(0)
            for n in nodes[at]["linked"]:
                if n not in far:
                    far[n] = far[at] + 1
                    todo.append(n)
        return far
    tree.ctx = SimpleNamespace(nodes=nodes, data=SimpleNamespace(tree={"classes": [{"name": "Monk", "startNode": START}]}),
                               node_as=lambda node, *_: node, main_tree_distances=distances)
    tree.forbidden, tree.required_names = frozenset(banned), set(required)
    return tree


@pytest.mark.parametrize("banned, way", [((), {1, 2, KEYSTONE}), ((3,), {1, 2, KEYSTONE}), ((2,), {3, 4, KEYSTONE}), ((1,), {3, 4, KEYSTONE}),
                                         ((1, 3), {1, 2, KEYSTONE})])
def test_the_way_to_a_required_passive_avoids_banned_ones(banned, way):
    """(POE2T37533: the shortest way took a banned passive though another way was there; with none left the short one stays, and the
    checks say the ban is broken)"""
    tree = _banning(*banned)
    assert tree.allocate_required("Monk") == [] and tree.build.nodes == way and tree.required == {KEYSTONE}


def test_the_way_round_a_ban_skips_passives_that_are_still_locked():
    """(MISSING13, U233; POE2T37535: a way laid through a passive the Oracle alone can take was joined by Path of Building's own short
    one, over the ban) The way through it is no way; the next longer one is taken."""
    links = {(START, 1), (1, KEYSTONE), (START, 2), (2, KEYSTONE), (START, 3), (3, 4), (4, KEYSTONE)}
    for locked, way in (((), {2, KEYSTONE}), ((2,), {3, 4, KEYSTONE})):
        tree = _banning(1, links=links)
        tree.build.near = lambda node: [b if a == node else a for a, b in sorted(links) if node in (a, b)]
        tree.build.locked = locked
        assert tree.allocate_required("Monk") == [] and tree.build.nodes == way


def test_a_required_passive_put_back_goes_round_a_banned_one_too():
    tree = _banning(1, held={3, 4, KEYSTONE})
    tree.required.add(KEYSTONE)
    assert tree.take_out({3, 4, KEYSTONE}) and tree.build.nodes == {3, 4, KEYSTONE}


def test_of_two_passives_of_one_name_the_one_with_a_free_way_is_taken():
    links = {(START, 1), (1, 2), (START, 8), (8, 9), (9, 10)}  # (the nearer "Wanted" hangs behind the banned passive alone)
    names = {2: "Wanted", 10: "Wanted"}
    free, barred = _banning(links=links, names=names), _banning(1, links=links, names=names)
    for tree in (free, barred):
        tree.build.near = lambda node: [b if a == node else a for a, b in sorted(links) if node in (a, b)]
        assert tree.allocate_required("Monk") == []
    assert free.required == {2} and barred.required == {10} and barred.build.nodes == {8, 9, 10}


def test_a_request_without_bans_asks_nothing_more_of_path_of_building():
    tree, asked = _banning(), []
    tree.build.call = lambda name, plain=tree.build.call: asked.append(name) or plain(name)
    tree.allocate_required("Monk")
    assert asked == []


# --- U214: your own Souls are eaten where the boss's Life opens a Weakness --------------------------------------------------------

def _souls(monkeypatch, hits, fight, on_map=False, share=0.41):
    from builder.search import assumptions, bosses, conditions, missing4

    lines = ["Eat a Soul when you Hit an enemy with an Open Weakness", "Reveal Weaknesses against Rare and Unique enemies"]
    answers = {"sourceLines": {"lines": [{"text": x} for x in lines]}, "getConfig": {"input": {}},
               "stats": {"Speed": hits, "HitChance": 100, "FullDPS": bosses.PRESETS[bosses.DEFAULT].life / fight}}
    a = assumptions.Assumptions(SimpleNamespace(call=lambda name, **kw: dict(answers[name])))
    monkeypatch.setattr(a, "main_skill", lambda: None)
    monkeypatch.setattr(conditions, "open_weakness_up", lambda build: (share, "read"))
    monkeypatch.setattr(missing4, "map_facts", lambda build: {"rare_time": 0.5} if on_map else None)
    note = a.soul_eater()[1][0]
    return float(note["value"].split()[0]), note["basis"]


def test_your_own_souls_follow_the_bosss_life_as_the_squires_do(monkeypatch):
    from builder.search import assumptions, squire

    souls, basis = _souls(monkeypatch, 8.0, 60.0)
    pieces = [assumptions.soul_eater_average(60.0, spans, 8.0, 0.0) for spans in squire.open_stretches(60.0, 0.41)]
    even = [assumptions.soul_eater_average(60.0, assumptions.even_segments(60.0, 0.41, k), 8.0, 0.0) for k in (3, 4)]
    assert souls == pytest.approx(sum(pieces) / 2, abs=0.06) and 1.0 < sum(even) / 2 - souls < 8.0  # (an OVERCOUNT before)
    assert "three marked pieces" in basis and "Olroth" in basis and "even spacing" not in basis


def test_on_a_map_the_spacing_stays_even(monkeypatch):
    from builder.search import assumptions

    souls, basis = _souls(monkeypatch, 8.0, 60.0, on_map=True)
    even = [assumptions.soul_eater_average(1800.0, assumptions.even_segments(1800.0, 0.41, k), 8.0, 0.0) for k in (3, 4)]
    assert souls == pytest.approx(sum(even) / 2, abs=0.06) and "even spacing assumed" in basis
