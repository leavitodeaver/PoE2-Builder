"""MECHB81 (RESEARCH73 R73-5): the supports that exclude support-granted skills never take one as their source."""


def test_static_shocks_never_takes_a_support_granted_skill_as_a_source():
    """(MECHB81, RESEARCH73 R73-5) Static Shocks excludes support-granted skills (ExcludedActiveSkillTypes
    SkillGrantedBySupport): Concussive Runes' Runic Shockwave beside Boneshatter is no Shock source of it."""
    from types import SimpleNamespace

    from builder.search import assumptions, models

    skills = [{"name": "Boneshatter"}, {"name": "Runic Shockwave"}, {"name": models.STATIC_SHOCKS}]
    rows = {1: {"name": "Boneshatter", "speed": 1.0, "ShockChancePerHit": 50.0},
            2: {"name": "Runic Shockwave", "speed": 0.5, "ShockChancePerHit": 100.0},
            3: {"name": models.STATIC_SHOCKS, "duration": 4.0, "AverageHit": 100.0}}

    def call(method, **kw):
        if method == "useRates":
            return {"rates": [rows[kw["actives"][0]]]}
        if method == "groups":
            return {"mainSocketGroup": 9}
        if method == "activeSkills":
            return {"skills": [{"group": 1, "name": "Runic Shockwave", "grantedBySupport": True},
                               {"group": 1, "name": "Boneshatter"}]}
        return {"SkillDPS": []}

    build = SimpleNamespace(call=call, groups=lambda: [{"index": 1, "enabled": True, "skills": skills, "fullDPS": True}],
                            objective=SimpleNamespace(press_scales={}, busy=lambda: 0.0))
    seen = []
    real = models.static_shocks_model
    try:
        models.static_shocks_model = lambda parts: (seen.extend(parts), (0.0, []))[1]
        assumptions.static_shocks(build, None)
    finally:
        models.static_shocks_model = real
    assert [s[0] for s in seen[0]["sources"]] == ["Boneshatter"]
