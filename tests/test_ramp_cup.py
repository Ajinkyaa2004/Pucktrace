"""RAMP tournament read from the classic JSON API (Waterloo USA/Canada Cup on owha.on.ca), no network.

Run: .venv/bin/python -m pytest -q tests/test_ramp_cup.py
"""
import asyncio, sys
sys.path.insert(0, ".")
from backend import lookup
from backend.adapters import ramp as R, decide

GAMES = [{"GID": 2136134, "sDate": "2026-12-05T12:30:00", "HomeTeamName": "NAHA White 19U AAA (3)",
          "AwayTeamName": "Ottawa Senators U22 #2350 (1)", "HomeDivision": "U22AA", "homeDID": 20118, "CATID": None,
          "completed": True, "homeScore": 1, "awayScore": 3}]


def test_usa_canada_cup(monkeypatch):
    """header 2304033 was Not found; the analyst used owha.on.ca/division/0/20118/gamesheet/2136134"""
    async def fake(url, **k):
        return GAMES if "/api/leaguegame/get/3133/14440/" in url else []
    monkeypatch.setattr(R, "get_json", fake)
    p = lookup.parse_header("[2304033] NAHA White 19U AAA 0 - 0 Ottawa Senators U22 | USA/Canada Cup | 2026-12-05T20:30:00 | RL:8")
    tm = {"t1n": {"best": None}, "t2n": {"best": None}}
    a = R.Ramp()
    assert a.applies(p, tm, {})
    d = decide(p, asyncio.run(a.find(p, tm, {})))
    assert d["verdict"] == "found" and d["best"]["url"].endswith("/division/0/20118/game/view/2136134")
