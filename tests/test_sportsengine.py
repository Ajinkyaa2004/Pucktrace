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
