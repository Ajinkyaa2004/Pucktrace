"""eSportsDesk leagues (Mandi Schwartz tournament, SAAHL, NEAJBHL).

Run: .venv/bin/python -m pytest -q tests/test_esportsdesk.py      (no network)
"""
import asyncio, re, sys
sys.path.insert(0, ".")
from backend import lookup
from backend.adapters import esportsdesk as E, decide
from backend.replay import canonical, same_game


def cell(gid, name, div):
    a = f'<a href="stats_1team.cfm?clientID=1&teamID=2&leagueID=3&printPage=0&gameID={gid}" class="text-dark" target="_top">'
    return (f'<td> <span class="d-sm-inline d-none">{a}{name}</a> </span><span class="d-sm-none d-inline" data-toggle="tooltip" title="{name}" data-placement="top">'
            f'{a}{name[:3].upper()}</a></span> <span class="divName"><br><span class="badge bg-light text-muted font-weight-normal">{div}</span></span> </td>')


def day(date, *rows):
    out = f'<h5 class="h5heading my-2"><strong>{date}</strong></h5><div class="table-responsive"><table class="table"><thead><tr> <th>Result</th> <th>Away</th></tr></thead>'
    for first, gid, away, as_, home, hs, div in rows:
        out += (f'<tr> <td> <h5><span class="badge">{first} </span></h5> </td> <td class="divName">1</td> {cell(gid, away, div)} <td nowrap="" > {as_} </td> '
                f'{cell(gid, home, div)} <td nowrap=""> {hs} </td> <td> Rink </td> </tr>')
    return out + "</table></div>"


MANDI = (day("Thu Dec 10, 2026", ("Final", 2602831, "Calgary Fire U18 AAA Red", 1, "South Alberta Hockey Academy", 2, "SCHMALZ"),
             ("Final", 2602844, "South Alberta Hockey Academy", 6, "Notre Dame AAA Hounds", 0, "SCHMALZ"),
             ("Final", 2602845, "Notre Dame U19 Hounds", 0, "PWM Lloydminster U18AAA Steelers", 10, "SCHMALZ"))
         + day("Fri Dec 11, 2026", ("Final", 2602848, "Westman Wildcats", 1, "Edge School Female U18 Prep", 4, "LOVERING"),
               ("Final", 2602855, "South Alberta Hockey Academy", 4, "PWM Lloydminster U18AAA Steelers", 2, "SCHMALZ"),
               ("Final", 2602862, "Calgary Fire U18 AAA Red", 5, "Notre Dame U19 Hounds", 1, "SCHMALZ"),
               ("Final", 2602870, "Calgary Fire U15 AA White", 7, "Prince Albert Smitty\u2019s Foxes", 2, "COLLINS"))
         + day("Sun Dec 13, 2026", ("Final", 2603645, "Westridge Construction Regina Rebels", 3, "Westman Wildcats", 1, "LOVERING"),
               ("Final", 2603638, "Westman Wildcats", 3, "Notre Dame U19 Hounds", 2, "PLACEMENT"),
               ("Final", 2608021, "South Alberta Hockey Academy", 3, "U18AAA Battlefords WPD Ambulance Sharks", 1, "SCHMALZ")))
TIMES = {2602831: ("December 10th, 2026", "10:30AM"), 2602844: ("December 10th, 2026", "8:30PM"), 2602845: ("December 10th, 2026", "8:30PM"), 2602848: ("December 11th, 2026", "8:00AM"),
         2602855: ("December 11th, 2026", "3:30PM"), 2602862: ("December 11th, 2026", "8:30PM"), 2603645: ("December 13th, 2026", "8:00AM"),
         2603638: ("December 13th, 2026", "1:00PM"), 2608021: ("December 13th, 2026", "3:30PM")}
SAAHL = day("Sat Nov 21, 2026", ("Final", 2569006, "Prince Albert Lake Country Coop Timberwolves", 4, "Martensville Marauders", 2, "CENTRE FOUR"),
            ("Final", 2569007, "Saskatoon Crunch", 4, "Warman Wildcats", 8, "CENTRE FOUR"))
JAN = day("Sat Jan 2, 2027", ("5:15 PM", 2569061, "Swift Current Southwest Sports Excellence Broncos", "&nbsp;", "Estevan Apex Bruins", "&nbsp;", "SOUTH SASK"))


def answer(monkeypatch, header):
    async def fake(url, **k):
        m = re.search(r"hockey_boxscores\.cfm\?.*gameID=(\d+)", url)
        if m:
            d, t = TIMES.get(int(m.group(1)), ("November 21st, 2026", "2:30PM"))
            return f"<p> {d}<br />{t}</p>"
        return MANDI if "mandi" in url else JAN if "monthID=1,2027" in url else SAAHL if "monthID=11,2026" in url else ""
    monkeypatch.setattr(E, "get_text", fake)
    p, a = lookup.parse_header(header), E.ESportsDesk()
    if not a.applies(p, {}, {}):
        return "not asked", ""
    d = decide(p, asyncio.run(a.find(p, {}, {})))
    return d["verdict"], (d["best"] or {}).get("url", "").rsplit("=", 1)[-1]


def test_mandi_schwartz_games_missed_in_december(monkeypatch):
    for header, gid in (
        ("[2309317] Calgary Edge School U18 Prep 0 - 0 Westman Wildcats U18 AAA | Mandi Schwartz Tournament | 2026-12-11T17:00:00 | RL:8", "2602848"),
        ("[2309604] South Alberta Hockey Academy U18 Female - Lloydminster Steelers U18 AAA | Mandi Schwartz Tournament | 2026-12-12 00:30:00", "2602855"),
        ("[2308582] Notre Dame Hounds Female Prep 0 - 0 South Alberta Hockey Academy U18 Female | Mandi Schwartz Tournament | 2026-12-11T05:30:00", "2602844"),
        ("[2308370] South Alberta Hockey Academy U18 Female 0 - 0 Calgary Fire Red U18 AAA | Mandi Schwartz Tournament | 2026-12-10T19:30:00", "2602831"),
        ("[2311394] South Alberta Hockey Academy U18 Female 0 - 0 Battleford Sharks U18 AAA | Mandi Schwartz Tournament | 2026-12-14T00:30:00", "2608021"),
        ("[2311347] Regina Rebels U18 AA 0 - 0 Westman Wildcats U18 AAA | Mandi Schwartz Tournament | 2026-12-13T17:00:00 | RL:8", "2603645"),
        ("[2311328] Westman Wildcats U18 AAA - Notre Dame Hounds U19 Prep | Mandi Schwartz Tournament | 2026-12-13 22:00:00", "2603638"),
        ("[2314196] Notre Dame Hounds U19 Prep - Calgary Fire Red U18 AAA | Mandi Schwartz Tournament | 2026-12-12 05:30:00", "2602862")):
        assert answer(monkeypatch, header) == ("found", gid), header


def test_league_months_and_unplayed_games(monkeypatch):
    assert answer(monkeypatch, "[2244664] Martensville Marauders U18 AA 0 - 0 Prince Albert Lake Country Timberwolves U18 AA | Saskatchewan AA Hockey League U18 | 2026-11-21T23:30:00 | RL:8") == ("found", "2569006")
    assert answer(monkeypatch, "[1] Estevan Bruins U18 AA 0 - 0 Swift Current Broncos U18 AA | Saskatchewan AA Hockey League U18 | 2027-01-03T02:15:00 | RL:8") == ("found", "2569061")
    assert answer(monkeypatch, "[1] Humboldt Broncos 0 - 0 Notre Dame Hounds | Saskatchewan Junior Hockey League | 2026-11-21T23:30:00")[0] == "not asked"


def test_same_game_links():
    a = canonical("https://www.saahl.ca/leagues/hockey_boxscores.cfm?clientID=6601&leagueID=30337&gameID=2569006")
    assert same_game(a, canonical("https://admin.esportsdesk.com/leagues/hockey_boxscores.cfm?clientID=6601&leagueID=30337&gameID=2569006&x=1"))
    assert not same_game(a, canonical("https://www.saahl.ca/leagues/hockey_boxscores.cfm?clientID=6601&leagueID=30337&gameID=2568980"))
