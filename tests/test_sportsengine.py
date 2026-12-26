import asyncio, sys
sys.path.insert(0, ".")
from backend import lookup
from backend.adapters import sportsengine as S

ROWS = """<table><tr><th>VISITOR</th><th>V</th><th>HOME</th></tr>
<tr><td><a href="https://www.wisconsinprephockey.net/page/show/9644969-fond-du-lac?subseason=967574"><img></a>
<a href="https://www.wisconsinprephockey.net/page/show/9644969-fond-du-lac?subseason=967574">Fond du Lac Cardinals</a></td><td>1</td>
<td><a href="/page/show/9645065-university-school?subseason=967574">University School of Milwaukee</a> (0-0-0)</td><td>2</td>
<td>Uihlein Ice Arena</td><td><a href="/game/show/46063680?subseason=967574&amp;referrer=9644948">Final</a></td></tr>
<tr><td>TBD</td><td>-</td><td><a href="/page/show/1-x">Wausau West</a></td><td>-</td><td></td><td><a href="/game/show/1">TBD</a></td></tr>
<tr><td><a href="/page/show/2-hay">Hayward</a></td><td>3</td><td><a href="https://stats.mnhockeyhub.com/page/show/3-mm">Mora/Milaca</a></td><td>1</td>
<td></td><td><a href="https://stats.mnhockeyhub.com/game/show/46041186?subseason=1">Final</a></td></tr></table>"""


def test_parse():
    g = S.parse(ROWS, "https://www.wisconsinprephockey.net")
    assert [(x["away"], x["home"]) for x in g] == [("Fond du Lac Cardinals", "University School of Milwaukee"), ("Hayward", "Mora/Milaca")]
    assert g[0]["url"].startswith("https://www.wisconsinprephockey.net/game/show/46063680")
    assert g[1]["url"].startswith("https://stats.mnhockeyhub.com/game/show/46041186")


def test_find(monkeypatch):
    seen = []

    async def fake(url, **k):
        seen.append(url)
        return ROWS
    monkeypatch.setattr(S, "get_text", fake)
    p = lookup.parse_header("[2300012] University School of Milwaukee Wildcats 0 - 0 HS Fond Du Lac Cardinals | United States High School, Wisconsin | 2026-11-28T01:00:00 | RL:8")
    a = S.SportsEngine()
    assert a.applies(p, {}, {})
    c = asyncio.run(a.find(p, {}, {}))
    assert seen[0].endswith("/league_instance/233007/2026/11/27?subseason=967574")      # 01:00 Moscow = Fri 27 Nov, 4 pm in Wisconsin
    assert c and c[0]["url"].endswith("/game/show/46063680") and c[0]["confidence"] >= 0.75


MN_ROW = """<table><tr id="game_list_row_45925727" class="odd completed compactGameList"> <td> <div class="scheduleListTeam"> <a class="teamName" href="https://www.legacy.hockey/page/show/9515656-eden-prairie?subseason=963021">Eden Prairie</a> <span class="grayed"> </span> </div> </td> <td><div>&nbsp;3&nbsp;</div></td> <td> <div class="scheduleListTeam"> <a class="teamName" href="https://www.legacy.hockey/page/show/9515938-lakeville-south?subseason=963021">Lakeville South</a> <span class="grayed"> </span> </div> </td> <td><div class="winner">&nbsp;5&nbsp;</div></td> <td> <div class="scheduleListTeam"> Dick's Sporting Goods Thanksgiving Showcase, First Round | St. Louis Park Rec Center, St. Louis Park </div> </td> <td class="lh-stream-col" data-game-id="45925727" data-game-url="https://www.legacy.hockey/game/show/45925727?subseason=963021&amp;referrer=9515473"></td><td class="nowrap"> <a class="game_link_referrer" href="https://www.legacy.hockey/game/show/45925727?subseason=963021&amp;referrer=9515473"> <img src="/app_images/game_center/final.gif" alt="FINAL"> </a> </td> </tr></table>"""


def test_minnesota(monkeypatch):
    """header 2301422: missed before, the analyst used legacy.hockey (MSHSL)"""
    seen = []

    async def fake(url, **k):
        seen.append(url)
        return MN_ROW if "legacy.hockey" in url else ""
    monkeypatch.setattr(S, "get_text", fake)
    p = lookup.parse_header("[2301422] HS Lakeville South Cougars 0 - 0 HS Eden Prairie Eagles | United States High School, Minnesota | 2026-11-27T23:00:00 | RL:8")
    a = S.SportsEngine()
    assert a.applies(p, {}, {})
    c = asyncio.run(a.find(p, {}, {}))
    assert seen == ["https://www.legacy.hockey/schedule/day/league_instance/230869/2026/11/27?subseason=963021"]
    assert c and c[0]["url"] == "https://www.legacy.hockey/game/show/45925727" and c[0]["confidence"] >= 0.75


def test_girls_header_without_state(monkeypatch):
    """header 2302054: 'United States High School (W)' reads the Wisconsin girls' league; boys' sites are not asked"""
    seen = []

    async def fake(url, **k):
        seen.append(url)
        return ""
    monkeypatch.setattr(S, "get_text", fake)
    p = lookup.parse_header("[2302054] HS Hudson Raiders 0 - 0 HS Superior Spartans | United States High School (W) | 2026-11-28T20:30:00 | RL:8")
    assert S.SportsEngine().applies(p, {}, {})
    asyncio.run(S.SportsEngine().find(p, {}, {}))
    assert seen and all("/league_instance/233008/" in u for u in seen)
    boys = lookup.parse_header("[1] Hayward 0 - 0 Rice Lake | United States High School, Wisconsin | 2026-11-28T20:30:00 | RL:8")
    assert [s["league"] for s in S.sites_for(boys)] == ["233007"]


def _day(*games):
    row = lambda i, a, b: (f'<tr><td><a class="teamName" href="/page/show/{i}1-x">{a}</a></td><td>1</td><td><a class="teamName" href="/page/show/{i}2-y">{b}</a></td><td>2</td>'
                           f'<td></td><td><a href="/game/show/{i}?subseason=1"><img alt="FINAL"></a></td></tr>')
    return "<table>" + "".join(row(*g) for g in games) + "</table>"


DAY = _day((1, "Champlin Park", "St. Michael-Albertville"), (2, "Forest Lake", "East Ridge"), (3, "Eden Prairie", "White Bear Lake Area"), (4, "Rochester Mayo", "Duluth Marshall"),
           (5, "Hermantown", "Duluth East"), (6, "Rogers", "Edina"), (7, "Fargo Davies (N.D.)", "Detroit Lakes"), (8, "Armstrong/Cooper", "Chaska"),
           (9, "St. Louis Park", "Mound Westonka"), (10, "Grafton/Park River", "Fargo Davies"), (11, "Grand Forks Central", "Fargo Shanley"),
           (12, "Grand Forks Red River", "Devils Lake"), (13, "St. Paul", "Southwest Christian/Richfield"), (14, "Notre Dame Academy", "Sheboygan"))


def _ask(monkeypatch, header):
    from backend.adapters import decide
    seen = []

    async def fake(url, **k):
        seen.append(url)
        return DAY
    monkeypatch.setattr(S, "get_text", fake)
    p = lookup.parse_header(header)
    d = decide(p, asyncio.run(S.SportsEngine().find(p, {}, {})))
    return d["verdict"], (d["best"] or {}).get("url", "").rsplit("/", 1)[-1], seen


def test_schools_written_with_their_nicknames(monkeypatch):
    """Pick one or Not found between 11 and 20 December, all on the league's own list"""
    MN, ND, WI = ("United States High School, " + x for x in ("Minnesota", "North Dakota", "Wisconsin"))
    for header, gid in ((f"[2303666] HS Saint Michael Albertville Knights 0 - 0 HS Champlin Park Rebels | {MN} | 2026-12-04T04:00:00", "1"),
                        (f"[2308579] HS East Ridge Raptors - HS Forest Lake Area Rangers | {MN} | 2026-12-11 04:00:00", "2"),
                        (f"[2308547] HS Eden Prairie Eagles 0 - 0 HS White Bear Lake | {MN} | 2026-12-11T04:00:00", "3"),
                        (f"[2309914] HS Marshall School - Duluth Hilltoppers 0 - 0 HS Rochester Mayo Spartans | {MN} | 2026-12-12T03:46:00", "4"),
                        (f"[2315853] Fargo Davies High 0 - 0 HS Detroit Lakes Lakers | {MN} | 2026-12-19T04:00:00", "7"),
                        (f"[2316736] HS Saint Louis Park Orioles - Westonka High | {MN} | 2026-12-20 04:00:00", "9"),
                        (f"[2315423] Fargo Shanley High 0 - 0 HS Grand Forks Central Knights | {ND} | 2026-12-18T04:00:00", "11"),
                        (f"[2315177] Grand Forks Red River High 0 - 0 HS Devils Lake Firebirds | {ND} | 2026-12-18T04:00:00", "12"),
                        (f"[2310031] HS Notre Dame Academy Tritons 0 - 0 Sheboygan Red Raiders | {WI} | 2026-12-12T04:00:00", "14")):
        v, u, seen = _ask(monkeypatch, header)
        assert (v, u) == ("found", gid), (header, v, u)
    assert _ask(monkeypatch, f"[1] Fargo Shanley High 0 - 0 HS Grand Forks Central Knights | {ND} | 2026-12-18T04:00:00")[2] == [
        "https://www.highschoolhockeynd.com/schedule/day/league_instance/231098/2026/12/17?subseason=963432"]


def test_other_schools_are_not_taken(monkeypatch):
    MN = "United States High School, Minnesota"
    for header in (f"[1] HS Marshall School - Duluth Hilltoppers 0 - 0 HS Hermantown Hawks | {MN} | 2026-12-16T04:00:00",      # the list has Duluth East v Hermantown
                   f"[1] HS Rogers Royals 0 - 0 HS Eden Prairie Eagles | {MN} | 2026-12-16T04:00:00"):
        assert _ask(monkeypatch, header)[0] != "found", header


def test_jv_header_reads_only_jv_schedules(monkeypatch):
    seen = _ask(monkeypatch, "[1] Fargo Shanley High JV 0 - 0 HS Grand Forks Central Knights JV | United States High School, North Dakota | 2026-12-18T04:00:00")[2]
    assert seen and all("/233483/" in u for u in seen)
