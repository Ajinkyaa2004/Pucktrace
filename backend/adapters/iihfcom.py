"""IIHF championships on the new iihf.com (from Dec 2026): each event has a games page,
    https://www.iihf.com/tournaments/2027/2027-iihf-wm20-ia/games
whose game cards carry the teams, the local date and time with its UTC offset, and the game page,
    https://www.iihf.com/tournaments/2027/2027-iihf-wm20-ia/games/2-hun-den
which is the report the analysts link (overview, play by play, lineups).

The event is worked out from Hudl's competition name:
    World Championship U20 Division I A  ->  {year}-iihf-wm20-ia      (II B -> wm20-iib, III A -> wm20-iiia)
    World Championship U18 Women Div. I B ->  {year}-iihf-ww18-ib
    World Championship Division III       ->  {year}-iihf-wm-iii, -iiia, -iiib (whichever has the game)
The top divisions have their own names (iihf-world-junior-championship-2027 ...). An event belongs
to the year of its end, so a December game is also looked for in next year's event.
Not covered: Continental Cup, European Cup of Nations, Asia championships (no event names known)."""
from __future__ import annotations
import datetime, html, re
from ..fetch import get_text
from .base import Adapter, score_candidate

BASE = "https://www.iihf.com"
GAMES = BASE + "/tournaments/{year}/{slug}/games"
CARD = re.compile(r'<a aria-label="([^"]+)"[^>]*?href="(/tournaments/\d{4}/[\w-]+/games/[\w-]+)"')
# "Hungary vs Denmark, Final 1–4, 6 December 16:00 UTC+1, Preliminary Round, Budapest / Vasas Icecenter"
LABEL = re.compile(r"^(?P<home>.+?) vs (?P<away>.+?), (?:(?P<state>Final(?: OT| SO| GWS)?|Live)[^,]*?(?P<hs>\d+)\s*[–-]\s*(?P<as>\d+), )?"
                   r"(?P<day>\d{1,2}) (?P<month>[A-Z][a-z]+) (?P<hm>\d{1,2}:\d{2}) UTC(?P<off>[+-]\d{1,2}(?::?\d{2})?)?")
MONTHS = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August",
                                       "September", "October", "November", "December"], 1)}
ROMAN = {"I": "i", "II": "ii", "III": "iii", "IV": "iv"}
TOP = {  # top divisions: their own event names
    "wm": "iihf-world-championship-{year}-germany", "ww": "{year}-iihf-womens-worlds",
    "wm20": "iihf-world-junior-championship-{year}", "wm18": "iihf-u18-men-s-world-championship-{year}",
    "ww18": "iihf-u18-women-s-world-championship-{year}",
}


def slugs(comp: str, year: int) -> list[str]:
    """iihf.com event names that a Hudl competition name can be, for one event year."""
    c = comp or ""
    if not re.search(r"\bWorld Championship\b", c, re.I):
        return []
    women = bool(re.search(r"\bwomen\b|\(W\)", c, re.I))
    age = re.search(r"\bU\s?(18|20)\b", c, re.I)
    base = ("ww" if women else "wm") + (age.group(1) if age else "")
    d = re.search(r"\bDiv(?:ision|\.)?\s+(IV|III|II|I)(?:\s*([AB]))?\b", c, re.I)
    if not d:
        top = TOP.get(base)
        return [top.format(year=year)] if top else []
    div = ROMAN[d.group(1).upper()]
    groups = [d.group(2).lower()] if d.group(2) else ["", "a", "b"]
    return [f"{year}-iihf-{base}-{div}{g}" for g in groups]


def parse_games(page: str, event_year: int) -> list[dict]:
    out = []
    for label, href in CARD.findall(page or ""):
        m = LABEL.match(html.unescape(label))
        if not m:
            continue
        month = MONTHS.get(m.group("month"))
        if not month:
            continue
        # an event of year Y runs from autumn Y-1 (U20 Division I in December) to spring Y
        year = event_year - 1 if month >= 8 else event_year
        hh, mm = map(int, m.group("hm").split(":"))
        local = datetime.datetime(year, month, int(m.group("day")), hh, mm)
        off = (m.group("off") or "+0").replace(":", "")
        sign = -1 if off.startswith("-") else 1
        digits = off.lstrip("+-")
        minutes = int(digits[:-2]) * 60 + int(digits[-2:]) if len(digits) > 2 else int(digits) * 60
        utc = local - sign * datetime.timedelta(minutes=minutes)
        out.append(dict(home=m.group("home").strip(), away=m.group("away").strip(), date=local.date().isoformat(),
                        start_utc=utc.strftime("%Y-%m-%dT%H:%M"),
                        score=f"{m.group('hs')}-{m.group('as')}" if m.group("hs") else None,
                        status="final" if (m.group("state") or "").startswith("Final") else None,
                        url=BASE + href))
    return out


class IihfCom(Adapter):
    name = "iihf.com"
    site = "iihf.com"

    def applies(self, parsed, tm, kb) -> bool:
        return bool(parsed.get("date") and slugs(parsed.get("comp") or "", 2027))

    async def find(self, parsed, tm, kb) -> list[dict]:
        d = datetime.date.fromisoformat(parsed["date"])
        years = [d.year] + ([d.year + 1] if d.month >= 8 else [])
        out, seen = [], set()
        for year in years:
            for slug in slugs(parsed.get("comp") or "", year):
                page = await get_text(GAMES.format(year=year, slug=slug), ttl=900, timeout=30)
                for g in parse_games(page or "", year):
                    if g["url"] in seen or abs((datetime.date.fromisoformat(g["date"]) - d).days) > 1:
                        continue
                    seen.add(g["url"])
                    cand = dict(source=self.name, site=self.site, league=f"IIHF {slug}", home=g["home"], away=g["away"],
                                date=g["date"], score=g["score"], status=g["status"], kind="protocol", adapter=self.name,
                                url=g["url"], start_utc=g["start_utc"])
                    score_candidate(cand, parsed, parsed.get("comp") or "")
                    if min(cand["team_scores"]) >= 0.6:
                        out.append(cand)
            if out:
                break
        return out
