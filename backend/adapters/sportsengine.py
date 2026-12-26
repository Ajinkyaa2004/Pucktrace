"""High-school leagues on SportsEngine sites (wisconsinprephockey.net boys and girls, legacy.hockey for
Minnesota, highschoolhockeynd.com for North Dakota): the league's day schedule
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
from .base import Adapter, header_utc, school_match, score_candidate

SITES = [
    # boys varsity
    dict(match=re.compile(r"United States High School,? Wisconsin(?!.*\(W\))", re.I), base="https://www.wisconsinprephockey.net",
         league="233007", subseason="967574", tz="America/Chicago", name="Wisconsin prep hockey (boys)"),
    # girls varsity: Hudl's girls' headers often name no state ('United States High School (W)'); the
    # team names decide, so a header from another state simply finds nothing here
    dict(match=re.compile(r"United States High School(?:,? Wisconsin)?\s*\(W\)", re.I), base="https://www.wisconsinprephockey.net",
         league="233008", subseason="967575", tz="America/Chicago", name="Wisconsin prep hockey (girls)"),
    # Minnesota boys' varsity (MSHSL), legacy.hockey: teams written short ('Park Rapids', 'St. Paul Highland Park')
    dict(match=re.compile(r"United States High School,? Minnesota(?!.*\(W\))", re.I), base="https://www.legacy.hockey",
         league="230869", subseason="963021", tz="America/Chicago", name="Minnesota high school hockey (MSHSL, boys)"),
    # North Dakota: boys and girls, varsity and JV each have their own schedule
    dict(match=re.compile(r"United States High School,? North Dakota(?!.*\(W\))", re.I), base="https://www.highschoolhockeynd.com",
         league="231098", subseason="963432", tz="America/Chicago", name="North Dakota high school hockey (boys)"),
    dict(match=re.compile(r"(?:United States High School,? North Dakota|USHS-ND).*\(W\)", re.I), base="https://www.highschoolhockeynd.com",
         league="231058", subseason="963380", tz="America/Chicago", name="North Dakota high school hockey (girls)"),
    dict(match=re.compile(r"United States High School,? North Dakota(?!.*\(W\))", re.I), base="https://www.highschoolhockeynd.com", jv=True,
         league="233483", subseason="969200", tz="America/Chicago", name="North Dakota high school hockey (boys JV)"),
    dict(match=re.compile(r"(?:United States High School,? North Dakota|USHS-ND).*\(W\)", re.I), base="https://www.highschoolhockeynd.com", jv=True,
         league="233503", subseason="969236", tz="America/Chicago", name="North Dakota high school hockey (girls JV)"),
]
JV = re.compile(r"\bJ\.?V\.?\b|junior varsity", re.I)
ROW = re.compile(r"<tr\b.*?</tr>", re.S | re.I)
GAME = re.compile(r"href=['\"]((?:https?://[^'\"]+)?/game/show/(\d+))")
TEAM = re.compile(r"<a[^>]+href=['\"][^'\"]*/page/show/[^'\"]*['\"][^>]*>(.*?)</a>", re.S | re.I)
TAG = re.compile(r"<[^>]+>")
NUM = re.compile(r">\s*(\d{1,2})\s*<")


def sites_for(parsed: dict) -> list[dict]:
    # a JV header is a JV game: the varsity schedules only hold the same schools' other games
    jv = bool(JV.search(f"{parsed.get('t1') or ''} {parsed.get('t2') or ''}"))
    return [s for s in SITES if s["match"].search(parsed.get("comp") or "") and bool(s.get("jv")) == jv]


def site_for(parsed: dict) -> dict | None:
    return next(iter(sites_for(parsed)), None)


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
        out, seen = [], set()
        for s, day in [(s, day) for s in sites_for(parsed) for day in local_dates(parsed, s["tz"])]:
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
                straight = [school_match(parsed["t1"], g["home"]), school_match(parsed["t2"], g["away"])]
                crossed = [school_match(parsed["t1"], g["away"]), school_match(parsed["t2"], g["home"])]
                pair = max(straight, crossed, key=min)
                if min(pair) > min(cand["team_scores"]) and min(pair) > 0:
                    # both schools named, on the league's own list for that day: the game
                    cand["team_scores"] = pair
                    cand["confidence"] = round(min(pair) * 0.75 + 0.25, 2)
                    cand["reasons"] = ["both schools match the league's schedule for that day", "same date"] + (
                        ["home and away are swapped on the site"] if pair is crossed and crossed != straight else [])
                if min(cand["team_scores"]) >= 0.6:
                    out.append(cand)
        return out
