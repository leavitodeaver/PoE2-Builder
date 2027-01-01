"""MECHD32 (10 Dec) in real PoB: the Command press-rate round's one resting point (no reference rest) and A67-63's
activeSkills call shape (levelStats takes skill names)."""
import pytest

from builder.search import models

ARCHON = "15% chance to gain Archon of Undeath when you use a Command skill"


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


def _search(engine, main: str):
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill=main, level=90))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def test_the_kept_command_rate_re_rests_at_its_own_try_on_an_archon_build(engine):
    """(MECHD32) a Skeletal Brute main with Archon of Undeath's Command line: Search.command_round (each try rested, no
    reference rest) keeps a rate that re-rests within the rest tolerance (UPKEEP_REST, 0.1%) of its own try's DPS, and
    every rate re-read after the round matches its round reading (one resting point per rate)."""
    from builder.search import inner

    search = _search(engine, "Skeletal Brute")
    build = search.build
    real = build.call

    def with_line(op, *args, **kwargs):
        got = real(op, *args, **kwargs)
        if op == "sourceLines":
            got = {**got, "lines": list(got["lines"]) + [{"text": ARCHON, "source": "tree:archon23"}]}
        return got

    build.call = with_line
    try:
        for _ in range(3):
            search.settle()
        state = search.assumptions.commands
        kind = models.SKELETAL_BRUTE
        assert state["most"].get(kind, 0) > 0, state
        search.command_round(float("inf"))
        trials, most = state["trials"][kind], state["most"][kind]
        kept = state["rates"].get(kind)
        tried = trials[most if kept is None else kept] if kept != 0.0 else trials[0.0]
        again = search._guarded_rest("again", passes=inner.COMMAND_REST_PASSES)[1]
        print("PROBE trials", trials, "kept", kept, "again", again)
        assert again == pytest.approx(tried, rel=inner.UPKEEP_REST)
        for rate, dps in sorted(trials.items()):
            state["rates"][kind] = None if rate >= most else rate
            got = search._guarded_rest("re-read", passes=inner.COMMAND_REST_PASSES)[1]
            assert got == pytest.approx(dps, rel=inner.UPKEEP_REST), (rate, dps, got)
    finally:
        build.call = real


def test_cull_the_weaks_level_stats_come_by_skill_name(engine):
    """(MECHD32, AUDIT69 A67-63) the bridge's activeSkills levelStats takes skill NAMES: asked by name, Cull the Weak's
    row carries its level stats; asked by the stat id (the old call) no row does, so the random-charge chance read 0."""
    from builder.search import conditions

    search = _search(engine, "Explosive Spear")
    build = search.build
    build.call("addSkillGroup", text="Cull the Weak 20/0 1")
    named = build.call("activeSkills", levelStats=list(conditions.OWN_RANDOM_CHARGE_SKILLS))["skills"]
    by_stat = build.call("activeSkills", levelStats=[conditions.OWN_RANDOM_CHARGE_STAT])["skills"]
    row = next(r for r in named if r.get("name") == "Cull The Weak")
    print("PROBE cull", {k: v for k, v in (row.get("levelStats") or {}).items()})
    assert row.get("levelStats")
    assert not any(r.get("levelStats") for r in by_stat if r.get("name") == "Cull The Weak")


PUPPET = "25% Surpassing chance to gain a Puppet Master stack whenever you use a Command skill"


def test_own_model_commands_take_the_read_rate_and_ice_armour_is_charged(engine):
    """(MECHD32, the manager's 01:55 item (c)) Fireball with Skeletal Snipers, Brutes and Frost Mages. With a Puppet Master
    line (a command_uses reader): the Sniper's Gas Arrow is pressed at command_press_time's rate (its note says so, its
    "Command: Skeletal Sniper" that rate), Shattering Roar's hit writes no second button, and the round chooses the
    Sniper's rate. With no reader: Ice Armour is charged and a button ("Command: Skeletal Frost Mage"), Ice Bomb not."""
    from builder.search import gems as gems_module

    search = _search(engine, "Fireball")
    build = search.build
    for gem in ("Skeletal Sniper", "Skeletal Brute", "Skeletal Frost Mage"):
        build.call("addSkillGroup", text=f"{gem} 20/0 1")
    real = build.call
    line = {"on": True}

    def with_line(op, *args, **kwargs):
        got = real(op, *args, **kwargs)
        if op == "sourceLines" and line["on"]:
            got = {**got, "lines": list(got["lines"]) + [{"text": PUPPET, "source": "tree:Puppetmaster1"}]}
        return got

    build.call = with_line
    try:
        search.settle()
        search.settle()
        notes = search.assumptions.active or []
        presses = getattr(build, models.ITEM_PRESSES, None) or {}
        sniper = next(n for n in notes if str(n.get("label")).startswith("Gas Arrow"))
        print("PROBE puppet presses", {k: v[0] for k, v in presses.items()}, "sniper", sniper.get("value"),
              sniper.get("basis", "")[-300:])
        assert "Command: Shattering Roar" not in presses
        assert models.SNIPER in search.assumptions.commands["read"]
        if models.number(sniper.get("value")) > 0:
            assert models.READ_RATE_HOW in sniper["basis"]
            # (U432: shots come only from a living Sniper; the press time is still charged for the dead one, U825)
            assert 0 < sniper["uses"] <= presses["Command: Skeletal Sniper"][0] * (1 + 1e-6)
        time_note = next(n for n in notes if str(n.get("label")).startswith("Your minions' Command presses"))
        assert "Gas Arrow" in time_note["basis"] and "Ice Bomb" in time_note["basis"]
        search.command_round(float("inf"))
        state = search.assumptions.commands
        print("PROBE puppet round", state["rates"], state["trials"])
        assert models.SNIPER in state["trials"]
        line["on"] = False
        # (the round just chose 0 presses for the Frost Mages and the Brute, each a button: here each Command at its cooldown again)
        for choice in ("rates", "memo", "kept"):  # (kept: U350 carries a chosen pace over)
            (state.get(choice) or {}).clear()
        search.settle()
        search.settle()
        notes = search.assumptions.active or []
        presses = getattr(build, models.ITEM_PRESSES, None) or {}
        print("PROBE alone presses", {k: v[0] for k, v in presses.items()})
        time_note = next(n for n in notes if str(n.get("label")).startswith("Your minions' Command presses"))
        print("PROBE alone time", time_note["basis"][:300])
        assert "Ice Armour" in time_note["basis"] and "Ice Bomb" not in time_note["basis"]
        assert "Command: Skeletal Frost Mage" in gems_module.pressed_commands(build)
        assert "Command: Skeletal Frost Mage (Ice Armour)" not in presses
        assert models.SNIPER not in search.assumptions.commands["read"]
    finally:
        build.call = real
