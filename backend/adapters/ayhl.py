"""Atlantic Youth Hockey League (atlantichockey.org).

The site was rebuilt in November 2026: the old pages (full_schedule.php, game_recap.php) are gone,
and one public address now gives the whole season as data,
    /wp-json/ayhl/v1/schedule   -> {"games": [{"id", "date", "time": {"start"}, "league", "away", "home", "status"}]}
The report of game 46819 is https://atlantichockey.org/games/46819/recap/ (box score, goals,
penalties, line-ups; its "scoresheet" button is the signed sheet). An old link opens nothing any
more, so old links are rewritten to the new page (fix_link)."""
from __future__ import annotations
import json, re
from ..fetch import get_text
from .base import Adapter, local_to_utc
from .na_util import local_date, near, clock24, swap_words, division_age, score_local

SITE = "https://atlantichockey.org"
SCHEDULE = SITE + "/wp-json/ayhl/v1/schedule"
REPORT = SITE + "/games/{gid}/recap/"
TZ = "America/New_York"
# the site spells clubs out; headers use the short forms
NAMES = {"Little Capitals": "Little Caps", "Junior Flyers": "Jr. Flyers", "Junior Titans": "Jr. Titans",
         "WB/Scranton Jr. Knights": "Wilkes-Barre/Scran Knights", "Elite Hockey": "Elite Hockey Academy",
         "Danbury Hat Tricks": "Danbury Jr. Hat Tricks"}
OLD_LINK = re.compile(r"^https?://(?:www\.)?atlantichockey\.org/game_(?:recap|preview)\.php\?gameid=(\d+).*$", re.I)


def fix_link(url: str) -> str:
    m = OLD_LINK.match(url or "")
    return REPORT.format(gid=m.group(1)) if m else url


def parse(text: str) -> list[dict]:
    try:
        rows = json.loads(text or "{}").get("games") or []
    except Exception:
        return []
    games = []
    for g in rows:
        try:
            hs, vs = g["home"].get("score"), g["away"].get("score")
            final = str(g.get("status") or "").lower() == "final"
            games.append(dict(gid=str(g["id"]), date=g["date"], time=clock24((g.get("time") or {}).get("start")),
                              division=(g.get("league") or {}).get("name") or "", home=g["home"]["name"].strip(), away=g["away"]["name"].strip(),
                              score=f"{hs}-{vs}" if final and hs is not None and vs is not None else None, status="final" if final else "scheduled"))
        except (KeyError, TypeError, AttributeError):
            continue
    return games


def league_of(division: str) -> str:
    """'12U Minor 15' is the 2015 birth year, which headers call 11U ("LI Royals 11U AAA"); '12U
    Major 14' is 12U, '15 Pure 11' is 15U."""
    age, _ = division_age(division)
    if not age:
        return f"Atlantic Youth Hockey League {division}".strip()
    n = int(age.rstrip("Uu"))
    if re.search(r"\bminor\b", division, re.I):
        return f"Atlantic Youth Hockey League {n - 1}U Minor"
    return f"Atlantic Youth Hockey League {n}U" + (" Major" if re.search(r"\bmajor\b", division, re.I) else "")


def team(name: str, header: str = "") -> str:
    """From 14U up the site adds the bracket to the club's name ("Long Island Gulls Elite",
    "New Jersey Colonials Premier"); a club has one team per age group, so it is left out unless
    the header says it too."""
    m = re.match(r"^(.*\S)\s+(Elite|Premier)$", name or "")
    if m and not re.search(rf"\b{m.group(2)}\b", re.sub(r"\bElite Hockey\b|\bFlyers Elite\b", "", header, flags=re.I), re.I):
        name = m.group(1)
    return swap_words(name, NAMES)


class Ayhl(Adapter):
    name = "ayhl"
    site = "atlantichockey.org"

    def applies(self, parsed, tm, kb):
        c = parsed["comp"].lower()
        if "atlantic youth" in c or re.search(r"\bayhl\b", c):
            return True
        for key in ("t1n", "t2n"):
            b = tm[key]["best"] or {}
            if any("atlantichockey.org" in (b.get(f) or "") for f in ("site", "schedule", "roster")):
                return True
        return False

    def preferred_date(self, parsed):
        return local_date(parsed, TZ)

    def candidate(self, g: dict, header: str = "") -> dict:
        return dict(source=self.name, site=self.site, league=league_of(g["division"]), home=team(g["home"], header), away=team(g["away"], header),
                    date=g["date"], score=g["score"], status=g["status"], kind="protocol", adapter=self.name, url=REPORT.format(gid=g["gid"]),
                    start_utc=local_to_utc(g["date"], g["time"], TZ))

    async def find(self, parsed, tm, kb):
        out = []
        for g in parse(await get_text(SCHEDULE, ttl=1800, timeout=40)):
            if not near(parsed, g["date"]):
                continue
            cand = self.candidate(g, f"{parsed['t1']} | {parsed['t2']}")
            score_local(cand, parsed, cand["league"], TZ)
            if min(cand["team_scores"]) >= 0.6:
                out.append(cand)
        return out
