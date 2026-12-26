"""USA Hockey codes in GameSheet names, read through the club table.

Run: .venv/bin/python -m pytest -q tests/test_usah.py      (no network)
"""
import sys
sys.path.insert(0, ".")
from backend import lookup
from backend.adapters import decide
from backend.adapters.base import score_candidate
from backend.adapters.gamesheet import clean
from backend.usah import plain

NAMES = {
    "TB NYH0132-014 LIGULLS 15O - BRDEY": "Long Island Gulls 15O Brdey",
    "TB NYH0013-012 ARROWS HOCKEY 15O - SHANAHAN": "Long Island Arrows 15O Shanahan",
    "TB NYH1019-002 Mohawk Valley 15 Only Jackson": "Notre Dame Hockey Academy 15U Jackson",
    "TB NYH1019-009 MV Utica Jr. Comets 12U - Colucci": "Utica Jr. Comets 12U Colucci",
    "NYH2022-020 Clifton Park Eagles 10U McCarthy": "Clifton Park Eagles 10U McCarthy",
    "TB NYH2022-008 Clifton Park YHA Dynamo 18U Cusack": "NY Dynamo 18U Cusack",
    "TB NYH3114-009 AYH 14U GIRLS - MCMULLEN": "Amherst Lady Knights 14U Girls Mcmullen",
    "TB NYH3114-008 AYH 14U - QUANT": "Amherst Knights 14U Quant",
    "TB-NYH1152-003-OSWEGO-14U-DONABELLA": "Oswego 14U Donabella",
    "Amherst Knights NYH3114-002": "Amherst Knights",
    "Pittsburgh Predators PAH1142-011": "Pittsburgh Predators",
    # names without a code are never touched
    "Long Island Gulls Elite": "Long Island Gulls Elite", "PAL Jr. Islanders 16U": "PAL Jr. Islanders 16U", "TB Lightning 12U": "TB Lightning 12U"}


def test_names():
    for site, want in NAMES.items():
        assert plain(site) == want, (site, plain(site))
        assert plain(plain(site)) == plain(site)
    assert clean("TB NYH0053 -006 NYC Hockey Club 13O Cernan") == "New York City Hockey Club 13O Cernan"
    assert clean("Rochester 19s") == "Rochester 19U"


def _decide(header, home, away, start, league="New York State Amateur Hockey Association (NYSAHA) - 2026/2027 » USAH - New York District Youth Tier I"):
    p = lookup.parse_header(header)
    c = dict(source="GameSheet", adapter="GameSheet", site="gamesheetstats.com", league=league, home=clean(home), away=clean(away), date=start[:10], start_utc=start,
             score="3-2", status="final", kind="protocol", url="https://gamesheetstats.com/seasons/15387/games/1")
    score_candidate(c, p, league)
    return decide(p, [c])


def test_games_that_were_pick_one():
    for h, home, away, start in (
        ("[2308925] New York City Hockey Club 15U AAA 0 - 0 Long Island Arrows 15U AAA | NYSAHA Youth States men | 2026-12-11T04:30:00", "TB NYH0013-012 ARROWS HOCKEY 15O - SHANAHAN",
         "TB NYH0053-008 NYC Hockey Club 15O Mocek", "2026-12-11T01:30"),
        ("[2303648] P.A.L. Junior Islanders 16U AAA 0 - 0 Long Island Gulls 16U AAA | NYSAHA Youth States men | 2026-11-30T00:38:00", "TB NYH0068-010 PAL IH JR ISLANDERS 16U MANGONE",
         "TB NYH0132-016 LIGULLS 16U - BUONOCORE", "2026-11-29T21:30"),
        ("[2300078] Buffalo Regals 12U AAA 0 - 0 Buffalo Jr. Sabres 12U AAA | NYSAHA Youth States men | 2026-11-28T03:45:00", "TB NYH3245-011 Buffalo Regals 12U Rainey",
         "TB NYH3078-010 BFLOJR SABRES 12U JANOSZ", "2026-11-28T00:45")):
        assert _decide(h, home, away, start)["verdict"] == "found", h


def test_another_age_group_is_not_the_game():
    d = _decide("[1] New York City Hockey Club 14U AAA 0 - 0 Long Island Arrows 14U AAA | NYSAHA Youth States men | 2026-12-11T04:30:00",
                "TB NYH0013-012 ARROWS HOCKEY 15O - SHANAHAN", "TB NYH0053-008 NYC Hockey Club 15O Mocek", "2026-12-11T01:30")
    assert d["verdict"] != "found"
