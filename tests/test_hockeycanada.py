"""Hockey Canada events (World Juniors pre-tournament, World U17 Challenge).

Run: .venv/bin/python -m pytest -q tests/test_hockeycanada.py      (no network)
"""
import asyncio, json, sys
sys.path.insert(0, ".")
from backend import lookup
from backend.adapters import hockeycanada as H, decide
from backend.replay import canonical, same_game

PRE = """5890 | Germany | Switzerland | 0-6 | completed | 2026-12-17T19:00:00-06:00
5891 | Canada | Finland | 4-2 | completed | 2026-12-18T19:30:00-06:00
5892 | Switzerland | Slovakia | 1-2 | completed | 2026-12-19T13:00:00-06:00
5894 | Canada | Sweden | 5-2 | completed | 2026-12-20T17:00:00-06:00
5897 | United States | Latvia | 5-0 | completed | 2026-12-21T19:00:00-06:00
5898 | Canada | Sweden | 3-2 | completed | 2026-12-22T17:00:00-06:00
5901 | Czechia | United States | 1-7 | completed | 2026-12-23T19:00:00-06:00"""
U17 = """5835 | Czechia | Canada White | 6-4 | completed | 2026-11-01T15:30:00-05:00
5838 | United States | Canada Red | 4-6 | completed | 2026-11-02T19:30:00-05:00
5846 | Canada White | Canada Red | 4-8 | completed | 2026-11-07T15:30:00-05:00"""


def model(text):
    out = []
    for line in text.splitlines():
        i, a, h, s, st, t = [x.strip() for x in line.split("|")]
        out.append({"date": t[:10], "games": [{"GameOverview": {"id": int(i), "status": st, "startDateTime": t,
                    "away": {"name": a, "score": s.split("-")[0]}, "home": {"name": h, "score": s.split("-")[1]}}}]})
    return {"dateGames": out}


def page(main, ex):
    data = {"props": {"pageProps": {"page": {"zones": {"LeftContentZone": [{"customData": {"languageCode": "en-ca", "eventId": "7", "subseasonId": "1144",
            "exhibitionId": ex, "modelTournament": main}}]}}}}}
    return f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script></html>'


def answer(monkeypatch, header):
    async def fake(url, **k):
        if "getExhibitionData" in url:
            assert "exhibitionId=1168" in url and "subseasonId=1144" in url and "eventId=7" in url
            return json.dumps(model(PRE))
        return page(model(U17), None) if "world-u17" in url else page(model(""), "1168")
    monkeypatch.setattr(H, "get_text", fake)
    p = lookup.parse_header(header)
    a = H.HockeyCanada()
    if not a.applies(p, {}, {}):
        return "not asked", ""
    d = decide(p, asyncio.run(a.find(p, {}, {})))
    return d["verdict"], (d["best"] or {}).get("url", "")


BASE = "https://www.hockeycanada.ca/en-ca/team-canada/men/junior/2026-27/world-championship/stats/game-summary/"


def test_world_juniors_pre_tournament(monkeypatch):
    for header, gid in (("[2310232] Finland U20 2 - 4 Canada U20 | Friendly match | 2026-12-19T05:30:00 | RL:5", "5891"),
                        ("[2313830] Sweden U20 2 - 3 Canada U20 | Friendly match | 2026-12-23T02:00:00 | RL:5", "5898"),
                        ("[2] Canada U20 - Sweden U20 | Friendly match | 2026-12-21 02:00:00", "5894"),
                        ("[3] USA U20 0 - 0 Latvia U20 | Friendly match | 2026-12-22T04:00:00 | RL:5", "5897"),
                        ("[4] USA U20 0 - 0 Czechia U20 | Friendly match | 2026-12-24T04:00:00 | RL:5", "5901")):
        assert answer(monkeypatch, header) == ("found", BASE + gid), header


def test_world_u17_challenge(monkeypatch):
    for header, gid in (("[2261123] Team Canada White U17 4 - 6 Czechia U17 | World Hockey Challenge U17 | 2026-11-01T23:30:00 | RL:5", "5835"),
                        ("[2261127] Team Canada Red U17 6 - 4 USNTDP U17 | World Hockey Challenge U17 | 2026-11-03T03:30:00 | RL:5", "5838"),
                        ("[2284130] Team Canada White U17 4 - 8 Team Canada Red U17 | World Hockey Challenge U17 | 2026-11-07T23:30:00 | RL:5", "5846")):
        v, u = answer(monkeypatch, header)
        assert v == "found" and u.endswith("/world-u17/2026/schedule-results/stats/game-summary/" + gid), (header, v, u)


def test_only_asked_for_its_events(monkeypatch):
    for header in ("[1] Finland U18 0 - 0 Canada U18 | Friendly match | 2026-12-19T05:30:00",            # another age group
                   "[1] Finland U20 (W) 0 - 0 Canada U20 (W) | Friendly match | 2026-12-19T05:30:00",
                   "[1] Finland U20 0 - 0 Canada U20 | Friendly match | 2026-10-19T05:30:00",
                   "[1] Toronto Titans U20 0 - 0 Barrie Colts U20 | Friendly match | 2026-12-19T05:30:00"):
        assert answer(monkeypatch, header)[0] == "not asked", header


def test_same_game_links():
    a = canonical(BASE + "5891#playbyplay")
    assert same_game(a, canonical(BASE + "5891"))
    assert not same_game(a, canonical("https://www.gohl.ca/stats/game-center/5891"))          # another system's game 5891
