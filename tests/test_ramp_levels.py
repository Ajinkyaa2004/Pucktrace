"""OWHA's other leagues: only the levels headers ask for, and never another level of the same club.

Run: .venv/bin/python -m pytest -q tests/test_ramp_levels.py      (no network)
"""
import asyncio, json, sys
from pathlib import Path
sys.path.insert(0, ".")
from backend import harvest as H, lookup
from backend.adapters import decide
from backend.adapters.base import score_candidate


def test_levels_of_a_division():
    for d, want in {"Under 15 (U15) AA": {"AA"}, "Under 13 (U13) AA/A": {"AA", "A"}, "Under 11  (U11A/U11BB)": {"A", "BB"}, "Under 15 (U15) House": {"HOUSE"},
                    "Under 18 (U18) C": {"C"}, "Senior Competitive A": {"A"}}.items():
        assert H.ramp_levels(d) == want, (d, H.ramp_levels(d))


def test_harvest_keeps_the_top_levels(monkeypatch):
    got = []
    game = lambda i, div, t="2026-12-13T20:25:00": dict(GID=i, HomeTeamName="Cornwall Lady Royals #2101 (1)", AwayTeamName="Ottawa Jr. 67's #2202 (3)", HomeDivision=div, AwayDivision=div,
                                                        sDate=t, completed=True, homeScore=1, awayScore=3, homeCATID=1591, homeDID=14808, GameTypeName="League")

    async def fake(url, **k):
        return [game(1, "Under 18 (U18) AA"), game(2, "Under 18 (U18) House"), game(3, "Under 18 (U18) C"), game(4, "Under 18 (U18) AA", "2025-10-04T11:00:00")] if "leaguegame" in url else []
    monkeypatch.setattr("backend.fetch.get_json", fake)
    monkeypatch.setattr(H.gameindex, "add_games", lambda rows: got.extend(rows) or len(rows))
    asyncio.run(H.harvest_owha(lambda *_: None))
    eastern = [g for g in got if g["league"].startswith("OWHL Eastern")]
    assert [g["gid"] for g in eastern] == ["1"]
    assert eastern[0]["home"] == "Cornwall Lady Royals U18 AA" and eastern[0]["url"] == "https://www.owha.on.ca/division/1591/14808/gamesheet/1"
    assert {a["aid"] for a in json.loads(Path("data/ramp_associations.json").read_text())["associations"]} >= {2784, 2788, 2789, 2790, 2791, 2792}


def _decide(header, *games):
    p, cs = lookup.parse_header(header), []
    for i, (h, a, lg, start) in enumerate(games):
        c = dict(source="ramp", adapter="ramp", site="owha.on.ca", league=lg, home=h, away=a, date=start[:10], start_utc=start, status="final", score="1-3", kind="protocol",
                 url=f"https://www.owha.on.ca/division/1591/14808/gamesheet/{i}")
        score_candidate(c, p, lg)
        cs.append(c)
    d = decide(p, cs)
    return d["verdict"], (d["best"] or {}).get("url", "")[-1:]


def test_the_clubs_other_teams_are_not_the_game():
    aa = ("Cornwall Lady Royals U18 AA", "Ottawa Jr. 67's U18 AA", "OWHL Eastern Under 18 (U18) AA", "2026-12-12T23:25")
    bb = ("Cornwall Lady Royals U18 BB", "Ottawa Jr. 67's U18 BB", "OWHL Eastern Under 18 (U18) BB", "2026-12-12T23:20")
    h = "[2310500] Cornwall Lady Royals U18 AA 0 - 0 Ottawa Jr. 67's U18 AA | OWHA U18 AA | 2026-12-13T02:25:00 | RL:8"
    assert _decide(h, aa) == ("found", "0")
    assert _decide(h, aa, bb) == ("found", "0") and _decide(h, bb, aa) == ("found", "1")
    assert _decide(h, bb)[0] != "found"
    assert _decide("[1] London Devilettes U13 A 0 - 0 Huron Heat U13 A | OWHA U13 A | 2026-12-13T01:45:00",
                   ("London Devilettes U13 AA/A", "Huron Heat U13 AA/A", "OWHL SWOWHL Under 13 (U13) AA/A", "2026-12-12T22:45")) == ("found", "0")
