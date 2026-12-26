"""Hockey Canada's events (hockeycanada.ca): the pre-tournament games of the World Juniors and of
the other championships, the World U17 Challenge, the Summer Showcase. A game's report is
    {event}/stats/game-summary/{id}      (summary, play by play, line-ups)

The event's schedule page carries its games as data (Next.js, __NEXT_DATA__): the block with
"modelTournament" lists the event's own games and names its exhibition number; the pre-tournament
games then come from /api/getExhibitionData with the same numbers. Times carry their UTC offset.
Events: data/hockeycanada_events.json."""
from __future__ import annotations
import datetime, json, re
from pathlib import Path
from urllib.parse import urlencode
from ..fetch import get_text
from .base import Adapter, score_candidate
from .blocked import note
from .nations import both_national, english

SITE = "https://www.hockeycanada.ca"
DATA = Path(__file__).resolve().parent.parent.parent / "data" / "hockeycanada_events.json"
NEXT = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
WOMEN = re.compile(r"\bwomen'?s?\b|\bgirls?\b|\(W\)|\bfemale\b", re.I)
COMP = re.compile(r"world (?:hockey challenge|u-?17|junior)|u-?17 (?:hockey )?challenge|summer showcase", re.I)


def events() -> list[dict]:
    try:
        return json.loads(DATA.read_text(encoding="utf-8"))["events"]
    except Exception:
        return []


def block(page: str) -> dict:
    """The schedule block of an event page: {"modelTournament", "eventId", "subseasonId", "exhibitionId", ...}."""
    m = NEXT.search(page or "")
    if not m:
        return {}
    try:
        todo = [json.loads(m.group(1))]
    except Exception:
        return {}
    while todo:
        x = todo.pop()
        if isinstance(x, dict):
            if isinstance(x.get("modelTournament"), dict) and "dateGames" in x["modelTournament"]:
                return x
            todo.extend(x.values())
        elif isinstance(x, list):
            todo.extend(x)
    return {}


def games(model: dict) -> list[dict]:
    out = []
    for day in (model or {}).get("dateGames") or []:
        for g in day.get("games") or []:
            o = g.get("GameOverview") or {}
            try:
                start = datetime.datetime.fromisoformat(o["startDateTime"])
                done = str(o.get("status") or "").lower() in ("completed", "final")
                hs, as_ = o["home"].get("score"), o["away"].get("score")
                out.append(dict(gid=str(o["id"]), home=o["home"]["name"].strip(), away=o["away"]["name"].strip(), date=start.date().isoformat(),
                                start_utc=start.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M") if start.tzinfo else None,
                                score=f"{hs}-{as_}" if done and hs is not None else None, status="final" if done else "scheduled"))
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
    return out


class HockeyCanada(Adapter):
    name = "hockeycanada"
    site = "hockeycanada.ca"

    def wanted(self, parsed) -> list[dict]:
        if not parsed.get("date") or not both_national(parsed):
            return []
        d = datetime.date.fromisoformat(parsed["date"])
        text = f"{parsed['comp']} | {parsed['t1']} | {parsed['t2']}"
        women = bool(WOMEN.search(text))
        ages = {a for t in re.findall(r"\bU-?\s?(\d{2})\b|\b(\d{2})U\b", text, re.I) for a in t if a}
        friendly = bool(re.search(r"friendl|exhibition|pre-?tournament", parsed["comp"], re.I))
        out = []
        for e in events():
            a, b = (datetime.date.fromisoformat(e[k]) for k in ("from", "to"))
            if not (a <= d <= b + datetime.timedelta(days=1)) or bool(e.get("women")) != women:
                continue
            if (e.get("age") or "").lstrip("U") not in (ages or {""}):
                continue
            if friendly or COMP.search(parsed["comp"]):
                out.append(e)
        return out

    def applies(self, parsed, tm, kb):
        return bool(self.wanted(parsed))

    async def _games(self, e: dict) -> list[dict]:
        b = block(await get_text(SITE + e["path"], ttl=1800, timeout=40))
        if e.get("part") != "pre":
            return games(b.get("modelTournament"))
        if not b.get("exhibitionId"):
            return []
        q = urlencode(dict(modelType="scoresAndSchedule", eventId=b.get("eventId") or "", subseasonId=b.get("subseasonId") or "",
                           exhibitionId=b["exhibitionId"], lang=b.get("languageCode") or "en-ca"))
        try:
            return games(json.loads(await get_text(f"{SITE}/api/getExhibitionData?{q}", ttl=900, timeout=40) or "{}"))
        except ValueError:
            return []

    async def find(self, parsed, tm, kb):
        out = []
        for e in self.wanted(parsed):
            league = f"{e['name']} {e.get('age') or ''}".strip()
            games = await self._games(e)
            if not games and not await get_text(SITE + e["path"], ttl=1800, timeout=40):
                # the site turned this server away: the event's schedule to open
                out.append(note(parsed, dict(site=self.site, name=league, url=SITE + e["path"] + ("?pretournament=true" if e.get("part") == "pre" else ""),
                                             tz=e.get("tz") or "America/Edmonton", tz_name="Alberta", message="hockeycanada.ca does not answer PuckTrace's server.",
                                             todo="Open the event's schedule, find {t1} vs {t2}{at} on {date} and press Summary.")))
                continue
            for g in games:
                cand = dict(source=self.name, adapter=self.name, site=self.site, league=league, kind="protocol",
                            home=english(g["home"], parsed), away=english(g["away"], parsed), date=g["date"], start_utc=g["start_utc"],
                            score=g["score"], status=g["status"], url=f"{SITE}{e['path'].split('/stats/')[0]}/stats/game-summary/{g['gid']}")
                score_candidate(cand, parsed, e.get("age") or "")
                if min(cand["team_scores"]) >= 0.6 and abs((datetime.date.fromisoformat(g["date"]) - datetime.date.fromisoformat(parsed["date"])).days) <= 1:
                    out.append(cand)
        return out
