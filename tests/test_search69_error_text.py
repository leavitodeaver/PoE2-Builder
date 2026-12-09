"""SEARCH69 (COV76's bt1 (c) via the manager 9 Dec 05:37): a failed finalize's note keeps the error's first message line
with its last, so a Lua error's own message isn't lost to the dispatcher frame it ends on. Pure."""
from builder.search.run import error_text

LUA = """engine/bridge.lua:4120: attempt to index a nil value (field 'mainSkill')
stack traceback:
\t[C]: in function 'error'
\tengine/bridge.lua:10353: in function <engine/bridge.lua:10340>"""
PY = """Traceback (most recent call last):
  File "x.py", line 3, in <module>
    f()
TypeError: '>' not supported between instances of 'str' and 'int'"""


def test_a_lua_error_keeps_its_message():
    text = error_text(LUA)
    assert text.startswith("engine/bridge.lua:4120: attempt to index a nil value")
    assert text.endswith("engine/bridge.lua:10353: in function <engine/bridge.lua:10340>")


def test_a_python_traceback_keeps_its_exception_line():
    assert error_text(PY) == ("TypeError: '>' not supported between instances of 'str' and 'int'")


def test_one_line_and_the_limit():
    assert error_text("boom") == "boom"
    assert error_text("x" * 500, 200) == "x" * 200
    assert error_text("") == ""
