"""Report links a site has stopped showing to the public.

OWHA (owha.on.ca) stopped showing its RAMP gamesheets in December 2026: every
https://www.owha.on.ca/division/<cat>/<div>/gamesheet/<game> now sends the browser to the home page,
for old and new games alike, while other RAMP sites (owhlu22elite.ca) still show theirs. A "Found"
with such a link opens the OWHA home page (header 2308556, 12 Dec 2026).

After a search, `apply` checks once (cached 30 minutes) whether the site still shows gamesheets. If
it doesn't, each OWHA gamesheet answer becomes a note pointing at the division's games page, where
the game is listed by its number with the score, and a "Found" becomes "Pick one". When OWHA shows
gamesheets again, the next check finds it and the links come back by themselves.
"""
from __future__ import annotations
import re, time

OWHA = re.compile(r"^https?://(?:www\.)?owha\.on\.ca/division/(\d+)/(\d+)/gamesheet/(\d+)", re.I)
TTL = 1800
_STATE: dict[str, tuple[float, bool]] = {}


async def _redirects_home(url: str) -> bool:
    """True when the page answers with a redirect to the site's home page."""
    import httpx
    from .fetch import UA
    async with httpx.AsyncClient(follow_redirects=False, timeout=10, headers={"User-Agent": UA}) as c:
        r = await c.get(url)
    if r.status_code not in (301, 302, 303, 307, 308):
        return False
    loc = r.headers.get("location", "")
    return re.sub(r"^https?://(?:www\.)?owha\.on\.ca", "", loc).strip("/") == ""


async def owha_hidden(sample: str) -> bool:
    t, hidden = _STATE.get("owha", (0.0, False))
    if time.time() - t < TTL:
        return hidden
    try:
        hidden = await _redirects_home(sample)
    except Exception:
        hidden = _STATE.get("owha", (0.0, False))[1]     # can't tell: keep the last answer
    _STATE["owha"] = (time.time(), hidden)
    return hidden


def _rewrite(o: dict) -> bool:
    m = OWHA.match(str(o.get("url") or ""))
    if not m:
        return False
    cat, div, gid = m.groups()
    score = f", {o['home']} {o['score'].replace('-', '–')} {o['away']}" if o.get("score") and o.get("home") and o.get("away") else ""
    o.update(report_url=o["url"], url=f"https://www.owha.on.ca/division/{cat}/{div}/games", kind="schedule",
             blocked="owha.on.ca", hidden=True, confidence=min(float(o.get("confidence") or 0.5), 0.5),
             message=(f"OWHA no longer shows gamesheets to the public: the game's link opens its home page. "
                      f"The game is #{gid} on the division's games page{score}."))
    return True


async def apply(result: dict) -> dict:
    auto = (result or {}).get("auto") or {}
    objs = [o for o in [auto.get("best"), *(auto.get("candidates") or [])] if isinstance(o, dict)]
    owha = [o for o in objs if OWHA.match(str(o.get("url") or ""))]
    if not owha or not await owha_hidden(owha[0]["url"]):
        return result
    best = auto.get("best")
    best_hidden = isinstance(best, dict) and bool(OWHA.match(str(best.get("url") or "")))
    seen = set()
    for o in owha:
        if id(o) not in seen:
            seen.add(id(o))
            _rewrite(o)
    if best_hidden and auto.get("verdict") == "found":
        auto["verdict"] = "check"
        cands = auto.setdefault("candidates", [])
        if not any(c is best or c.get("report_url") == best.get("report_url") for c in cands):
            cands.insert(0, best)
        if result.get("outcome") == "found":
            result["outcome"] = "check"
        result["why"] = best["message"]
    return result
