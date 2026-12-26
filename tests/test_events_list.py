"""Hockey Canada and eSportsDesk games in the game list; a site that refuses the server is named.

Run: .venv/bin/python -m pytest -q tests/test_events_list.py      (no network)
"""
import asyncio, sys, time
sys.path.insert(0, ".")
sys.path.insert(0, "tests")
import test_esportsdesk as TE
import test_hockeycanada as TH
from backend import fetch, gameindex, harvest, lookup
from backend.adapters import decide, esportsdesk as E, hockeycanada as H, run_all
from backend.adapters.base import score_candidate


def test_events_go_into_the_list(monkeypatch):
    async def hc(url, **k):
        import json
        if "getExhibitionData" in url:
            return json.dumps(TH.model(TH.PRE))
        return TH.page(TH.model(TH.U17), None) if "world-u17" in url else TH.page(TH.model(""), "1168")

    async def es(url, **k):
        if "hockey_boxscores" in url:
            return "December 10th, 2026<br />8:00PM"
        return TE.MANDI if "leagueid=33139" in url and "monthID=12,2026" in url else ""
    rows = []
    monkeypatch.setattr(H, "get_text", hc)
    monkeypatch.setattr(E, "get_text", es)
    monkeypatch.setattr(gameindex, "add_games", lambda g: rows.extend(g) or len(g))
    r = asyncio.run(harvest.harvest_events(log=lambda *_: None))
    assert r["games"] == len(rows) and r["read"]["IIHF World Junior Championship 2027 pre-tournament"] == 7
    p = lookup.parse_header("[2313830] Sweden U20 2 - 3 Canada U20 | Friendly match | 2026-12-23T02:00:00 | RL:5")
    near = [dict(g, adapter=g["source"], kind="protocol", via="index") for g in rows if g["date"] in ("2026-12-22", "2026-12-23")]
    for g in near:
        score_candidate(g, p, g["league"])
    d = decide(p, near)
    assert d["verdict"] == "found" and d["best"]["url"].endswith("/stats/game-summary/5898")
    mandi = [g for g in rows if g["source"] == "esportsdesk"]
    assert mandi and all(g["start_utc"] for g in mandi) and all("gameID=" in g["url"] for g in mandi)


def test_a_refusing_site_is_named():
    t = time.time()
    fetch._REFUSED["www.neajbhl.ca"] = (403, time.time())
    try:
        assert fetch.site_refused("neajbhl.ca", t) == 403 and fetch.site_refused("ajfhl.ca", t) is None
        assert fetch.site_refused("neajbhl.ca", time.time() + 5) is None
        assert "neajbhl.ca" in E.ESportsDesk().hosts
    finally:
        fetch._REFUSED.pop("www.neajbhl.ca", None)
