"""The rules added on 26 Dec 2026 from the season's missed and wrong answers.

Run: .venv/bin/python -m pytest -q tests/test_same_minute.py      (no network)
"""
import sys
sys.path.insert(0, ".")
from backend import lookup
from backend.adapters import decide
from backend.adapters.base import score_candidate, team_similarity
from backend.adapters.hockeytech import named_first
from backend.adapters.index import club_codes, codes_fit


def cand(p, home, away, start, league="", score=None, gid="1", site="gamesheetstats.com"):
    c = dict(home=home, away=away, start_utc=start, date=start[:10], league=league, score=score, status="final" if score else None,
             url=f"https://{site}/seasons/1/games/{gid}", source="GameSheet", adapter="GameSheet", site=site, kind="protocol", via="index")
    score_candidate(c, p, league)
    return c


def ask(header, *games):
    p = lookup.parse_header(header)
    return decide(p, [cand(p, *g[:3], **(g[3] if len(g) > 3 else {})) for g in games])


def test_a_level_is_not_a_club():
    """2187602: "Markham Waxers U18 BB" was read as the Brantford Bulldogs, so an exact OHL game was Pick one"""
    assert team_similarity("Brantford Bulldogs", "Markham Waxers U18 BB -1", "")[0] < 0.3
    d = ask("[2187602] Barrie Colts 0 - 0 Brantford Bulldogs | Ontario Hockey League | 2026-12-20T03:30:00 | RL:5",
            ("Barrie Colts", "Brantford Bulldogs", "2026-12-20T00:30", dict(score="2-1", gid="29328")),
            ("Barrie Colts U18 BB", "Markham Waxers U18 BB -1", "2026-12-19T23:20", dict(score="7-7", gid="2")))
    assert d["verdict"] == "found" and d["best"]["url"].endswith("/29328")


def test_the_only_game_at_the_minute():
    """2297053: Kingston is "KINGSTON AREA AA U11" on GameSheet; one game at the header's minute"""
    h = "[2300210] Benet Academy Redwings HS 0 - 0 Glenbrook North High School Varsity Red | USA Hockey | 2026-11-27T20:30:00 | RL:8"
    game = ("Benet Redwings", "Glenbrook North Spartans Red", "2026-11-27T17:30", dict(score="1-3", gid="5"))
    d = ask(h, game)
    assert d["verdict"] == "found"
    # another game that fits the names better, hours away: the analyst picks
    d = ask(h, game, ("Benet Academy Redwings", "Glenbrook North HS Varsity Red", "2026-11-28T17:30", dict(score="1-4", gid="6")))
    assert d["verdict"] != "found" or d["best"]["url"].endswith("/6")


def test_two_results_at_one_minute_are_two_games():
    """2201090: Lulea - MoDo U20 4-2 and 2-1, both at 12:00: never one of them at random"""
    d = ask("[2201090] Lulea HF U20 0 - 0 MoDo Hockey U20 | J20 Nationell | 2026-12-06T14:00:00 | RL:8",
            ("Luleå HF", "MoDo Hockey", "2026-12-06T11:00", dict(score="4-2", gid="1")), ("Luleå HF", "MoDo Hockey", "2026-12-06T11:00", dict(score="2-1", gid="2")))
    assert d["verdict"] == "check" and len(d["candidates"]) == 2


def test_two_games_of_the_same_clubs_at_one_minute():
    """men's York - Waterloo and women's Waterloo - York, 7:00 pm in each other's rinks (2248829)"""
    both = [("York", "Waterloo", "2026-10-23T23:00", dict(score="3-1", gid="31294")), ("Waterloo", "York", "2026-10-23T23:00", dict(score="2-0", gid="31539"))]
    assert ask("[2248829] York Lions 0 - 0 Waterloo Warriors | U Sports | 2026-10-24T02:00:00 | RL:5", *both)["best"]["url"].endswith("31294")
    assert ask("[1] Waterloo Warriors 0 - 0 York Lions | U Sports (W) | 2026-10-24T02:00:00 | RL:5", *both)["best"]["url"].endswith("31539")
    # Kitchener's second team plays Cambridge half an hour before the first one, the other way round
    d = ask("[2215258] Kitchener Jr. Rangers U14 AAA 0 - 0 Cambridge Hawks U14 AAA | Alliance Hockey League U14 | 2026-11-19T04:00:00 | RL:5",
            ("Cambridge Hawks", "Kitchener Jr Rangers", "2026-11-19T01:00", dict(score="5-2", gid="1", league="Alliance U14 AAA")),
            ("Kitchener Jr Rangers Blue", "Cambridge Hawks", "2026-11-19T00:30", dict(score="3-1", gid="2", league="Alliance U14 AA")))
    assert d["verdict"] == "check"


def test_club_codes_reach_the_scorer():
    s = lambda a, b: (club_codes(a), club_codes(b))
    assert codes_fit(s("Calgary Northstars Black U18 AA", "Calgary Northstars Gold U18 AA"), "CNHA Black", "CNHA Gold")
    assert codes_fit(s("Yale Hockey Academy U17 Prep", "Burnaby Winter Club Academy U17 Prep"), "YHA", "BWC")
    assert not codes_fit(s("Boston Bruins", "New York Rangers"), "CNHA Black", "CNHA Gold")
    assert team_similarity("Leduc Oil Kings U18 AAA", "LJAC Wilhauk Beef Jerky Oil Kings", "U18 AAA")[0] >= 0.85


def test_a_clients_unlisted_season_belongs_to_the_league_that_lists_it():
    """Hockey Alberta's U13 AAA season was read as "FIRESTARTERTOURNAMENT", its female U13 AA as "U18 AAA" """
    a = ("x#3", dict(client="x", name="U18 AAA"), [dict(game_id="1", _season="U18 AAA 2026-27"), dict(game_id="2", _season="")])
    b = ("x#12", dict(client="x", name="U13 FEMALE AA"), [dict(game_id="2", _season="AFHL U13 AA 2026-27"), dict(game_id="3", _season="")])
    names = {g["game_id"]: cfg["name"] for _, cfg, games in named_first([a, b]) for g in games}
    assert names == {"1": "U18 AAA", "2": "U13 FEMALE AA", "3": "x"}


def test_a_girls_league_never_answers_a_boys_school_header():
    """2305943: the boys' Willmar - Princeton got the girls' game of that afternoon"""
    g = ("Willmar", "Princeton/Big Lake/Becker", "2026-11-28T18:00", dict(score="4-3", gid="7", league="Minnesota Girls High School League 2026/27"))
    boys = "[2305943] HS Willmar Cardinals 0 - 0 HS Princeton Tigers MN | United States High School, Minnesota | 2026-11-28T21:00:00 | RL:8"
    assert ask(boys, g)["verdict"] == "check"
    assert ask(boys.replace("United States High School, Minnesota", "USHS-MN (W)"), g)["verdict"] == "found"
