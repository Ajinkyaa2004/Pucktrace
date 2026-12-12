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


def test_hidden_found_becomes_note(monkeypatch):
    """header 2308556: the Found link opened the OWHA home page"""
    S._STATE.clear()

    async def home(url):
        return True
    monkeypatch.setattr(S, "_redirects_home", home)
    r = asyncio.run(S.apply(result()))
    a = r["auto"]
    assert a["verdict"] == "check" and r["outcome"] == "check"
    c = a["candidates"][0]
    assert c["url"] == "https://www.owha.on.ca/division/0/14783/games" and c["report_url"] == URL
    assert c["hidden"] and c["blocked"] == "owha.on.ca" and "#2050145" in c["message"] and "2–3" in c["message"]
    assert len(a["candidates"]) == 1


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
