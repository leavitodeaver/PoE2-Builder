"""One lookup as the trade site's own page sends it: the script both windows run in the view (windows.py, linux.py).

Plain standard library: linux.py runs in the system's own Python.
"""

import os

# What the tool reads of an answer besides its text: the site's pace and its refusals
ANSWER_HEADERS = ("Retry-After", "Cf-Mitigated", "X-Rate-Limit-Policy", "X-Rate-Limit-Rules",
                  *(f"X-Rate-Limit-{rule}{end}" for rule in ("Ip", "Account", "Client") for end in ("", "-State")))
TRADE = os.environ.get("POE2_TRADE_SITE", "https://www.pathofexile.com")  # (a stand-in's address in tests)
ONLY_LOCAL = os.environ.get("POE2_WINDOW_ONLY_LOCAL") == "1"  # tests: the trade site's view reaches 127.0.0.1 and nothing else

ASK = """(() => {
  if (location.origin !== %(origin)s) return "elsewhere";
  const box = (window.__poe2builder ||= {});
  fetch(%(path)s, %(how)s).then(async (r) => {
    const headers = {};
    for (const name of %(names)s) { const v = r.headers.get(name); if (v !== null) headers[name] = v; }
    box[%(id)d] = { status: r.status, headers, body: await r.text() };
  }).catch((e) => { box[%(id)d] = { error: "the trade site couldn't be reached (" + e.message + ")" }; });
  return "asked";
})()"""
LOOK = """(() => { const box = window.__poe2builder; if (!box || !box[%(id)d]) return null;
  const found = box[%(id)d]; delete box[%(id)d]; return found; })()"""


def state_of(address: str, status: int, loaded: bool = True) -> str:
    """What a page of the view is: the site itself ("open"), its check ("check": a 403), another page such as a sign-in
    elsewhere ("elsewhere"), or none ("unreachable")."""
    own = address == TRADE or address.startswith(TRADE + "/")
    if own and status == 403:
        return "check"
    if own and loaded and status == 200:
        return "open"
    return "elsewhere" if loaded and not own else "unreachable"
