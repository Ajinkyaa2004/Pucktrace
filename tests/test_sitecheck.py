"""OWHA gamesheets hidden from the public (backend/sitecheck.py), no network.

Run: .venv/bin/python -m pytest -q tests/test_sitecheck.py
"""
import asyncio, sys
sys.path.insert(0, ".")
from backend import sitecheck as S

URL = "https://www.owha.on.ca/division/0/14783/gamesheet/2050145"


def result():
    best = dict(url=URL, site="owha.on.ca", home="Etobicoke Dolphins U15 AA", away="Stoney Creek Sabres U15 AA",
                score="2-3", confidence=0.95)
    return dict(outcome="found", why="Report found", auto=dict(verdict="found", best=best, candidates=[best]))


def test_hidden_gamesheet_opens_on_the_u22_site(monkeypatch):
    """header 2308556: the Found link opened the OWHA home page; the U22 Elite site shows the same game"""
    S._STATE.clear()

    async def home(url):
        return True
    monkeypatch.setattr(S, "_redirects_home", home)
    r = result()
    r["why"] = "Report found automatically on owha.on.ca (95% confidence)"
    r = asyncio.run(S.apply(r))
    a = r["auto"]
    c = a["best"]
    assert a["verdict"] == "found" and r["outcome"] == "found"
    assert c["url"] == "https://www.owhlu22elite.ca/division/1594/14813/game/view/2050145" and c["site"] == "owhlu22elite.ca"
    assert c["report_url"] == URL and c["games_url"] == "https://www.owha.on.ca/division/0/14783/games"          # OWHA's own links stay beside it
    assert "#2050145" in c["message"] and "owhlu22elite.ca" in r["why"] and len(a["candidates"]) == 1
    from backend.replay import canonical, same_game
    assert same_game(canonical(c["url"]), canonical(URL))


def test_shown_again_stays_found(monkeypatch):
    S._STATE.clear()

    async def page(url):
        return False
    monkeypatch.setattr(S, "_redirects_home", page)
    r = asyncio.run(S.apply(result()))
    assert r["auto"]["verdict"] == "found" and r["auto"]["best"]["url"] == URL


def test_other_sites_untouched(monkeypatch):
    S._STATE.clear()
    called = []

    async def home(url):
        called.append(url)
        return True
    monkeypatch.setattr(S, "_redirects_home", home)
    r = result()
    r["auto"]["best"]["url"] = r["auto"]["candidates"][0]["url"] = "https://www.owhlu22elite.ca/division/0/14813/gamesheet/2014795"
    asyncio.run(S.apply(r))
    assert not called and r["auto"]["verdict"] == "found"


def test_list_pages_are_not_reports():
    """an analyst's link to a whole day or league names no game, so nothing is 'missed' or 'wrong' against it"""
    from backend.sheet_report import is_game_link
    for u in ("https://stats.swehockey.se/GamesByDate/2026-12-19/ByTime/null", "https://www.owha.on.ca/division/0/14787/games", "https://www.owha.on.ca/",
              "https://www.ushr.com/neprep/scores", "https://www.neajbhl.ca/leagues/schedules.cfm?clientid=7076&leagueid=34860"):
        assert not is_game_link(u), u
    for u in ("https://gamesheetstats.com/seasons/1/games/3221978?tab=box-score", "https://www.federalhockey.com/stats#/182/game/1309258", "https://caha.com/gamecenter/?game=58882",
              "https://www.tier1hockeyfederation.com/gamecenter-widget/?game=84012&league=5", "https://www.saahl.ca/leagues/hockey_boxscores.cfm?clientID=1&leagueID=2&gameID=2569006"):
        assert is_game_link(u), u
