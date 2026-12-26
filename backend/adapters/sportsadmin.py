"""stats.sportsadmin.dk (Denmark): per-tournament schedule pages with date, teams and a
game-sheet link. Current tournaments and their game dates are kept in
data/sportsadmin_tournaments.json (refresh with: python -m backend.adapters.sportsadmin)."""
from __future__ import annotations
import re, html, json, asyncio, datetime
from pathlib import Path
from ..fetch import get_text
from .base import Adapter, score_candidate, days_apart, local_to_utc

DATA = Path(__file__).resolve().parent.parent.parent / "data" / "sportsadmin_tournaments.json"
SCHED = "https://stats.sportsadmin.dk/schedule.aspx?TournamentID={tid}"
_SKIP = re.compile(r"\btest|fjernes", re.I)       # test tournaments, and "games to be removed after the split"
SHEET = "https://stats.sportsadmin.dk/gamesheet2.aspx?GameId={gid}"


def parse_schedule(page: str):
    name = re.search(r'<(?:h1|h2|h3|span)[^>]*id="[^"]*[Tt]ourn[^"]*"[^>]*>([^<]+)', page)
    games = []
    for r in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        m = re.search(r"GameId=(\d+)", r)
        if not m:
            continue
        cells = [c.strip() for c in html.unescape(re.sub(r"<[^>]+>", "|", r)).split("|") if c.strip()]
        d = next((c for c in cells if re.fullmatch(r"\d{2}-\d{2}-\d{4}", c)), None)
        if not d:
            continue
        i = cells.index(d)
        rest = [c for c in cells[i + 1:] if not re.fullmatch(r"\d{1,2}:\d{2}|View|Open|\d+\s*-\s*\d+", c)]
        # rest: arena, home, away
        if len(rest) < 3:
            continue
        sc = next((c for c in cells if re.fullmatch(r"\d+\s*-\s*\d+", c)), None)
        tm_ = next((c for c in cells[i + 1:] if re.fullmatch(r"\d{1,2}:\d{2}", c)), None)
        games.append(dict(gid=m.group(1), date=f"{d[6:]}-{d[3:5]}-{d[:2]}", home=rest[1], away=rest[2], score=sc.replace(" ", "") if sc else None, time=tm_))
    return (name.group(1).strip() if name else ""), games


def load():
    try:
        return json.loads(DATA.read_text())
    except Exception:
        return {}


class SportsAdmin(Adapter):
    name = "sportsadmin"
    site = "stats.sportsadmin.dk"

    def applies(self, parsed, tm, kb):
        c = parsed["comp"].lower()
        if any(k in c for k in ("denmark", "danish", "metal", "u19", "u17", "u16", "friendl", "division")):
            return bool(load())
        for key in ("t1n", "t2n"):
            b = tm[key]["best"] or (tm[key]["candidates"][0] if tm[key]["candidates"] else None)
            if b and str(b.get("country") or "").lower() == "denmark":
                return True
        return False

    async def find(self, parsed, tm, kb):
        tours = load()
        near = [tid for tid, t in tours.items() if any(days_apart(parsed["date"], d) in (0, 1) for d in t.get("dates", []))]
        # the saved dates are a snapshot: games scheduled after it (or a season's later rounds)
        # are missing from it, so a tournament already under way counts too
        running = [tid for tid, t in tours.items() if tid not in near and t.get("dates") and t["dates"][0] <= parsed["date"]
                   and not _SKIP.search(t.get("name") or "")]
        near = near + sorted(running, key=lambda tid: -len(tours[tid].get("dates", [])))
        # the header's own league first ('Denmark U19' -> the U19 tournaments), then the rest, a few
        # pages at a time: 30 schedule pages at once made the site answer none of them (Vojens U19 -
        # Aalborg U19 and Rungsted - Gentofte found nothing on the office PC)
        rel = relevance(parsed)
        near = sorted(near[:30], key=lambda tid: -rel(tours[tid].get("name") or ""))
        from .nations import both_national
        if both_national(parsed):           # Sweden U20 - Canada U20: only the national teams' tournaments
            near = [tid for tid in near if re.search(r"nation|landshold", tours[tid].get("name") or "", re.I)]
        first = [tid for tid in near if rel(tours[tid].get("name") or "") > 0] or near[:8]
        rest = [tid for tid in near if tid not in first]
        out, sem = [], asyncio.Semaphore(3)
        read = set()

        async def one(tid):
            # the site needs 2-3 s for a page and more when asked for several: three at a time, and
            # as long as a slow answer takes
            async with sem:
                if out and tid in rest:
                    return
                page = await get_text(SCHED.format(tid=tid), ttl=1800, timeout=25)
                if page:
                    read.add(tid)
                    self._read([tid], [page], tours, parsed, out)
        for batch in (first, rest):
            if batch and not out:
                await asyncio.gather(*[one(tid) for tid in batch], return_exceptions=True)
                # a page of the header's own league that didn't come: once more (Gladsaxe - Esbjerg,
                # 13 Dec, was "Not found" beside three games of the same league that were found)
                again = [tid for tid in batch if tid not in read]
                if not out and again and batch is first:
                    await asyncio.gather(*[one(tid) for tid in again], return_exceptions=True)
        return out

    def _read(self, near, pages, tours, parsed, out):
        for tid, page in zip(near, pages):
            if isinstance(page, Exception):
                continue
            if not page:
                continue
            tname, games = parse_schedule(page)
            for g in games:
                if days_apart(parsed["date"], g["date"]) not in (0, 1):
                    continue
                cand = dict(source=self.name, site=self.site, league=tname or tours[tid].get("name", ""), home=g["home"], away=g["away"], date=g["date"],
                            score=g["score"], status=None, kind="protocol", adapter=self.name, url=SHEET.format(gid=g["gid"]),
                            start_utc=local_to_utc(g["date"], g.get("time"), "Europe/Copenhagen"))
                score_candidate(cand, parsed, cand["league"])
                if min(cand["team_scores"]) >= 0.6:
                    out.append(cand)


def relevance(parsed):
    """How well a tournament's name fits the header: its age group ('U19'), women's or men's senior
    league, Metal Ligaen, or a division. 0 = nothing in common (still read, after the others)."""
    text = " ".join([parsed.get("comp") or "", parsed.get("t1") or "", parsed.get("t2") or ""]).lower()
    ages = set(re.findall(r"\bu\s?(\d{2})\b", text))
    women = bool(re.search(r"\(w\)|women|kvinde|ladies|girls|pige", text))
    words = [w for w in ("metal", "division", "oldboys", "mhl", "skåne") if w in text]
    if "denmark2" in text.replace(" ", "") or "denmark 2" in text:
        words.append("division")

    def rel(name):
        n = name.lower()
        r = 0
        if ages and any(f"u{a}" in n.replace(" ", "") for a in ages):
            r += 2
        if women and ("kvinde" in n or "pige" in n):
            r += 2
        r += sum(1 for w in words if w in n)
        if not ages and not women and re.search(r"\bu\d{1,2}\b|kvinde|pige", n):
            r -= 1                       # a senior header: youth and women's tournaments last
        return r
    return rel


async def harvest(lo=2280, hi=2480, season="2026-2027", keep=None) -> dict:
    """Every tournament of the season, and (keep) its games for the game list. The site is slow and
    answers nothing when asked for many pages at once: two at a time, a page that didn't come once
    more, and a tournament that still didn't come keeps its saved entry."""
    found, failed, rows = {}, [], 0
    sem = asyncio.Semaphore(2)

    async def one(tid):
        nonlocal rows
        async with sem:
            page = await get_text(SCHED.format(tid=tid), ttl=1800, timeout=40, keep=False)
        if not page:
            failed.append(tid)
            return
        name, games = parse_schedule(page)
        if games and (season in name or any(g["date"] >= season[:4] + "-07-01" for g in games)):
            found[str(tid)] = dict(name=name, dates=sorted({g["date"] for g in games}), games=len(games))
            if keep and not _SKIP.search(name):
                rows += keep([dict(url=SHEET.format(gid=g["gid"]), source="sportsadmin", site="stats.sportsadmin.dk", gid=g["gid"], date=g["date"], time=g["time"],
                                   start_utc=local_to_utc(g["date"], g["time"], "Europe/Copenhagen"), home=g["home"], away=g["away"], league=name, status=None,
                                   score=g["score"] if g["date"] < datetime.date.today().isoformat() and g["score"] != "0-0" else None) for g in games])
    await asyncio.gather(*[one(t) for t in range(lo, hi)])
    again, failed = failed, []
    if len(again) < (hi - lo) * 0.8:             # otherwise the site is closed to this computer
        await asyncio.gather(*[one(t) for t in again])
    saved = {**load(), **found}
    if found:
        DATA.write_text(json.dumps(dict(sorted(saved.items(), key=lambda x: int(x[0]))), ensure_ascii=False, indent=1))
    return dict(tournaments=len(found), saved=len(saved), games=rows, unread=len(again if not found else failed))


if __name__ == "__main__":
    print(asyncio.run(harvest()))
