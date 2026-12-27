"""MECHB81 (real PoB): the bridge's activeSkills marks a support-granted skill (RESEARCH73 R73-5: six supports exclude
them) and rate_presses reads activeSkills' triggered flag (MECHB80's wider finding)."""
from __future__ import annotations

from tests.test_gem41 import engine  # noqa: F401


def test_concussive_runes_shockwave_is_marked_granted_by_a_support(engine):
    from builder.request.schema import BuildRequest
    from builder.search import assumptions, models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("addSkillGroup", text="Boneshatter 20/0 1\nConcussive Runes 1/0 1")
    skills = build.call("activeSkills")["skills"]
    # (E0: the live 1.0.1 data holds the shockwave itself, skill id ConcussiveRunesPlayer, named "Concussive Runes" like its
    # support, so the bridge's own "Runic Shockwave" is skipped: known by its id, models.is_wave)
    shockwave = [s for s in skills if models.is_wave(models.Skill.of(s))]
    assert shockwave and all(s.get("grantedBySupport") for s in shockwave)
    assert all(s.get("triggered") for s in shockwave)  # (typed Triggered: rate_presses never charges it as a press)
    assert not any(s.get("grantedBySupport") for s in skills if s["name"] == "Boneshatter")
    granted = assumptions.support_granted(build)
    assert any(name == shockwave[0]["name"] for _, name in granted)
