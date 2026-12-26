"""Choosing the game (backend/adapters/__init__.py decide) and the name checks fixed on 21 Nov 2026.

Run: .venv/bin/python tests/test_decide.py     (no network, no game list: the candidates are made here)
"""
import copy, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from backend import lookup                                       # noqa: E402
from backend.adapters import decide                              # noqa: E402
from backend.adapters.base import score_candidate, team_similarity, expand_acronyms   # noqa: E402

failures = []


def check(label, condition, detail=""):
    print(("ok   " if condition else "FAIL ") + label + (f"  [{detail}]" if detail and not condition else ""))
    if not condition:
        failures.append(label)


def cand(parsed, home, away, start_utc, gid, score=None, league="USPHL NCDC"):
    c = dict(source="timetoscore", adapter="timetoscore", site="stats.usphl.timetoscore.com", league=league, home=home, away=away,
             date=start_utc[:10], time=start_utc[11:16], start_utc=start_utc, score=score, status="final" if score else None,
             kind="protocol", url=f"https://stats.usphl.timetoscore.com/oss-scoresheet?game_id={gid}&mode=display")
    score_candidate(c, parsed, "")
    return c


# 1. A weekend series: Friday's game has a score, Saturday's not yet. The header is Saturday's.
#    (header 2235729 got Friday's game; the header's time points at the other one)
p = lookup.parse_header("[2235729] Typhoon Hockey Club NCDC - Florida Surge NCDC | USPHL National Collegiate Development Conference | 2026-11-16 00:10:00")
cs = [cand(p, "Typhoon Hockey Club", "Florida Surge", "2026-11-15T18:10", 26204, "5-3"),
      cand(p, "Typhoon Hockey Club", "Florida Surge", "2026-11-15T21:10", 24750)]
d = decide(p, copy.deepcopy(cs))
check("weekend series: the game at the header's time, not the one that already has a score",
      d["verdict"] != "found" or "24750" in d["best"]["url"], str((d["verdict"], (d["best"] or {}).get("url"))))

p = lookup.parse_header("[2235696] Casper Warbirds NCDC 0 - 0 Minnesota Squatch NCDC | USPHL National Collegiate Development Conference | 2026-11-14T05:00:00 | RL:8")
cs = [cand(p, "Casper Warbirds", "Minnesota Squatch", "2026-11-15T00:00", 23870, "3-4"),
      cand(p, "Casper Warbirds", "Minnesota Squatch", "2026-11-14T00:00", 23869)]
d = decide(p, copy.deepcopy(cs))
check("weekend series with the site's time two hours off: Saturday's game is never chosen for Friday",
      d["verdict"] != "found" or "23869" in d["best"]["url"], str((d["verdict"], (d["best"] or {}).get("url"))))

# 2. A tournament's placeholder copy of a game at the same time: the copy with the result still wins
p = lookup.parse_header("[1] Typhoon Hockey Club NCDC - Florida Surge NCDC | USPHL National Collegiate Development Conference | 2026-11-16 00:10:00")
cs = [cand(p, "Typhoon Hockey Club", "Florida Surge", "2026-11-15T21:10", 111, "5-3"),
      cand(p, "Typhoon Hockey Club", "Florida Surge", "2026-11-15T21:20", 222)]
d = decide(p, copy.deepcopy(cs))
check("a placeholder copy at the same time: the played copy is the game",
      d["verdict"] == "found" and "game_id=111" in d["best"]["url"], str((d["verdict"], (d["best"] or {}).get("url"))))

# 3. League tags are not a club's initials ("ACHA" is not "Aquinas College", 2257956)
check("'ACHA' in a team name is not read as Aquinas College",
      "Aquinas" not in expand_acronyms("Oklahoma State Univ. ACHA 2", "MD3 Aquinas College"))
check("so Oklahoma State is far from Aquinas College", team_similarity("Oklahoma State Univ. ACHA 2", "MD3 Aquinas College")[0] < 0.5,
      str(team_similarity("Oklahoma State Univ. ACHA 2", "MD3 Aquinas College")))

# 4. A spelling on the '_never' list in aliases.json is not used, even when learned earlier
check("Midland University is not Calvin University (learned by a wrong save, now on the never list)",
      team_similarity("Midland University", "MD2 Calvin University")[0] < 0.9,
      str(team_similarity("Midland University", "MD2 Calvin University")))
check("Midland University still matches itself", team_similarity("Midland University", "MD1 Midland University")[0] >= 0.9)

# 5. A header naming a JV team: the varsity game of the pair is never "Found" over the JV game (2297012)
p = lookup.parse_header("[2297012] Providence Catholic Celtics 0 - 0 HS Carmel Catholic Corsairs JV | United States High School, Illinois | 2026-11-21T04:00:00 | RL:8")
cs = [cand(p, "Providence Celtics", "Carmel Corsairs", "2026-11-21T02:30", 2998572, league="IHSHL"),
      cand(p, "Providence Celtics (JV)", "Carmel Corsairs (JV)", "2026-11-21T01:00", 2998721, league="IHSHL")]
d = decide(p, copy.deepcopy(cs))
check("JV header: the varsity game is not the answer",
      not (d["verdict"] == "found" and "2998572" in d["best"]["url"]), str((d["verdict"], (d["best"] or {}).get("url"))))


# Two games of the same pair an hour apart, both with results (2209143 Hamilton Steel - Burlington
# Eagles U12 AAA, header 02:30 Moscow = 23:30 UTC): the one at the header's minute, not Pick one.
p = lookup.parse_header("[2209143] Hamilton Steel U12 AAA - Burlington Eagles U12 AAA | OMHA U12 AAA West | 2026-12-02 02:30:00")
cs = [cand(p, "Hamilton Steel U12 AAA", "Burlington Eagles U12 AAA", "2026-12-01T23:30", 3208747, "3-2", "OMHA U12 AAA West"),
      cand(p, "Hamilton Steel U12 AAA", "Burlington Eagles U12 AAA", "2026-12-02T00:30", 3208820, "1-4", "OMHA U12 AAA West")]
d = decide(p, copy.deepcopy(cs))
check("an hour apart: the game at the header's minute is Found",
      d["verdict"] == "found" and "3208747" in d["best"]["url"], str((d["verdict"], (d["best"] or {}).get("url"))))
# ...but 15 minutes apart (Fort Frances - Dryden, 2302358: two entries 23:30 and 23:45, header 00:30) stays Pick one
p = lookup.parse_header("[2302358] Fort Frances High 0 - 0 Dryden Eagles | Hockey Canada Women | 2026-12-02T03:30:00 | RL:8")
cs = [cand(p, "Fort Frances High", "Dryden Eagles", "2026-12-01T23:30", 3186117, "2-1", "NWO"),
      cand(p, "Fort Frances High", "Dryden Eagles", "2026-12-01T23:45", 3186671, "2-1", "NWO")]
d = decide(p, copy.deepcopy(cs))
check("two copies 15 minutes apart, neither at the header's minute: still Pick one", d["verdict"] != "found",
      str((d["verdict"], (d["best"] or {}).get("url"))))

# ---- 26 Dec 2026: wrong answers and Pick ones since 11 December
def gs(parsed, home, away, start_utc, gid, score=None, league="USA Hockey 14U", source="GameSheet"):
    c = dict(source=source, adapter=source, site="gamesheetstats.com", league=league, home=home, away=away, date=start_utc[:10], time=start_utc[11:16],
             start_utc=start_utc, score=score, status="final" if score else "scheduled", kind="protocol", url=f"https://gamesheetstats.com/seasons/1/games/{gid}")
    score_candidate(c, parsed, league)
    return c


def verdict(p, cs):
    d = decide(p, copy.deepcopy(cs))
    return d["verdict"] + (" " + d["best"]["url"].rsplit("/", 1)[-1] if d["verdict"] == "found" else "")


def case(label, header, rows, want, league="", source="GameSheet"):
    p = lookup.parse_header(header)
    v = verdict(p, [gs(p, *r[:5], league=r[5] if len(r) > 5 else league, source=source) for r in rows])
    check(label, v == want, v)


case("the game entered in two seasons: the entry with the result, not the club's empty one",
     "[2308423] Cincinnati Jr. Cyclones 13U AA 0 - 0 EDP Bantam Premier Spiders U14 | Metro Columbus Hockey League | 2026-12-05T20:34:00 | RL:8",
     [("Cincinnati Jr Cyclones 13U AA", "EDP Spiders Elite 14U A", "2026-12-05T17:30", 3226149, None, "Columbus Chill - 14U"),
      ("Jr. Cyclones 2013 Vondran", "EDP Spiders U14 Premier", "2026-12-05T17:30", 3228555, "2-5", "MCHL - 14U Blue East")], "found 3228555")
case("the same with the league's own entry",
     "[2310180] St. Andrew's College Prep 0 - 0 Shattuck-St. Mary's Boys Prep | Prep Hockey Conference | 2026-12-13T00:02:00 | RL:8",
     [("St. Andrew's College", "Shattuck St. Mary's", "2026-12-12T21:00", 2995987, None, "SAC Hockey High School Varsity"),
      ("St. Andrew's College", "Shattuck St. Mary's", "2026-12-13T17:00", 2995988, None, "SAC Hockey High School Varsity"),
      ("St. Andrew's College", "Shattuck St. Mary's School", "2026-12-12T21:00", 2941742, "3-2", "Prep Hockey Conference PHC West")], "found 2941742")
case("half an hour off today, to the minute tomorrow: the header's date may be wrong, so Pick one",
     "[2311000] Phoenix Jr. Coyotes 14U AAA 0 - 0 Rocky Mountain Roughriders 14U | Friendly match | 2026-12-12T19:45:00 | RL:8",
     [("ROUGHRIDERS", "PHOENIX JR. COYOTES", "2026-12-12T17:15", 1, "1-8"), ("PHOENIX JR. COYOTES", "ROUGHRIDERS", "2026-12-13T16:45", 2, "0-3")], "check", league="14U TIER I")
case("the pair's game under another age label near the header's time: never the game of the evening before",
     "[2313545] North Bay Trappers U18 AAA 0 - 0 Kapuskasing Flyers U18 AAA | Great North Midget League | 2026-11-29T17:00:00 | RL:8",
     [("North Bay U18 Trappers", "Kapuskasing Flyers", "2026-11-28T23:30", 1074, "9-1"), ("North Bay U16 Trappers", "Kapuskasing Flyers", "2026-11-29T14:30", 1076, "11-2")],
     "check", league="Great North U18 AAA League")
case("the header's minute and home side win over the pair's game 40 minutes later",
     "[2307187] IFK Taby HC U15 - Brinkens IF U15 | U15 Region | 2026-12-17 21:20:00",
     [("Brinkens IF", "IFK T\u00e4by HC", "2026-12-17T19:00", 1202054, "3-2"), ("IFK T\u00e4by HC 1", "Brinkens IF", "2026-12-17T18:20", 1198144, "4-2")], "found 1198144")
FOUR = [("Cyclones Academy 14U", "NY Dynamo 14U", "2026-12-20T15:30", 83118, None), ("Cyclones Academy 14U", "NY Dynamo 14U", "2026-12-20T20:00", 83119, None),
        ("NY Dynamo 14U", "Cyclones Academy 14U", "2026-12-20T15:45", 84012, "4-2"), ("NY Dynamo 14U", "Cyclones Academy 14U", "2026-12-20T19:45", 84013, "4-4")]
case("two games a day, each entered by both clubs: the played entry at the header's time",
     "[2317724] NY Dynamo 14U AAA - Northern Cyclones Acad 14U AAA | USA Hockey 14U | 2026-12-20 18:45:00", FOUR, "found 84012", league="THF 14U", source="TimeToScore")
case("and the evening one for the evening header",
     "[2317727] NY Dynamo 14U AAA - Northern Cyclones Acad 14U AAA | USA Hockey 14U | 2026-12-20 22:45:00", FOUR, "found 84013", league="THF 14U", source="TimeToScore")
case("the clubs' junior game 90 minutes later does not hold back the game at the header's minute",
     "[2311292] Utica Jr. Comets U12 0 - 0 NY Dynamo 12U AAA | Tier 1 Hockey Federation 12U | 2026-12-13T21:30:00 | RL:8",
     [("Utica Jr. Comets 12U", "NY Dynamo 12U", "2026-12-13T15:30", 81819, "1-7", "THF 12U"), ("Utica Jr. Comets 12U", "NY Dynamo 12U", "2026-12-13T18:30", 81820, "3-5", "THF 12U"),
      ("New York Dynamo", "Utica Jr Comets", "2026-12-13T20:00", 23839, "4-3", "NCDC Junior")], "found 81820")
case("a 15U team in the other team's 16U division, at the header's minute",
     "[2309367] Piedmont Predators 16U Sky 0 - 0 Carolina Jr. Hurricanes 15U A | USA Hockey 15U | 2026-12-11T22:05:00 | RL:8",
     [("Carolina Jr Canes", "Piedmont Predators Aussems", "2026-12-11T13:20", 1, "1-2"), ("Piedmont Predators Roteman", "Carolina Jr Canes", "2026-12-11T19:00", 2, "1-2")],
     "found 2", league="MYHockey Tournaments 16U Blue")
case("both teams a year below the division, the only such game at the header's minute (the analyst's own answer)",
     "[2316629] Upper Canada College U15 AAA 0 - 0 Little Caesars 15U AAA | USA Hockey 15U | 2026-12-19T20:00:00 | RL:5",
     [("Upper Canada College", "Little Caesars", "2026-12-19T17:00", 1, "1-2")], "found 1", league="Showcase 16U")
case("... but never over the pair's game in the header's own age group",
     "[2318174] Texas Tigers 16U A 0 - 0 Arizona Bobcats 16U Elite | Friendly match | 2026-12-19T19:00:00 | RL:8",
     [("Texas Tigers", "Arizona Bobcats", "2026-12-19T16:00", 1, "1-2", "Tier II Premier League 17U"), ("Arizona Bobcats", "Texas Tigers", "2026-12-18T17:30", 2, "3-2", "Tier II Premier League 16U")], "found 2")
case("'Elite' for the header's 'AAA': the same club at the header's minute",
     "[2317203] South Shore Kings 13U AAA 0 - 0 Bay State Breakers 2013 Elite | Eastern Hockey Federation | 2026-12-20T00:12:00 | RL:8",
     [("South Shore Kings 2013 Elite Jonasson", "Bay State Breakers 2013 Elite", "2026-12-19T21:20", 2942866, "1-2")], "found 2942866", league="Eastern Hockey Federation 2013 Elite")
CO = "[2320590] HS Pine Creek Eagles 0 - 0 Monarch High School Varsity | United States High School, Colorado | 2026-12-22T06:30:00 | RL:8"
case("a school with its nickname in the header", CO, [("Pine Creek (Varsity)", "Monarch (Varsity)", "2026-12-22T03:30", 1, "0-8")], "found 1", league="Colorado High School Activities Association")
case("the schools' JV game is not the varsity header's", CO, [("Pine Creek (JV)", "Monarch (JV)", "2026-12-22T03:30", 1, "0-8")], "check", league="Colorado High School Activities Association")

# an evening game in North America is after midnight in Moscow: only the day is shifted, not the start
from backend.adapters.na_util import score_local                 # noqa: E402
p = lookup.parse_header("[1] Notre Dame Hounds U18 - Calgary Fire U18 | Some Tournament | 2026-12-12 05:30:00")
c = score_local(dict(home="Notre Dame Hounds U18", away="Calgary Fire U18", date="2026-12-11", start_utc="2026-12-12T02:30", url="x"), p, "U18", "America/Regina")
check("local date for the day, the header's own start for the time", c["time_diff_min"] == 0 and c["confidence"] >= 0.99, str((c["time_diff_min"], c["confidence"])))
c = score_local(dict(home="Notre Dame Hounds U18", away="Calgary Fire U18", date="2026-12-10", start_utc="2026-12-11T02:30", url="x"), p, "U18", "America/Regina")
check("so the evening before is a day away", c["time_diff_min"] == -1440 and any("h away" in r for r in c["reasons"]), str(c["time_diff_min"]))

print("\nALL PASS" if not failures else f"\n{len(failures)} FAILED")
sys.exit(1 if failures else 0)
