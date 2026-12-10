"""MECHD31 (9 Dec): A66-92 in real PoB: a Fireball build with Skeletal minions and a Puppet Master line."""
import pytest

from builder.search import models

PUPPET = "25% Surpassing chance to gain a Puppet Master stack whenever you use a Command skill"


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


def test_probe_extra_command_presses_cost_fireball_its_time(engine):
    """Real PoB: Fireball the main, Skeletal Brutes / Reavers / Storm Mages beside it, a Puppet Master line. Where PoB
    keeps several minions of a kind, Assumptions.models installs the extra presses' time line on Fireball and its DPS
    falls by that share (every press, the one a cooldown too: the manager's ruling 22:43); every Command is in
    build.item_presses."""
    from dataclasses import replace

    import builder.search.models as m
    print("PROBE code", m.__file__)
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Fireball", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    for gem in ("Skeletal Brute", "Skeletal Reaver", "Skeletal Storm Mage"):
        build.call("addSkillGroup", text=f"{gem} 20/0 1")
    real = build.call

    def with_line(op, *args, **kwargs):
        got = real(op, *args, **kwargs)
        if op == "sourceLines":
            got = {**got, "lines": list(got["lines"]) + [{"text": PUPPET, "source": "tree:Puppetmaster1"}]}
        return got

    build.call = with_line
    try:
        search.settle()
        search.settle()  # (MECHD32: the read Command kinds come a models pass behind, Assumptions.command_press)
        found = [models.Skill.of(s) for s in real("activeSkills")["skills"] if not s["disabled"]]
        limits = {s.name: (s.summon or {}).get("limit") for s in found if s.summon}
        print("PROBE limits", limits)
        presses = getattr(build, models.ITEM_PRESSES, None) or {}
        print("PROBE presses", {k: v[0] for k, v in presses.items()})
        main = next(s for s in found if s.name == "Fireball")
        plain = [replace(s, summon={k: v for k, v in s.summon.items() if k != "pressRate"}) if s.summon else s
                 for s in found]
        mods, _, _ = models.command_press_time(plain, main, True, {})  # (every Command at its cooldown: the row)
        print("PROBE mods", mods)
        assert mods and mods[0]["skill"] == "Fireball"
        # (B) the search chooses each read Command's press rate for real (Search.command_round, inside press_round)
        state = search.assumptions.commands
        assert state["rates"] == {} and state["chosen_key"] is None  # (before the round: every one at its cooldown)
        search.command_round(float("inf"))
        print("PROBE choice", state["rates"], state["trials"])
        assert set(state["trials"]) == {"Skeletal Brute", "Skeletal Reaver", "Skeletal Storm Mage"}
        for kind, trials in state["trials"].items():
            most = state["most"][kind]
            assert 0.0 in trials and most in trials  # (the rows: never / at its cooldown)
            chosen = state["rates"].get(kind)
            assert (most if chosen is None else chosen) in trials
        assert state["chosen_key"] == state["key"]
        # (A) each Command pressed is a button
        from builder.search import gems as gems_module
        pressed = gems_module.pressed_commands(build)
        buttons = search.gems.buttons()
        print("PROBE buttons", buttons, pressed)
        assert all(c in buttons for c in pressed)
        assert all((f"Command: {k}" in pressed) == (state["rates"].get(k) != 0.0) for k in state["trials"])
        if mods:
            build.call = real
            real("setAssumptions", mods=[], fields=[])
            before = models.number(real("stats", fields=["TotalDPS"]).get("TotalDPS"))
            real("setAssumptions", mods=mods, fields=[])
            after = models.number(real("stats", fields=["TotalDPS"]).get("TotalDPS"))
            print("PROBE fireball dps", before, after, mods[0]["value"])
            assert before > 0 and after == pytest.approx(before * (1 + mods[0]["value"] / 100), rel=0.01)
    finally:
        build.call = real


def test_eternal_hunt_writes_its_command_press_for_the_button_cap(engine):
    """(MECHD32, AUDIT66 A66-107, an OVERCOUNT against a button cap) a Lightning Arrow build with an Azmerian Wolf and no
    command_uses reader: Eternal Hunt pressed (its note above 0) is a "Command: Azmerian Wolf" press and a button."""
    from builder.request.schema import BuildRequest
    from builder.search import gems as gems_module
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", ascendancies=["Deadeye"], level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    build.call("setGroup", gems=[{"name": "Azmerian Wolf", "support": False, "level": 20, "quality": 0, "enabled": True}])
    search.settle()
    note = next(n for n in search.assumptions.active or [] if str(n.get("label")).startswith("Eternal Hunt"))
    presses = getattr(build, models.ITEM_PRESSES, None) or {}
    print("PROBE hunt", note.get("value"), {k: v[0] for k, v in presses.items()})
    if models.number(note.get("value")) > 0:
        assert presses["Command: Azmerian Wolf"][0] == pytest.approx(note["uses"])
        assert "Command: Azmerian Wolf" in gems_module.pressed_commands(build)
        assert "Command: Azmerian Wolf" in search.gems.buttons()
    else:  # (a net loss: not pressed, no button)
        assert "Command: Azmerian Wolf" not in gems_module.pressed_commands(build)
