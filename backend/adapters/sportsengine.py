"""High-school leagues on SportsEngine sites (wisconsinprephockey.net): the league's day schedule
lists every game of a date with its game page, which is the game sheet (score by period, goals,
penalties, both line-ups):

    /schedule/day/league_instance/<league>/<yyyy>/<m>/<d>?subseason=<season>
    -> rows: visitor | score | home | score | rink | status, each with /game/show/<id>

Teams are written short ("Somerset", "Fond du Lac Cardinals"); the day page has no start time for
a played game, so the league's local date decides. A game against an out-of-state team can link to
another SportsEngine site (stats.mnhockeyhub.com): that link is kept as it is.

SportsEngine answers too many requests with Cloudflare's 429, so each day page is read once and
kept for 15 minutes."""
from __future__ import annotations
import datetime, html, re
from ..fetch import get_text
from .base import Adapter, header_utc, score_candidate

SITES = [
    # boys varsity; the girls' league is a separate league instance (not added yet)
    dict(match=re.compile(r"United States High School,? Wisconsin(?!.*\(W\))", re.I), base="https://www.wisconsinprephockey.net",
         league="233007", subseason="967574", tz="America/Chicago", name="Wisconsin prep hockey (boys)"),
]
ROW = re.compile(r"<tr\b.*?</tr>", re.S | re.I)
GAME = re.compile(r"href=['\"]((?:https?://[^'\"]+)?/game/show/(\d+))")
TEAM = re.compile(r"<a[^>]+href=['\"][^'\"]*/page/show/[^'\"]*['\"][^>]*>(.*?)</a>", re.S | re.I)
TAG = re.compile(r"<[^>]+>")
NUM = re.compile(r">\s*(\d{1,2})\s*<")


def site_for(parsed: dict) -> dict | None:
    return next((s for s in SITES if s["match"].search(parsed.get("comp") or "")), None)


def local_dates(parsed: dict, tz: str) -> list[str]:
    hu = header_utc(parsed)
    if hu:
        from zoneinfo import ZoneInfo
        return [hu.replace(tzinfo=datetime.timezone.utc).astimezone(ZoneInfo(tz)).date().isoformat()]
    d = datetime.date.fromisoformat(parsed["date"])
    return [d.isoformat(), (d - datetime.timedelta(days=1)).isoformat()]


def parse(page: str, base: str) -> list[dict]:
    out = []
    for tr in ROW.findall(page or ""):
        g = GAME.search(tr)
        if not g:
            continue
        names = [html.unescape(TAG.sub(" ", t)).strip() for t in TEAM.findall(tr)]
        names = [re.sub(r"\s*\(\d+-\d+-\d+\)\s*$", "", re.sub(r"\s+", " ", n)) for n in names if n.strip()]
        names = list(dict.fromkeys(names))
        if len(names) != 2:
            continue                       # a TBD opponent, or not a game row
        url = g.group(1) if g.group(1).startswith("http") else base + g.group(1)
        out.append(dict(id=g.group(2), url=url, away=names[0], home=names[1]))
    return out


class SportsEngine(Adapter):
    name = "sportsengine"
    site = "wisconsinprephockey.net"

    def applies(self, parsed, tm, kb):
        return site_for(parsed) is not None

    async def find(self, parsed, tm, kb):
        s = site_for(parsed)
        out, seen = [], set()
        for day in local_dates(parsed, s["tz"]):
            y, m, d = day.split("-")
            url = f"{s['base']}/schedule/day/league_instance/{s['league']}/{y}/{int(m)}/{int(d)}?subseason={s['subseason']}"
            page = await get_text(url, ttl=900, timeout=30)
            for g in parse(page, s["base"]):
                if g["id"] in seen:
                    continue
                seen.add(g["id"])
                cand = dict(source=self.name, adapter=self.name, site=s["base"].split("//")[1].removeprefix("www."), league=s["name"],
                            home=g["home"], away=g["away"], date=day, kind="protocol", url=g["url"].split("?")[0], start_utc=None)
                score_candidate(cand, parsed, s["name"])
                if min(cand["team_scores"]) >= 0.6:
                    out.append(cand)
        return out
