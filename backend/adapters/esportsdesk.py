"""Leagues on eSportsDesk sites (saahl.ca, neajbhl.ca, ajfhl.ca, the Mandi Schwartz tournament).

One page lists a league's month, day by day:
    /leagues/schedules.cfm?clientid=6601&leagueid=30337&monthID=12,2026
      <h5 class="h5heading"><strong>Fri Dec 11, 2026</strong></h5>   then a table: result or time | away | score | home | score
The report is /leagues/hockey_boxscores.cfm?clientID=..&leagueID=..&gameID=.. A played game shows
"Final" where its start time was, so the time is read from the box score of the games that match
("December 11th, 2026<br />8:00AM"). Leagues: data/esportsdesk_leagues.json."""
from __future__ import annotations
import asyncio, datetime, html, json, re
from pathlib import Path
from ..fetch import get_text
from .base import Adapter, local_to_utc
from .na_util import clock24, local_date, score_local

DATA = Path(__file__).resolve().parent.parent.parent / "data" / "esportsdesk_leagues.json"
MONTH = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
SPLIT = re.compile(r'<h5 class="h5heading[^"]*">\s*<strong>\s*(?:[A-Za-z]{3,9},?\s+)?([A-Z][a-z]{2})[a-z]*\.?\s+(\d{1,2}),\s*(20\d\d)\s*</strong>', re.S)
ROW = re.compile(r"<tr\b.*?</tr>", re.S | re.I)
TEAM = re.compile(r'<span class="d-sm-inline d-none">\s*<a [^>]*?gameID=(\d+)[^>]*>(.*?)</a>', re.S)
DIVISION = re.compile(r'<span class="badge bg-light[^"]*">(.*?)</span>', re.S)
SCORE = re.compile(r'<td nowrap[^>]*>\s*(\d+)\s*</td>')
WHEN = re.compile(r"(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}(?:st|nd|rd|th),? 20\d\d\s*<br\s*/?>\s*(\d{1,2}:\d\d\s*[AP]M)", re.I)


def leagues() -> list[dict]:
    try:
        return json.loads(DATA.read_text(encoding="utf-8"))["leagues"]
    except Exception:
        return []


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def parse(page: str) -> list[dict]:
    out, parts = [], SPLIT.split(page or "")
    for i in range(1, len(parts) - 3, 4):
        mon, day, year, body = parts[i:i + 4]
        if mon not in MONTH:
            continue
        date = f"{year}-{MONTH[mon]:02d}-{int(day):02d}"
        for tr in ROW.findall(body):
            teams = TEAM.findall(tr)
            if len(teams) != 2 or teams[0][0] != teams[1][0]:
                continue
            first = _text(re.search(r"<td\b[^>]*>(.*?)</td>", tr, re.S).group(1))
            final = first.lower().startswith("final")
            score, div = SCORE.findall(tr), DIVISION.search(tr)
            out.append(dict(gid=teams[0][0], date=date, time=None if final else clock24(first), away=_text(teams[0][1]), home=_text(teams[1][1]),
                            division=_text(div.group(1)) if div else "", status="final" if final else "scheduled",
                            score=f"{score[1]}-{score[0]}" if final and len(score) == 2 else None))
    return out


def team(name: str, lg: dict) -> str:
    name = (lg.get("names") or {}).get(name.replace("\u2019", "'"), name)
    return re.sub(r"\b(U\d{2})(AAA|AA)\b", r"\1 \2", name)


class ESportsDesk(Adapter):
    name = "esportsdesk"
    site = "esportsdesk.com"

    @property
    def hosts(self):
        return tuple(lg["site"].split("//")[-1].removeprefix("www.") for lg in leagues())

    def wanted(self, parsed) -> list[dict]:
        c = parsed["comp"].lower()
        out = []
        for lg in leagues():
            if not any(w in c for w in lg["comp"]):
                continue
            if lg.get("from") and not (lg["from"] <= parsed["date"] <= (datetime.date.fromisoformat(lg["to"]) + datetime.timedelta(days=1)).isoformat()):
                continue
            out.append(lg)
        return out

    def applies(self, parsed, tm, kb):
        return bool(self.wanted(parsed))

    async def _time(self, url: str) -> str | None:
        m = WHEN.search(await get_text(url, ttl=86400, timeout=30) or "")
        return clock24(m.group(1)) if m else None

    async def find(self, parsed, tm, kb):
        out = []
        for lg in self.wanted(parsed):
            day = local_date(parsed, lg["tz"])
            days = {day, parsed["date"]}
            games = []
            for y, m in sorted({(d[:4], int(d[5:7])) for d in days}):
                games += parse(await get_text(f"{lg['site']}/leagues/schedules.cfm?clientid={lg['client']}&leagueid={lg['league']}&monthID={m},{y}",
                                              ttl=900, timeout=40))
            mine = []
            for g in games:
                if abs((datetime.date.fromisoformat(g["date"]) - datetime.date.fromisoformat(day)).days) > 1:
                    continue
                age = (lg.get("divisions") or {}).get(g["division"].upper()) or lg.get("age") or ""
                league = f"{lg['name']} {age}".strip() if age and age.split()[0] not in lg["name"] else lg["name"]
                url = f"{lg['site']}/leagues/hockey_boxscores.cfm?clientID={lg['client']}&leagueID={lg['league']}&gameID={g['gid']}"
                cand = dict(source=self.name, adapter=self.name, site=lg["site"].split("//")[1].removeprefix("www."), league=league, home=team(g["home"], lg),
                            away=team(g["away"], lg), date=g["date"], score=g["score"], status=g["status"], kind="protocol", url=url,
                            start_utc=local_to_utc(g["date"], g["time"], lg["tz"]))
                score_local(cand, parsed, league, lg["tz"])
                if max(cand["team_scores"]) >= 0.6 and min(cand["team_scores"]) >= 0.3:
                    mine.append((g, cand, league))
            # a played game's start time is only on its box score: read it for the best few
            mine.sort(key=lambda x: -x[1]["confidence"])
            need = [x for x in mine[:4] if not x[1]["start_utc"]]
            for (g, cand, league), hhmm in zip(need, await asyncio.gather(*[self._time(x[1]["url"]) for x in need])):
                if hhmm:
                    cand["start_utc"] = local_to_utc(g["date"], hhmm, lg["tz"])
                    score_local(cand, parsed, league, lg["tz"])
            out += [c for _, c, _ in mine if min(c["team_scores"]) >= 0.6 or (c.get("start_utc") and abs(c.get("time_diff_min", 999)) <= 20)]
        return out


async def season(lg: dict, months: list[tuple[int, int]]) -> list[dict]:
    """One league's games of these (year, month)s, as rows for the game list. A played game's start time
    is only on its box score, read once and kept."""
    sem, rows = asyncio.Semaphore(3), []

    async def when(url):
        async with sem:
            m = WHEN.search(await get_text(url, ttl=30 * 86400, timeout=30) or "")
        return clock24(m.group(1)) if m else None
    games = {}
    for y, m in months:
        for g in parse(await get_text(f"{lg['site']}/leagues/schedules.cfm?clientid={lg['client']}&leagueid={lg['league']}&monthID={m},{y}", ttl=900, timeout=40)):
            games[g["gid"]] = g
    url = {gid: f"{lg['site']}/leagues/hockey_boxscores.cfm?clientID={lg['client']}&leagueID={lg['league']}&gameID={gid}" for gid in games}
    late = [gid for gid, g in games.items() if not g["time"]]
    for gid, t in zip(late, await asyncio.gather(*[when(url[gid]) for gid in late])):
        games[gid]["time"] = t
    for gid, g in games.items():
        age = (lg.get("divisions") or {}).get(g["division"].upper()) or lg.get("age") or ""
        rows.append(dict(url=url[gid], gid=gid, site=lg["site"].split("//")[1].removeprefix("www."), date=g["date"], time=g["time"],
                         start_utc=local_to_utc(g["date"], g["time"], lg["tz"]), home=team(g["home"], lg), away=team(g["away"], lg), status=g["status"], score=g["score"],
                         league=f"{lg['name']} {age}".strip() if age and age.split()[0] not in lg["name"] else lg["name"]))
    return rows
