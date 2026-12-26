"""stats.sportsadmin.dk (Denmark): the header's own tournament is read first, a few pages at a time.

Run: .venv/bin/python -m pytest -q tests/test_sportsadmin.py      (no network)
"""
import asyncio, sys
sys.path.insert(0, ".")
from backend import lookup
from backend.adapters import sportsadmin as S

ROW = ("<table><tr><td>29-11-2026</td><td>13:45</td><td>Sydjysk Sparekasse Arena</td><td>Vojens</td><td>Aalborg</td>"
       "<td class='uk-text-center'>4 - 2</td><td class='uk-text-center'><a href='/gamesheet2.aspx?GameId=75900'>Open</a></td></tr></table>")


def test_u19_reads_u19_tournaments_first(monkeypatch):
    """header 2227979 was Not found on the office PC; its game is in U19.1 Vest (2319)"""
    seen = []

    async def fake(url, **k):
        seen.append(url)
        return ROW if url.endswith("=2319") else ""
    monkeypatch.setattr(S, "get_text", fake)
    p = lookup.parse_header("[2227979] Vojens U19 0 - 0 Aalborg U19 | Denmark U19 | 2026-11-29T15:45:00 | RL:8")
    c = asyncio.run(S.SportsAdmin().find(p, {}, {}))
    assert c and c[0]["url"].endswith("GameId=75900") and c[0]["confidence"] >= 0.9
    assert len(seen) <= 8 and all("U19" in S.load()[u.rsplit("=", 1)[1]]["name"] for u in seen)


def test_senior_header_prefers_divisions():
    rel = S.relevance(lookup.parse_header("[2200688] Rungsted IK - Gentofte Stars | Denmark2 | 2026-11-25 21:50:00"))
    assert rel("Divisionen 2026-2027") > rel("U19.1 Vest 2026-2027")


def test_a_page_that_did_not_come_is_read_again(monkeypatch):
    """header 2200709 (13 Dec) was Not found beside three games of its league that were found: the
    slow site had not answered in time"""
    asked = []

    async def fake(url, **k):
        asked.append(url)
        return ROW.replace("29-11-2026", "13-12-2026").replace("13:45", "10:35").replace("Vojens", "Gladsaxe").replace("Aalborg", "Esbjerg") if url.endswith("=2318") and asked.count(url) > 1 else None
    monkeypatch.setattr(S, "get_text", fake)
    p = lookup.parse_header("[2200709] Gladsaxe Bears 0 - 0 Esbjerg IK | Denmark2 | 2026-12-13T12:35:00 | RL:8")
    c = asyncio.run(S.SportsAdmin().find(p, {}, {}))
    assert c and c[0]["home"] == "Gladsaxe" and c[0]["confidence"] >= 0.85


def test_harvest_puts_games_in_the_list(monkeypatch, tmp_path):
    async def fake(url, **k):
        tid = url.rsplit("=", 1)[1]
        return {"2319": "<span id='x_label_TournamentName'>".replace("'", '"') + "U19.1 Vest 2026-2027</span>" + ROW}.get(tid, "<html>empty</html>")
    monkeypatch.setattr(S, "get_text", fake)
    monkeypatch.setattr(S, "DATA", tmp_path / "t.json")
    kept = []
    r = asyncio.run(S.harvest(2318, 2321, keep=lambda g: kept.extend(g) or len(g)))
    assert r["tournaments"] == 1 and r["games"] == 1 and r["unread"] == 0
    assert kept[0]["start_utc"] == "2026-11-29T12:45" and kept[0]["score"] == "4-2" and kept[0]["league"].startswith("U19.1 Vest")


def test_national_teams_read_only_national_tournaments(monkeypatch):
    """two national teams' friendly used to read 30 club tournaments, 2-3 s each"""
    asked = []

    async def fake(url, **k):
        asked.append(url)
        return ""
    monkeypatch.setattr(S, "get_text", fake)
    p = lookup.parse_header("[1] Sweden U20 2 - 3 Canada U20 | Friendly match | 2026-12-23T02:00:00 | RL:5")
    asyncio.run(S.SportsAdmin().find(p, {}, {}))
    assert len(asked) <= 6
