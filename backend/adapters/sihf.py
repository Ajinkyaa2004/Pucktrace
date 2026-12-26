"""sihf.ch (Switzerland): the game-center page of a date lists every game of every league.

The site was rebuilt in the middle of December 2026: /game-center/spiele/?date= now leads to
/game-center/?date=, and a game is a row (c-game-row) inside its league's table, with the league's
name on the table ("National League", "U21-Elit", "U18-A" + region). Team names carry no age group
("EV Zug" in every league), so the league's name gives it. The old cards are still read."""
from __future__ import annotations
import re, html
from ..fetch import get_text
from .base import Adapter, score_candidate, local_to_utc

BY_DATE = "https://www.sihf.ch/de/game-center/?date={date}"
REPORT = "https://www.sihf.ch/de/game-center/game/{gid}"
PREVIEW_RE = re.compile(r'<a href="https://www\.sihf\.ch/de/game-center/game/(\d+)"[^>]*class="c-game-preview[^"]*"[^>]*>(.*?)</a>', re.S)
TABLE_RE = re.compile(r'<section\b[^>]*\bdata-league-name="([^"]*)"[^>]*>(.*?)</section>', re.S)
REGION_RE = re.compile(r'\bdata-region-name="([^"]*)"')
ROW_RE = re.compile(r'<a\b(?=[^>]*\bclass="[^"]*\bc-game-row\b)[^>]*?/game-center/game/(\d+)"[^>]*>(.*?)</a>', re.S)
NAME_RE = re.compile(r'<span class="c-game-row__team-name[^"]*">(.*?)</span>', re.S)
SCORE_RE = re.compile(r'<span class="c-game-row__score-team [^"]*">\s*(\d+)\s*</span>')
TIME_RE = re.compile(r'<span class="c-game-row__time[^"]*">\s*(\d{1,2}:\d{2})')
DAY_RE = re.compile(r'<time class="c-game-row__date[^"]*" datetime="(\d{4}-\d\d-\d\d)')
STATUS_RE = re.compile(r'<span class="c-game-row__status-tag[^"]*">(.*?)</span>', re.S)
# leagues for women and girls: marked, so a men's header never takes "EV Zug" of the Women's League
WOMEN = re.compile(r"\bwomen'?s?\b|\bSWHL\b|\bgirls?\b|\bfrauen\b", re.I)


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment or ""))).strip()


def _cells(fragment):
    t = re.sub(r"<[^>]+>", "|", fragment)
    t = html.unescape(t)
    return [c.strip() for c in t.split("|") if c.strip()]


def parse(page: str, date: str) -> list[dict]:
    """Every game on a date page: id, league, teams, date, local time, score."""
    out = []
    for m in TABLE_RE.finditer(page or ""):
        league = html.unescape(m.group(1)).strip()
        region = REGION_RE.search(m.group(0)[:m.group(0).index(">")])
        if region and region.group(1):
            league = f"{league} {html.unescape(region.group(1)).strip()}"
        for gid, body in ROW_RE.findall(m.group(2)):
            names = [_text(n) for n in NAME_RE.findall(body)]
            if len(names) != 2 or not all(names):
                continue
            scores, tm, day = SCORE_RE.findall(body), TIME_RE.search(body), DAY_RE.search(body)
            state = STATUS_RE.search(body)
            out.append(dict(gid=gid, league=league, home=names[0], away=names[1], date=day.group(1) if day else date,
                            time=tm.group(1) if tm else None, score=f"{scores[0]}-{scores[1]}" if len(scores) == 2 else None,
                            status="final" if state and _text(state.group(1)).lower().startswith("ende") else None))
    if out:
        return out
    for gid, body in PREVIEW_RE.findall(page or ""):          # the layout until December 2026
        cells = _cells(body)
        if len(cells) < 4:
            continue
        scores = [c for c in cells if re.fullmatch(r"\d+", c)]
        # drop scores, dashes and times; the last two remaining cells are home and away
        names = [c for c in cells if c not in ("-", ":") and not re.fullmatch(r"\d+|\d{1,2}:\d{2}", c)]
        if len(names) < 4:
            continue
        out.append(dict(gid=gid, league=cells[0], home=names[-2], away=names[-1], date=date,
                        time=next((c for c in cells if re.fullmatch(r"\d{1,2}:\d{2}", c)), None),
                        score=f"{scores[0]}-{scores[1]}" if len(scores) >= 2 else None, status=None))
    return out


class Sihf(Adapter):
    name = "sihf"
    site = "sihf.ch"

    def applies(self, parsed, tm, kb):
        c = parsed["comp"].lower()
        if any(k in c for k in ("swiss", "national league", "sky swiss", "myhockey league", "postfinance", "switzerland", "swhl")) \
                or re.search(r"\bu\d{2}[- ](?:elit|top|a)\b", c):
            return True
        for key in ("t1n", "t2n"):
            b = tm[key]["best"] or (tm[key]["candidates"][0] if tm[key]["candidates"] else None)
            if b and (str(b.get("country") or "").lower() == "switzerland" or "sihf.ch" in (b.get("site") or "") + (b.get("schedule") or "") + (b.get("roster") or "")):
                return True
        return False

    async def find(self, parsed, tm, kb):
        out = []
        page = await get_text(BY_DATE.format(date=parsed["date"]), ttl=900)
        women = bool(WOMEN.search(f"{parsed['comp']} {parsed['t1']} {parsed['t2']}") or re.search(r"\(W\)", parsed["comp"]))
        for g in parse(page, parsed["date"]):
            if bool(WOMEN.search(g["league"])) != women:
                continue
            cand = dict(source=self.name, site=self.site, league=g["league"], home=g["home"], away=g["away"], date=g["date"],
                        score=g["score"], status=g["status"], kind="protocol", adapter=self.name, url=REPORT.format(gid=g["gid"]),
                        start_utc=local_to_utc(g["date"], g["time"], "Europe/Zurich"))
            score_candidate(cand, parsed, g["league"])
            if min(cand["team_scores"]) >= 0.6:
                out.append(cand)
        return out
