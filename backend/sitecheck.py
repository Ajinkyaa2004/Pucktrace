"""Report links a site has stopped showing to the public.

OWHA (owha.on.ca) stopped showing its RAMP gamesheets in December 2026: every
https://www.owha.on.ca/division/<cat>/<div>/gamesheet/<game> now sends the browser to the home page,
for old and new games alike. A "Found" with such a link opens the OWHA home page (header 2308556,
12 Dec 2026).

RAMP numbers its games once for all its sites, and OWHA's own U22 league site still shows any of
them: https://www.owhlu22elite.ca/division/1594/14813/game/view/<game> has the score by period, the
goals and the penalties (the analysts have used it since 12 December; checked on seven games on
26 Dec 2026, teams, date and score all as OWHA lists them). Its page heading always says "Under 22".

After a search, `apply` checks once (cached 30 minutes) whether OWHA shows gamesheets. If it
doesn't, each OWHA answer gets that page's link, with OWHA's own links beside it. When OWHA shows
gamesheets again, the next check finds it and its links come back by themselves.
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


MIRROR = "https://www.owhlu22elite.ca/division/1594/14813/game/view/{gid}"


def _rewrite(o: dict) -> bool:
    m = OWHA.match(str(o.get("url") or ""))
    if not m:
        return False
    cat, div, gid = m.groups()
    o.update(report_url=o["url"], games_url=f"https://www.owha.on.ca/division/{cat}/{div}/games", url=MIRROR.format(gid=gid), site="owhlu22elite.ca",
             mirror=True, message=(f"OWHA hides its gamesheets from the public, so this opens the same game (#{gid}) on OWHA's U22 Elite site. "
                                   "Its page heading always says Under 22."))
    return True


async def apply(result: dict) -> dict:
    auto = (result or {}).get("auto") or {}
    objs = [o for o in [auto.get("best"), *(auto.get("candidates") or [])] if isinstance(o, dict)]
    owha = [o for o in objs if OWHA.match(str(o.get("url") or ""))]
    if not owha or not await owha_hidden(owha[0]["url"]):
        return result
    seen = set()
    for o in owha:
        if id(o) not in seen:
            seen.add(id(o))
            _rewrite(o)
    if (auto.get("best") or {}).get("mirror") and "owha.on.ca" in str(result.get("why") or ""):
        result["why"] = result["why"].replace("owha.on.ca", "owhlu22elite.ca")
    return result
