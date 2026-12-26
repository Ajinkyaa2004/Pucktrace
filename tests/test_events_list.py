"""Hockey Canada games in the game list; a site that turns the server away is named, with its schedule.

Run: .venv/bin/python -m pytest -q tests/test_events_list.py      (no network)
"""
import asyncio, sys, time
sys.path.insert(0, ".")
sys.path.insert(0, "tests")
import test_hockeycanada as TH
from backend import fetch, gameindex, harvest, lookup
from backend.adapters import decide, esportsdesk as E, hockeycanada as H
from backend.adapters.base import score_candidate


def test_events_go_into_the_list(monkeypatch):
    async def hc(url, **k):
        import json
        if "getExhibitionData" in url:
            return json.dumps(TH.model(TH.PRE))
        return TH.page(TH.model(TH.U17), None) if "world-u17" in url else TH.page(TH.model(""), "1168")

    rows = []
    monkeypatch.setattr(H, "get_text", hc)
    monkeypatch.setattr(gameindex, "add_games", lambda g: rows.extend(g) or len(g))
    r = asyncio.run(harvest.harvest_events(log=lambda *_: None))
    assert r["games"] == len(rows) and r["read"]["IIHF World Junior Championship 2027 pre-tournament"] == 7
    p = lookup.parse_header("[2313830] Sweden U20 2 - 3 Canada U20 | Friendly match | 2026-12-23T02:00:00 | RL:5")
    near = [dict(g, adapter=g["source"], kind="protocol", via="index") for g in rows if g["date"] in ("2026-12-22", "2026-12-23")]
    for g in near:
        score_candidate(g, p, g["league"])
    d = decide(p, near)
    assert d["verdict"] == "found" and d["best"]["url"].endswith("/stats/game-summary/5898")


def test_a_refusing_site_is_named():
    t = time.time()
    fetch._REFUSED["www.neajbhl.ca"] = (403, time.time())
    try:
        assert fetch.site_refused("neajbhl.ca", t) == 403 and fetch.site_refused("ajfhl.ca", t) is None
        assert fetch.site_refused("neajbhl.ca", time.time() + 5) is None
        assert "neajbhl.ca" in E.ESportsDesk().hosts
    finally:
        fetch._REFUSED.pop("www.neajbhl.ca", None)


def test_a_site_that_turns_the_server_away_gives_its_schedule(monkeypatch):
    async def none(url, **k):
        return None
    monkeypatch.setattr(E, "get_text", none)
    monkeypatch.setattr(H, "get_text", none)
    for h, a, site, when in (("[2316429] Cold Lake Jr B Ice 0 - 0 St. Paul Canadiens | North Eastern Alberta Junior B Hockey League | 2026-12-19T05:00:00 | RL:8", E.ESportsDesk(), "neajbhl.ca", "8:00 pm"),
                             ("[2313830] Sweden U20 2 - 3 Canada U20 | Friendly match | 2026-12-23T02:00:00 | RL:5", H.HockeyCanada(), "hockeycanada.ca", "5:00 pm")):
        p = lookup.parse_header(h)
        d = decide(p, asyncio.run(a.find(p, {}, {})))
        c = d["candidates"][0]
        assert d["verdict"] == "check" and c["blocked"] == site and when in c["when"] and site in c["url"] and p["t1"] in c["todo"], (d["verdict"], c)
