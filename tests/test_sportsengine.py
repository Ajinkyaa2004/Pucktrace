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
