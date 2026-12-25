"""MISSING6, U126: a loaded build's own Culling thresholds go into Path of Building's game constants (bridge.cullFromXml), run in plain Lua."""


def test_a_load_puts_the_builds_culling_thresholds_in_place():
    from builder import ROOT
    from builder.pob import engine
    from builder.pob.lua import LuaState

    text = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    code = text[text.index("function bridge.cullFromXml"):text.index("function bridge.loadXml")]
    state = LuaState(engine.POB_DIR / "runtime")
    try:
        said = state.run("bridge = { pobCull = { } } "
                         "data = { gameConstants = { CullingStrikeUniqueThreshold = 5, CullingStrikeNormalThreshold = 30, "
                         "CullingStrikeMagicThreshold = 20, CullingStrikeRareThreshold = 10 } }\n" + code + """
local function now()
	local g = data.gameConstants
	return table.concat({ g.CullingStrikeUniqueThreshold, g.CullingStrikeNormalThreshold, g.CullingStrikeRareThreshold }, " ")
end
local out = { }
local function load(xml) bridge.cullFromXml(xml) out[#out + 1] = now() end
load('<Config activeConfigSet="2"><ConfigSet title="a" id="1"><Input name="cullingStrikeUniqueThreshold" number="1"/></ConfigSet>'
	.. '<ConfigSet title="b" id="2"><Input name="enemySpeed" number="510"/><Input number="4.6086" name="cullingStrikeUniqueThreshold"/></ConfigSet></Config>')
load('<Config activeConfigSet="1"><ConfigSet id="1" title="m"><Input name="cullingStrikeNormalThreshold" number="27.5"/>'
	.. '<Input name="cullingStrikeRareThreshold" number="27.5"/></ConfigSet></Config>')
load('<Config activeConfigSet="1"><ConfigSet id="1" title="pasted"><Input name="enemySpeed" number="510"/></ConfigSet></Config>')
return table.concat(out, "|")
""", "=cull")
    finally:
        state.close()
    # the boss's; then a map's (the boss's put back to PoB's 5); then a code without any leaves them
    assert said[0].decode() == "4.6086 30 10|5 27.5 27.5|5 27.5 27.5"
