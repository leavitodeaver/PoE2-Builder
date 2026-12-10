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
    falls by that share; every Command is in build.item_presses."""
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
        found = [models.Skill.of(s) for s in real("activeSkills")["skills"] if not s["disabled"]]
        limits = {s.name: (s.summon or {}).get("limit") for s in found if s.summon}
        print("PROBE limits", limits)
        presses = getattr(build, models.ITEM_PRESSES, None) or {}
        print("PROBE presses", {k: v[0] for k, v in presses.items()})
        assert any(k.startswith("Command: Skeletal") for k in presses)
        note = next((n for n in search.assumptions.active
                     if n.get("label") == "Your extra Command presses (several minions of a kind in turn)*"), None)
        print("PROBE note", note)
        main = next(s for s in found if s.name == "Fireball")
        mods, _, _ = models.command_press_time(found, main, True, {})
        several = any(models.command_rate(s, k, *c[1:])[0] > models.command_rate(s, k, *c[1:])[1] + 1e-12
                      for s in found for k, cs in models.COMMANDS.items() if k in s.name for c in cs)
        print("PROBE several", several, mods)
        assert bool(note) == bool(mods) == several
        if not mods:  # (PoB keeps one of each: the time line's reach checked with four Brutes)
            from dataclasses import replace
            found4 = [replace(s, summon={**s.summon, "limit": 4}) if s.summon and "Brute" in s.name else s for s in found]
            mods, _, _ = models.command_press_time(found4, main, True, {})
        assert mods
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
