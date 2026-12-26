"""Leagues whose reports PuckTrace can't read: the answer is the page to open and what to do there.

Run: .venv/bin/python -m pytest -q tests/test_blocked.py      (no network)
"""
import asyncio, sys
sys.path.insert(0, ".")
from backend import lookup
from backend.adapters import blocked as B, decide


def note(header):
    p = lookup.parse_header(header)
    assert B.Blocked().applies(p, {}, {}), header
    d = decide(p, asyncio.run(B.Blocked().find(p, {}, {})))
    assert d["verdict"] == "check"
    return d["candidates"][0]


def test_gthl_shows_the_schedule_and_the_day():
    c = note("[2291868] Humber Valley Sharks U14 AA 0 - 0 Toronto Eagles U14 AA | GTHL U14 | 2026-12-15T03:55:00 | RL:8")
    assert c["url"] == "https://gthlcanada.com/schedule/" and c["date"] == "2026-12-14"            # 7:55 pm the evening before in Toronto
    assert "From and To to 14 Dec 2026" in c["todo"] and "7:55 pm Toronto time" in c["todo"] and "login" in c["message"]


def test_other_closed_sites():
    for h, site in (("[1] Trois-Rivieres Estacades - Bishop Kearney Selects 18U AAA | Ligue de developpement du hockey M18 AAA du Quebec | 2026-12-18T21:00:00", "m18aaa.com"),
                    ("[1] HS Berkshire School Bears - HS Kent School Lions | NEPSAC (W) | 2026-12-05 23:30:00", "girlsprephockey.us"),
                    ("[1] HS Kent School Lions - HS Taft School Rhinos | New England Prep School Athletic Council | 2026-12-05 23:30:00", "ushr.com"),
                    ("[1] Gyergyoi Hoki Klub 0 - 0 DEAC | Erste Liga | 2026-12-18T19:30:00 | RL:8", "ersteliga.hu")):
        c = note(h)
        assert c["blocked"] == site and c["reasons"] and c["url"].startswith("https://"), h


def test_a_real_game_still_wins():
    from backend.adapters.base import score_candidate
    p = lookup.parse_header("[1] Toronto Marlboros U15 AAA 0 - 0 Vaughan Kings U15 AAA | GTHL U15 | 2026-12-05T03:40:00")
    g = dict(source="GameSheet", adapter="GameSheet", site="gamesheetstats.com", league="GTHL Playoffs U15 AAA", home="Toronto Marlboros U15", away="Vaughan Kings U15",
             date="2026-12-04", start_utc="2026-12-05T00:40", score="1-2", status="final", kind="protocol", url="https://gamesheetstats.com/seasons/1/games/2")
    score_candidate(g, p, g["league"])
    d = decide(p, asyncio.run(B.Blocked().find(p, {}, {})) + [g])
    assert d["verdict"] == "found" and d["best"]["url"] == g["url"]
