"""Adapter registry and runner. Each adapter fetches a source and returns
candidate games; the runner scores them and decides Found / Check."""
from __future__ import annotations
import asyncio, time, re
from .base import strong, header_utc, anchored
from .. import fetch
from .hockeytech import HockeyTech
from .gamesheet import GameSheet
from .gamesheet_live import GameSheetLive
from .swehockey import SweHockey
from .hockeyno import HockeyNo
from .sihf import Sihf
from .leijonat import Leijonat
from .ceskyhokej import CeskyHokej
from .deb import Deb
from .liiga import Liiga
from .nhl import Nhl
from .del2 import Del2
from .sportsadmin import SportsAdmin
from .ligasy import Ligasy
from .timetoscore import TimeToScore
from .index import Index
from .websearch import WebSearch
from .khl import Khl
from .hockeyby import HockeyBy
from .chl import Chl
from .esportscz import EsportsCz
from .hockeydata import HockeyData
from .pennydel import PennyDel
from .ukhockey import UkHockey
from .hockeyfrance import HockeyFrance
from .onlajny import Onlajny
from .italiahockey import ItaliaHockey
from .lhf import Lhf
from .rampt import RampTournament
from .hockeyslovakia import HockeySlovakia
from .ramp import Ramp
from .regystra import Regystra
from .kreezee import Kreezee
from .ayhl import Ayhl
from .digitalshift import DigitalShift
from .ncaa import NCAA
from .nwahl import Nwahl
from .echl import Echl
from .teamlinkt import TeamLinkt
from .mmjhl import Mmjhl
from .blocked import Blocked
from .winnipegaa import WinnipegAA
from .fwssc import FWSSC
from .spordle import Spordle
from .sportsengine import SportsEngine
from .iihfcom import IihfCom
from .hockeycanada import HockeyCanada
from .esportsdesk import ESportsDesk

INDEX = Index()
_CZ = CeskyHokej()
ADAPTERS = [SweHockey(), HockeyTech(), GameSheetLive(), HockeyNo(), Sihf(), Leijonat(), CeskyHokej(), Deb(), Liiga(), Nhl(), Del2(), SportsAdmin(), Ligasy(),
            TimeToScore(), Khl(), HockeyBy(), Chl(), EsportsCz(), HockeyData(), PennyDel(), UkHockey(), HockeyFrance(), Onlajny(),
            ItaliaHockey(), Lhf(), RampTournament(), HockeySlovakia(), Ramp(), Regystra(), Kreezee(), Ayhl(), DigitalShift(), NCAA(), Nwahl(), Echl(), TeamLinkt(), Mmjhl(), WinnipegAA(), FWSSC(), Blocked(), Spordle(), SportsEngine(), IihfCom(), HockeyCanada(), ESportsDesk()]
BUDGET_S = 30
WEB = WebSearch()
WEB_SEARCH = True     # last resort when no source knows the game; the replay turns it off


def learned_sites(parsed: dict, kb: dict) -> set:
    """Report sites that earlier results (saved or found automatically) used for these teams
    or this competition."""
    out = set()
    for key in ("t1n", "t2n"):
        out |= set((kb.get("team_sources") or {}).get(parsed[key], {}))
    out |= set((kb.get("comp_sources") or {}).get(parsed["compn"], {}))
    try:
        from ..learning import learned_sites as _ls
        out |= _ls(parsed)
    except Exception:
        pass
    return out

# which countries' teams each source can have; a source is skipped when both teams are
# known to be from elsewhere (country from Club Data, else the team site's domain)
COVERS = {"swehockey": {"sweden"}, "HockeyTech feed": {"canada", "usa"}, "GameSheet": {"canada", "usa"}, "hockey.no": {"norway"},
          "sihf": {"switzerland"}, "leijonat": {"finland"}, "liiga": {"finland"}, "ceskyhokej": {"czech republic"},
          "deb-online": {"germany"}, "del2": {"germany"}, "nhl": {"canada", "usa"}, "sportsadmin": {"denmark"}, "ligasy": {"kazakhstan"}}
TLD = {"se": "sweden", "fi": "finland", "de": "germany", "ch": "switzerland", "no": "norway", "dk": "denmark", "cz": "czech republic",
       "ca": "canada", "kz": "kazakhstan", "sk": "slovakia", "at": "austria", "fr": "france", "it": "italy", "lv": "latvia", "hu": "hungary",
       "pl": "poland", "si": "slovenia", "uk": "england", "ru": "russia", "by": "belarus", "us": "usa", "au": "australia", "nl": "netherlands"}
CANON = {"n/c america": "usa", "united states": "usa", "us": "usa", "czechia": "czech republic", "united kingdom": "england",
         "wales": "england", "scotland": "england"}
SHARED = ("eliteprospects", "myhockeyrankings", "gamesheet", "hockeytech", "google.", "hudl.")


def team_countries(b: dict | None) -> set:
    """Every country a team is known by: the Club Data field (sometimes wrong, e.g. Swedish
    clubs marked USA) plus the country of its own site's domain. .com/.org say nothing."""
    out = set()
    if not b:
        return out
    c = str(b.get("country") or "").strip().lower()
    if c and c not in ("none", "world"):
        out.add(CANON.get(c, c))
    from urllib.parse import urlparse
    for f in ("site", "schedule", "roster"):
        u = b.get(f) or ""
        host = urlparse(u).netloc.lower() if u.startswith("http") else ""
        if host and not any(x in host for x in SHARED):
            tld = host.rsplit(".", 1)[-1]
            if tld in TLD:
                out.add(TLD[tld])
    return out


def team_country(b: dict | None) -> str | None:
    cs = team_countries(b)
    return next(iter(cs)) if len(cs) == 1 else None


def country_gate(a, tm) -> bool:
    """False only when every known country of both teams is outside what this source covers;
    a team with no known country never blocks a source."""
    cov = COVERS.get(a.name)
    if not cov:
        return True
    cs = [team_countries(tm[k]["best"] or (tm[k]["candidates"][0] if tm[k]["candidates"] else None)) for k in ("t1n", "t2n")]
    if any(not c for c in cs):
        return True
    return bool((cs[0] | cs[1]) & cov)


EARLY_GRACE_S = 2.5


async def run_all(parsed: dict, tm: dict, kb: dict) -> dict:
    """Local game index first (instant); when it has no single strong match, every applicable
    live source runs concurrently within the time budget."""
    started = time.time()
    try:
        idx = await INDEX.find(parsed, tm, kb)
    except Exception:
        idx = []
    first = decide(parsed, idx)
    # Czech games are answered with hokej.cz, worked out from the federation's own game list:
    # a Czech game remembered from another site (onlajny) still asks the federation
    czech_elsewhere = (first["verdict"] == "found" and "hokej.cz" not in (first["best"].get("url") or "")
                       and _CZ.applies(parsed, tm, kb))
    if first["verdict"] == "found" and _exact_enough(parsed, first["best"]) and not czech_elsewhere:
        first.update(adapters=[dict(name="index", site=INDEX.site, ok=True, error=None, n=len(idx))], seconds=round(time.time() - started, 2), fast=True)
        return first
    sites = learned_sites(parsed, kb)
    from .nations import both_national
    national = both_national(parsed)          # two national teams can meet in any country
    tried, tasks = [], []
    for a in ADAPTERS:
        try:
            ok = (national or country_gate(a, tm)) and (a.applies(parsed, tm, kb) or any(a.site and a.site in s for s in sites))
        except Exception:
            ok = False
        if ok:
            tried.append(a)
            tasks.append(asyncio.create_task(a.find(parsed, tm, kb)))
    results = []
    if tasks:
        budget = max([BUDGET_S] + [getattr(a, "budget_s", BUDGET_S) for a in tried])
        from ..roster_pages import LIGHT
        if LIGHT:
            budget = min(budget, 35)      # small server: a slow site gets "Search again" instead of a long wait
        deadline = started + budget
        pending = set(tasks)
        # stop early once a finished source has a clear match: slow sources (GameSheet)
        # get a short grace period to report a competing game, then are cancelled
        while pending:
            timeout = deadline - time.time()
            if timeout <= 0:
                break
            _, pending = await asyncio.wait(pending, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
            got = [c for t in tasks if t.done() and not t.cancelled() and t.exception() is None for c in t.result()]
            if any(strong(c) for c in got):
                deadline = min(deadline, time.time() + EARLY_GRACE_S)
        for t in pending:
            t.cancel()
        for a, t in zip(tried, tasks):
            if t.done() and not t.cancelled() and t.exception() is None:
                if not t.result() and fetch.site_down(a.site, started):
                    results.append(dict(adapter=a.name, site=a.site, ok=False, error="not answering", candidates=[]))
                else:
                    code = next((x for x in (fetch.site_refused(h, started) for h in (a.site, *getattr(a, "hosts", ()))) if x), None) if not t.result() else None
                    results.append(dict(adapter=a.name, site=a.site, ok=True, candidates=t.result(), **(dict(error=f"the site answered {code}") if code else {})))
            elif t.done() and not t.cancelled() and t.exception() is not None:
                results.append(dict(adapter=a.name, site=a.site, ok=False, error=str(t.exception())[:120], candidates=[]))
            else:
                results.append(dict(adapter=a.name, site=a.site, ok=False, error="timed out", candidates=[]))
    live = [c for r in results for c in r["candidates"]]
    try:                                  # every game seen live goes into the index for next time
        from .. import gameindex
        gameindex.add_games([dict(c, source=c.get("adapter") or c.get("source")) for c in live if c.get("kind") == "protocol"])
    except Exception:
        pass
    try:                                  # a site that stopped giving games shows on the Status screen
        from .. import sitewatch
        sitewatch.note(f"{parsed['t1']}|{parsed['t2']}|{parsed['date']}", results)
    except Exception:
        pass
    out = decide(parsed, idx + live)
    if out["verdict"] == "none" and WEB_SEARCH:
        try:
            web = await asyncio.wait_for(WEB.find(parsed, tm, kb), WEB.budget_s)
        except Exception:
            web = []
        if web:
            out = dict(verdict="check", best=None, candidates=web)
        results.append(dict(adapter=WEB.name, site=WEB.site, ok=True, candidates=web))
    out.update(adapters=[dict(name="index", site=INDEX.site, ok=True, error=None, n=len(idx))] +
               [dict(name=r["adapter"], site=r["site"], ok=r["ok"], error=r.get("error"), n=len(r["candidates"])) for r in results],
               seconds=round(time.time() - started, 1))
    return out


def _exact_enough(parsed: dict, c: dict) -> bool:
    """The index may hold only some games of a source (those seen in earlier searches), so it
    answers alone only when the game's start time matches the header, or, with no usable
    header time, the game is on the date its source expects. Otherwise the live sources run too."""
    from .base import TIME_MATCH
    if "home and away are swapped on the site" in c.get("reasons", []):
        return False          # the same pair may have played twice at that time (NHL split squads)
    if any("written differently" in r for r in c.get("reasons", [])):
        return False          # the opponent only half matches: the live sources may know the real game (a header a day off)
    if TIME_MATCH in c.get("reasons", []):
        return True
    if header_utc(parsed) and c.get("start_utc"):
        return False
    a = {x.name: x for x in ADAPTERS}.get(c.get("adapter") or "")
    want = a.preferred_date(parsed) if a is not None and hasattr(a, "preferred_date") else parsed["date"]
    return c.get("date") == want and not (a is not None and getattr(a, "ambiguous_dates", False))


PLAYED_GUARD = True       # off only in the replay that measures it
COPIES_GUARD = True
LAST_LOOK = True
UP_RULE = True
NEAR_RULE = True
JV_GUARD = True
MINUTE_RULE = True


def _has_result(c: dict) -> bool:
    return bool(c.get("score")) or str(c.get("status") or "").lower() in ("final", "completed", "final/so", "final/ot")


def _swapped(c: dict) -> bool:
    return "home and away are swapped on the site" in c.get("reasons", [])


_COLOURS = re.compile(r"\b(white|black|blue|gold|red|navy|green|silver|orange|teal|maroon|grey|gray)\b", re.I)
_GENERIC = {"hockey", "club", "team", "junior", "jr", "elite", "academy", "white", "black", "blue", "gold", "red", "navy", "green", "premier", "youth", "association",
            "hc", "hk", "ha", "mha", "aaa", "aa", "st", "of", "de", "jv", "varsity", "girls", "boys", "high", "school", "college", "ice", "the", "and", "major", "minor"}


def _name_words(name: str) -> list:
    from ..lookup import strip_accents
    return [w for w in re.findall(r"[a-z]{2,}", strip_accents(name or "").lower().replace("'", "").replace("\u00f8", "o")) if w not in _GENERIC]


def same_club(a: str, b: str) -> bool:
    """Two entries' names for one club: a word in common that is more than the place both begin with
    ("Cincinnati Jr Cyclones" / "Jr. Cyclones Vondran", not "Minnesota Blue Ox" / "Minnesota Mullets")."""
    x, y = _name_words(a), _name_words(b)
    if not x or not y:
        return False
    common = set(x) & set(y)
    return bool(common) and (set(x) <= set(y) or set(y) <= set(x) or bool(common - ({x[0]} & {y[0]})))


def same_pair(a: dict, b: dict) -> bool:
    return (same_club(a["home"], b["home"]) and same_club(a["away"], b["away"])) or (same_club(a["home"], b["away"]) and same_club(a["away"], b["home"]))


def _score_key(a: dict, b: dict) -> bool:
    """The same result, whichever side each entry calls home."""
    x, y = (sorted(re.findall(r"\d+", c.get("score") or "")) for c in (a, b))
    return bool(x) and x == y


def own_season(c: dict) -> bool:
    """A club's own GameSheet season ("Cloquet High School Hockey - 2026/27") rather than the league's."""
    return bool(set(_name_words((c.get("league") or "").split("\u00bb")[0])) & (set(_name_words(c.get("home"))) | set(_name_words(c.get("away")))))


def off_s(c: dict, hu) -> float:
    """Seconds between a game's start and the header's; a day when the start is not known."""
    import datetime as _dt
    try:
        return abs((_dt.datetime.fromisoformat(c["start_utc"]) - hu).total_seconds())
    except Exception:
        return 86400.0


_CODE = re.compile(r"\b[A-Z]{3,5}\b")
_NO_CODE = {"AAA", "HIGH", "PREP", "NCDC", "ACHA", "NCAA", "USHS", "NEW", "THE", "ELITE", "GIRLS", "BOYS", "TEAM", "CLUB", "JV"}


def _named_apart(c: dict) -> bool:
    """A word on one of the names that makes it another team (age, JV, division), so the minute proves nothing."""
    # both teams one age group up, otherwise named as in the header: a tournament or season that puts the
    # year groups together (HB Detroit 9U - Little Caesars Farmington Hills 9U in the 10U division)
    if min(c["team_scores"]) >= 0.7 and all("plays in the" in r for r in c.get("reasons", [])[:2]):
        return False
    return any(re.search(r"plays in the|age group differs|level|national team|placeholder|guessed from one letter", r) for r in c.get("reasons", []))


def the_minute(parsed: dict, cands: list) -> dict | None:
    """No game has both names well enough, but exactly one game with both names partly right starts at
    the header's minute, and no other game fits the names better: that is the game ("Glenbrook North
    High School Varsity Green" for "Glenbrook North Spartans", "Kingston Canadians U11AA" for "KINGSTON
    AREA AA U11"). Measured on the 2026-27 sheet: 65 right, 0 wrong."""
    hu = header_utc(parsed)
    if not hu:
        return None
    lo, hi = (lambda c: min(c["team_scores"])), (lambda c: max(c["team_scores"]))
    codes = lambda t: {x for x in _CODE.findall(t or "") if x not in _NO_CODE}
    mine = codes(parsed.get("t1")) | codes(parsed.get("t2"))

    def fits(c):
        if lo(c) >= 0.65 or (lo(c) >= 0.6 and hi(c) >= 0.8) or (lo(c) >= 0.5 and hi(c) >= 0.95):
            return True
        # the club's code on both sides, a sponsor for the nickname ("CAC Traxx Coachlines" = CAC Canadians)
        weak = c["team_scores"].index(lo(c))
        site = (c["home"], c["away"])[weak if not _swapped(c) else 1 - weak]
        head = parsed.get("t1") if weak == 0 else parsed.get("t2")
        return lo(c) >= 0.3 and hi(c) >= 0.9 and bool(codes(head) & codes(site) & mine)
    proto = [c for c in cands if c.get("kind", "protocol") == "protocol" and not c.get("blocked")]
    at = [c for c in proto if off_s(c, hu) <= 300 and c.get("start_utc") and fits(c)]
    if len(at) != 1 or _named_apart(at[0]):
        return None
    from .nations import both_national
    if both_national(parsed) and any("plays in the" in r for r in at[0].get("reasons", [])):
        return None                      # Finland U18 - USA U18 is not the U17s' game of that evening
    return at[0] if all(lo(c) <= lo(at[0]) + 0.05 for c in cands) else None


def last_look(parsed: dict, best: dict, cands: list) -> dict | None:
    """The one game about to be answered, against what else was found. Returns the game to answer
    (the same one, or a better entry of it), or None when the analyst should pick."""
    import datetime as _dt
    hu = header_utc(parsed)
    proto = [c for c in cands if c is not best and c.get("kind", "protocol") == "protocol"]
    swapped = _swapped
    # the same game entered twice (the club's own season and the league's): the entry that was
    # played is the report (St. Andrew's - Shattuck in "SAC Hockey" never got a result; the Prep
    # Hockey Conference entry of the same minute did)
    if not _has_result(best) and best.get("start_utc"):
        try:
            t0 = _dt.datetime.fromisoformat(best["start_utc"])
            twins = [c for c in proto if _has_result(c) and c.get("start_utc")
                     and abs((_dt.datetime.fromisoformat(c["start_utc"]) - t0).total_seconds()) <= 300
                     and max(c["team_scores"]) >= 0.8 and min(c["team_scores"]) >= 0.45 and same_pair(best, c)]
        except ValueError:
            twins = []
        if len(twins) == 1:
            twins[0]["reasons"] = twins[0]["reasons"] + ["the same game is entered twice on the site; this entry has the result"]
            return twins[0]
    # the header names a colour squad and the pair's other game of that day is the squad's (NoCo Jr
    # Eagles White at 16:40, NoCo Jr Eagles at 20:10): the name and the time disagree
    for t in (parsed.get("t1") or "", parsed.get("t2") or ""):
        for col in _COLOURS.findall(t):
            has = lambda c: re.search(rf"\b{col}\b", f"{c.get('home')} {c.get('away')}", re.I)
            if not has(best) and any(has(c) and strong(c) and min(c["team_scores"]) >= 0.95 and c.get("date") == best.get("date") for c in proto):
                return None
    if not hu:
        return best
    mine = off_s(best, hu) if best.get("start_utc") else None
    if mine is None or mine < 1500:
        return best
    # the pair has another game at the header's very minute, home and away as in the header
    # (IFK Taby - Brinkens 18:20 beside Brinkens - IFK Taby 19:00)
    exact = [c for c in proto if off_s(c, hu) <= 300 and min(c["team_scores"]) >= 0.75 and not swapped(c)
             and not any("plays in the" in r for r in c.get("reasons", []))]
    if len(exact) == 1:
        return exact[0] if swapped(best) or strong(exact[0]) else None
    # neither game is at the header's time, and the other one has the header's home side (Varmdo -
    # Djurgarden 18:30 and Djurgarden - Varmdo 19:30 for a header at 17:30)
    if swapped(best) and any(strong(c) and not swapped(c) and off_s(c, hu) <= 3 * 3600 for c in proto):
        return None
    # more than a day away, and a name that is not quite the header's: another game
    if mine > 26 * 3600 and min(best["team_scores"]) < 0.95:
        return None
    # ... or at the header's clock time, exactly a day earlier or later: the header's date may be
    # the wrong one, so the analyst picks
    # (an hour off is a time zone mistake of the site or the header, common at USPHL)
    if not 3000 <= mine <= 4200 and any(strong(c) and abs(off_s(c, hu) - 86400) <= 300 and c.get("start_utc") for c in proto):
        return None
    # the game found is hours away, and near the header's time the same two clubs play under
    # another age label on the site (North Bay "U16" Trappers in the U18 league)
    if mine > 5 * 3600 and any(off_s(c, hu) <= 3600 and max(c["team_scores"]) >= 0.95
                               and any("age group differs" in r for r in c.get("reasons", [])) and min(c["team_scores"]) >= 0.28 for c in proto):
        return None
    return best


def decide(parsed: dict, cands: list) -> dict:
    """Score-ranked candidates -> Found (one strong game) / Check / None."""
    # the same game from the index and from its live source: keep the live one, since the
    # source may mark it uncertain (e.g. a game on the day before the header's)
    from .links import fix_link
    for c in cands:                      # links remembered in an older form
        c["url"] = fix_link(c.get("url") or "")
    live_urls = {c["url"] for c in cands if c.get("via") != "index"}
    cands = [c for c in cands if not (c.get("via") == "index" and c["url"] in live_urls)]
    # a blocked league's schedule first: other sources' look-alikes for its games are other games
    cands = sorted(cands, key=lambda c: (not c.get("blocked"), -c["confidence"]))
    seen_urls, unique = set(), []
    for c in cands:                      # the same game can appear under two phases of one league
        key = re.sub(r"&divisionId=\d+|\?tab=.*$", "", c["url"])
        if key not in seen_urls:
            seen_urls.add(key)
            unique.append(c)
    cands = unique
    strong_ones = [c for c in cands if strong(c) and c.get("kind", "protocol") == "protocol"]   # a results page is never a Found
    # schools have a boys' and a girls' team, and the header says "(W)" for the girls: a girls' league's
    # game is never the answer to a boys' header (Willmar - Princeton boys got the girls' 4-3)
    from .base import HIGH_SCHOOL
    other_side = lambda c: bool(HIGH_SCHOOL.search(parsed.get("comp") or "")) and any("girls'/women's game on the site" in r for r in c.get("reasons", []))
    strong_ones = [c for c in strong_ones if not other_side(c)]
    # a header that names a JV team is a JV game: when the site lists the pair's JV game and its
    # varsity game, the varsity one is another game (2297012, Providence - Carmel JV, 21 Nov)
    _jv = re.compile(r"\bJ\.?V\.?\b|junior varsity", re.I)
    if JV_GUARD and _jv.search(f"{parsed.get('t1', '')} {parsed.get('t2', '')}"):
        is_jv = lambda c: bool(_jv.search(f"{c.get('home', '')} {c.get('away', '')}"))
        jv_near = [c for c in cands if is_jv(c) and c["confidence"] >= 0.75 and min(c["team_scores"]) >= 0.7]
        if jv_near and any(not is_jv(c) for c in strong_ones):
            # the JV game is a real option: a varsity game is never "Found" over it (if the JV game
            # is not strong enough itself, the answer is Pick one with both listed)
            strong_ones = [c for c in strong_ones if is_jv(c)]
    # a team plays one game at a time: when a strong candidate starts at the header's time, strong
    # copies of the pair on another date are a different game (the Czech U18 pair on 17 and 18 Oct)
    from .base import TIME_MATCH as _TM
    _at = {c.get("date") for c in strong_ones if _TM in c.get("reasons", [])}
    if len(_at) == 1 and len(strong_ones) > 1:
        strong_ones = [c for c in strong_ones if c.get("date") in _at]
    # one game listed by two sources (hockeydata via two league sites, onlajny and hockeydata):
    # the same hockeydata game id, or both teams strong and the same start time to 5 minutes
    if len(strong_ones) > 1:
        import datetime as _dt
        ids = {(re.search(r"gameId=([0-9a-f-]{36})", c["url"]) or [None, None])[1] for c in strong_ones}
        starts = [c.get("start_utc") for c in strong_ones]
        same_id = None not in ids and len(ids) == 1
        same_time = False
        if all(starts):
            try:
                ts = [_dt.datetime.fromisoformat(x) for x in starts]
                same_time = (max(ts) - min(ts)).total_seconds() <= 300
            except Exception:
                pass
        # both sources must also agree on who is at home: split-squad games (NHL pre-season)
        # are the same pair at the same minute in two arenas
        one_way = len({"home and away are swapped on the site" in c.get("reasons", []) for c in strong_ones}) == 1
        # or: each of two or more sources lists exactly one such game on the same date, same home team
        srcs = [c.get("adapter") or c.get("source") for c in strong_ones]
        one_each = len(set(srcs)) == len(srcs) and len({c.get("date") for c in strong_ones}) == 1
        # one site, one minute, two different results (Lulea - MoDo U20 4-2 and 2-1): two games
        results2 = {c.get("score") for c in strong_ones if c.get("score")}
        two_games = LAST_LOOK and len(set(srcs)) < len(srcs) and len(results2) > 1 and not same_id
        if not two_games and (same_id or (same_time and one_way) or (one_each and one_way)):
            # keep the league's own page (a live source) over the bulk copy in the game list
            # the league's or federation's own page first; aggregators (onlajny) and the game list after
            weak = {"onlajny", "web search"}
            # a copy with a result beats an unplayed placeholder of the same game
            played = lambda c: bool(c.get("score")) or str(c.get("status") or "").lower() in ("final", "completed", "final/so", "final/ot")
            strong_ones = sorted(strong_ones, key=lambda c: (not played(c), (c.get("adapter") or c.get("source")) in weak, c.get("via") == "index", -c["confidence"]))[:1]
    # a game of these teams far from the header's time loses to another game of one of the
    # teams that starts right at the header's time (the pair's other game of a weekend)
    from .base import TIME_MATCH
    at_time = [c for c in cands if TIME_MATCH in c.get("reasons", []) and max(c["team_scores"]) >= 0.9]
    if at_time:
        strong_ones = [c for c in strong_ones if not any("h away from the header time" in r for r in c.get("reasons", []))]
    # tournaments sometimes list placeholder copies of a game that were never played: when
    # exactly one of the look-alikes has a result, that is the game (the header comes after it)
    if len(strong_ones) > 1:
        def _played(c):
            return bool(c.get("score")) or str(c.get("status") or "").lower() in ("final", "completed", "final/so", "final/ot")
        played = [c for c in strong_ones if _played(c)]
        # ...unless the header's time points at one of the others: the pair's other game of a
        # weekend series, not played yet when the game list was last read (USPHL NCDC, Fri and Sat:
        # Saturday's header got Friday's game because only Friday's had a score)
        # (a source's times can be a time zone off: USPHL lists western games in Eastern time, so
        # this only asks that another game is clearly closer to the header than the played one;
        # the start-time rule below then picks, or the analyst does)
        hu0 = header_utc(parsed)
        def _away_h(c):
            try:
                import datetime as _dt
                return abs((_dt.datetime.fromisoformat(c["start_utc"]) - hu0).total_seconds()) / 3600
            except Exception:
                return None
        def _is(c, test):
            h = _away_h(c)
            return h is not None and test(h)
        hp = _away_h(played[0]) if (hu0 and played) else None
        unplayed_at_time = bool(hp is not None and hp > 1.5
                                and any(_is(c, lambda h: h < hp - 1) for c in strong_ones if c is not played[0]))
        if len(played) == 1 and len(played) < len(strong_ones) and not (unplayed_at_time and PLAYED_GUARD):
            strong_ones = played
    # one game in a club's own season and in its league's, both with the result (Cloquet - Hibbing 4-1
    # in "Cloquet High School Hockey" and in the Minnesota league): the league's entry is the report
    if len(strong_ones) > 1 and LAST_LOOK:
        twice = [c for c in strong_ones if own_season(c) and any(
            o is not c and not own_season(o) and o.get("date") == c.get("date") and o.get("score") and _score_key(o, c) and same_pair(o, c)
            and off_s(o, header_utc(parsed) or 0) <= 7200 for o in strong_ones)]
        if len(twice) < len(strong_ones):
            strong_ones = [c for c in strong_ones if c not in twice]
    # Back-to-back games of the same pair: the header's time (Moscow time) decides when the
    # sources give start times; keep the one game starting within 100 minutes of it.
    hu = header_utc(parsed)
    if hu and len(strong_ones) > 1:
        import datetime as _dt
        def close(c):
            try:
                return abs((_dt.datetime.fromisoformat(c["start_utc"]) - hu).total_seconds()) <= 6000
            except Exception:
                return False
        timed = [c for c in strong_ones if c.get("start_utc")]
        near = [c for c in timed if close(c)]
        if len(timed) >= 2 and len(near) == 1:
            strong_ones = near
        elif len(near) >= 2 and (NEAR_RULE or len(near) == len(timed)):
            if NEAR_RULE:                 # the pair's game three hours earlier is out in any case
                strong_ones = near
            # two games of the pair an hour apart (Hamilton Steel - Burlington Eagles U12 AAA, 2209143:
            # 6:30 and 7:30 pm): the one at the header's minute is the game, when the others are
            # clearly later or earlier (45 min or more; closer than that, the analyst picks)
            off = lambda c: abs((_dt.datetime.fromisoformat(c["start_utc"]) - hu).total_seconds())
            exact = [c for c in near if off(c) <= 900]
            if len(exact) == 1 and all(off(c) >= 2700 for c in near if c is not exact[0]):
                strong_ones = exact
        if len(strong_ones) > 1 and len(near) >= 2 and COPIES_GUARD:
            # the pair can't start two games within 45 minutes of each other: those are copies of
            # one game (the other club's own entry of it, never played: Cyclones Academy - NY Dynamo
            # 15:30 "scheduled" beside NY Dynamo - Cyclones Academy 15:45, 4-2). The copy with the
            # result is the game; with none, or several, the one at the header's minute.
            t = lambda c: _dt.datetime.fromisoformat(c["start_utc"])
            if (max(map(t, near)) - min(map(t, near))).total_seconds() <= 2700:
                done = [c for c in near if _has_result(c)]
                pool = done or near
                exact = [c for c in pool if off_s(c, hu) <= 300]
                scores = {c.get("score") for c in done if c.get("score")}
                if len(done) == 1:
                    strong_ones = done
                elif len(scores) > 1:
                    # two results: two games of two teams of these clubs (Kitchener Jr. Rangers and
                    # Jr. Rangers Blue against Cambridge). Only a game at the header's minute with the
                    # header's home side is the one; otherwise the analyst picks
                    # (men's York - Waterloo and women's Waterloo - York start at the same minute: the
                    # header's home side tells them apart)
                    first = min(off_s(c, hu) for c in pool)
                    ok = [c for c in pool if off_s(c, hu) <= max(300, first) and (off_s(c, hu) <= 1200 or 3000 <= off_s(c, hu) <= 4200) and not _swapped(c)]
                    strong_ones = ok if len(ok) == 1 and all(off_s(c, hu) >= 600 + off_s(ok[0], hu) or _swapped(c) for c in pool if c is not ok[0]) else []
                    if not strong_ones:
                        return dict(verdict="check", best=None, candidates=cands[:8])
                elif len(exact) == 1 and all(off_s(c, hu) >= 600 for c in pool if c is not exact[0]):
                    strong_ones = exact
    # Home-and-home series: the same two teams on consecutive days. Tie-break by
    # 1) home/away orientation matching the header, 2) the adapter's preferred date
    # (HockeyTech: the day before, since header dates are UTC). Still ambiguous -> Check.
    if len(strong_ones) > 1:
        same_way = [c for c in strong_ones if "home and away are swapped on the site" not in c["reasons"]]
        if len(same_way) >= 1:
            strong_ones = same_way
    if len(strong_ones) > 1:
        # prefer candidates whose league name matches the competition hint
        from ..lookup import tokens, is_friendly
        import difflib
        cb, _, _ = tokens(parsed["comp"])
        if cb and not is_friendly(parsed["comp"]):
            def league_sim(c):
                lb, _, _ = tokens(c.get("league") or "")
                return difflib.SequenceMatcher(None, cb, lb).ratio() if lb else 0.0
            sims = [(league_sim(c), c) for c in strong_ones]
            best_sim = max(x[0] for x in sims)
            if best_sim >= 0.6:
                matching = [c for sm, c in sims if sm >= best_sim - 0.15]
                if len(matching) < len(strong_ones):
                    strong_ones = matching
    if len(strong_ones) > 1:
        # only an adapter that knows its date convention may pick between days;
        # everything else stays ambiguous and goes to Check
        by_name = {a.name: a for a in ADAPTERS}
        adapters_here = {c.get("adapter") or c.get("source") for c in strong_ones}
        if len(adapters_here) == 1:
            a = by_name.get(next(iter(adapters_here)))
            # sources without their own time-zone rule (European leagues) use the header date
            pd = a.preferred_date(parsed) if a and hasattr(a, "preferred_date") else parsed["date"]
            if a and getattr(a, "ambiguous_dates", False):
                pd = None
            pref = [c for c in strong_ones if c.get("date") == pd]
            strong_ones = pref if len(pref) == 1 else []
        else:
            strong_ones = []
    if not strong_ones and not any(strong(c) and not any("h away from the header time" in r for r in c.get("reasons", [])) for c in cands):
        # no game where both names match: one clearly matching team at the header's exact
        # start time is the game, provided exactly one such game exists
        anch = [c for c in cands if anchored(c) and c.get("kind", "protocol") == "protocol"]
        if len(anch) == 1 and LAST_LOOK and any(
                c is not anch[0] and min(c["team_scores"]) >= max(0.65, min(anch[0]["team_scores"]) + 0.1) and max(c["team_scores"]) >= 0.8
                and abs(c.get("time_diff_min", 999)) < abs(anch[0].get("time_diff_min", 999)) for c in cands):
            anch = []                    # Kingston U11 AA at the header's minute beside Kingston's AAA game 15 minutes earlier
        if len(anch) == 1:
            note = "one team and the exact start time match; the other team's name is written differently"
            if note not in anch[0]["reasons"]:    # the index's candidates are decided twice
                anch[0]["reasons"] = anch[0]["reasons"] + [note]
            # the club's own name, only another level word ("South Shore Kings 2013 Elite" for "South
            # Shore Kings 13U AAA"), against the header's other team at the header's minute
            weak = min(anch[0]["team_scores"])
            why = anch[0]["reasons"][anch[0]["team_scores"].index(weak)] if len(anch[0].get("reasons", [])) >= 2 else ""
            level_only = ("level differs" in why and weak >= 0.42 and max(anch[0]["team_scores"]) >= 0.95
                          and abs(anch[0].get("time_diff_min", 999)) <= 10)
            if weak >= 0.5 or level_only:
                strong_ones = anch
            else:
                # the other team looks like another club, not another spelling: offered first, the
                # analyst confirms (LI Royals 16U vs a Boston Americans 16U game against CT Polar Bears)
                anch[0]["reasons"] = anch[0]["reasons"] + ["the other team's name is quite different: check it is the same team"]
                cands.sort(key=lambda c: c is not anch[0])
    if not strong_ones and not any(strong(c) for c in cands):
        # one game, and only one, starting at the header's minute with both teams reasonably like
        # the header's names ("Jets" for "Chicago Jets 2012"): the time pins it down
        from .base import TIME_MATCH as _TM
        # a 15U team against a 16U team in the 16U division: the header itself says one of them
        # plays in the other's age group, so that division is no reason to doubt the game
        def _up(c):
            why = [(i, re.search(r"plays in the (\d{1,2})U division", r)) for i, r in enumerate(c.get("reasons", [])[:2])]
            ups = [m.group(1) for _, m in why if m]
            if len(ups) != 1 or not UP_RULE:
                return False
            from ..lookup import tokens
            return ups[0] in tokens(parsed["t1"])[1] | tokens(parsed["t2"])[1]
        off_min = lambda c: abs(c.get("time_diff_min", 999))
        pair = [c for c in cands if _TM in c.get("reasons", []) and c.get("kind", "protocol") == "protocol"
                and ((off_min(c) <= 10 and min(c["team_scores"]) >= 0.7) or (_up(c) and ((off_min(c) <= 10 and min(c["team_scores"]) >= 0.62)
                                                                                    or (off_min(c) <= 30 and min(c["team_scores"]) >= 0.7))))]
        # a game one age group off (the club's other team, or a team playing up) is shown as an
        # option to pick, never chosen on its own
        # (unless the competition itself names that age: a U18 team in an 'Elite Showcase U19AAA')
        comp_ages = set(re.findall(r"(?<!\d)(\d{1,2})(?=\s*U\b|U)|\bU\s*(\d{1,2})", parsed["comp"], re.I))
        comp_ages = {x for t in comp_ages for x in t if x}
        def _play_up_named(c):
            ups = [re.search(r"plays in the (\d{1,2})U division", r) for r in c.get("reasons", [])]
            ups = [m.group(1) for m in ups if m]
            return bool(ups) and all(a in comp_ages for a in ups)
        pair = [c for c in pair if not any("plays in the" in r for r in c.get("reasons", [])) or _play_up_named(c) or _up(c)]
        if len(pair) > 1:
            # the same game listed twice (a never-played placeholder in another division and the
            # real game with its result): the copy with a result is the game
            played = [c for c in pair if c.get("score") or str(c.get("status") or "").lower() in ("final", "completed", "final/so", "final/ot")]
            same = len({(c.get("start_utc"), c.get("home"), c.get("away")) for c in pair}) == 1
            if same and len(played) == 1:
                pair = played
        if len(pair) == 1:
            pair[0]["reasons"] = pair[0]["reasons"] + ["the only game starting at the header's time; both names are close, check them"]
            strong_ones = pair
    if not strong_ones and MINUTE_RULE and not any(strong(c) for c in cands):
        one = the_minute(parsed, cands)
        if one is not None:
            one["reasons"] = one["reasons"] + ["the only game of these names starting at the header's minute; one name is written differently, check it"]
            strong_ones = [one]
    # The header's teams and its time point at different games (the header names the wrong
    # opponent, or the wrong day): a game of both teams hours away from the header's time, and a
    # game of one of them at the header's exact time against someone else. Show both, choose neither.
    if len(strong_ones) == 1:
        from .base import at_header_time
        s = strong_ones[0]
        far = any("h away from the header time" in r for r in s.get("reasons", []))
        if far and any(c is not s and at_header_time(c) for c in cands):
            strong_ones = []
        elif min(s["team_scores"]) < 0.6 and any(
                c is not s and min(c["team_scores"]) >= 0.9 and any("h away from the header time" in r for r in c.get("reasons", []))
                for c in cands):
            strong_ones = []
    strong_ones = [c for c in strong_ones if not other_side(c)]
    if len(strong_ones) == 1 and LAST_LOOK:
        better = last_look(parsed, strong_ones[0], cands)
        strong_ones = [better] if better is not None else []
    if len(strong_ones) == 1:
        verdict = "found"
    elif cands:
        verdict = "check"
    else:
        verdict = "none"
    return dict(verdict=verdict, best=strong_ones[0] if verdict == "found" else None, candidates=cands[:8])
