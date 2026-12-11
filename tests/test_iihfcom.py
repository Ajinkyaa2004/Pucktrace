"""iihf.com championships (backend/adapters/iihfcom.py), from the new site's games page (no network).

Run: .venv/bin/python -m pytest -q tests/test_iihfcom.py
"""
import asyncio, sys
sys.path.insert(0, ".")
from backend import lookup
from backend.adapters import iihfcom as I

PAGE = """<ul><li><a aria-label="Japan vs Lithuania, Final 2–1, 5 December 12:30 UTC+1, Preliminary Round, Krynica-Zdroj / Ice Stadium" class="block" href="/tournaments/2027/2027-iihf-wm20-ib/games/1-jpn-ltu"><span>x</span></a></li>
<li><a aria-label="Poland vs Estonia, Final 1–0, 5 December 16:00 UTC+1, Preliminary Round, Krynica-Zdroj / Ice Stadium" class="block" href="/tournaments/2027/2027-iihf-wm20-ib/games/2-pol-est"><span>x</span></a></li>
<li><a aria-label="Estonia vs Japan, Final OT 3–5, 6 December 12:30 UTC+1, Preliminary Round, Krynica-Zdroj / Ice Stadium" class="block" href="/tournaments/2027/2027-iihf-wm20-ib/games/4-est-jpn"><span>x</span></a></li></ul>"""


def test_slugs():
    assert I.slugs("World Championship U20 Division I B", 2027) == ["2027-iihf-wm20-ib"]
    assert I.slugs("World Championship U20 Division III A", 2027) == ["2027-iihf-wm20-iiia"]
    assert I.slugs("World Championship U18 Women", 2027) == ["iihf-u18-women-s-world-championship-2027"]
    assert I.slugs("World Championship Division III", 2027) == ["2027-iihf-wm-iii", "2027-iihf-wm-iiia", "2027-iihf-wm-iiib"]
    assert I.slugs("World Championship Women Division II", 2027)[0] == "2027-iihf-ww-ii"
    assert I.slugs("Continental Cup", 2027) == [] and I.slugs("Erste Liga", 2027) == []


def test_parse():
    g = I.parse_games(PAGE, 2027)
    assert len(g) == 3
    assert g[1]["home"] == "Poland" and g[1]["date"] == "2026-12-05" and g[1]["start_utc"] == "2026-12-05T15:00"
    assert g[1]["score"] == "1-0" and g[1]["url"].endswith("/games/2-pol-est")


def test_header_2300289(monkeypatch):
    """missed before: Poland U20 - Estonia U20, header 18:00 Moscow = 15:00 UTC"""
    seen = []

    async def fake(url, **k):
        seen.append(url)
        return PAGE if "2027/2027-iihf-wm20-ib" in url else ""
    monkeypatch.setattr(I, "get_text", fake)
    p = lookup.parse_header("[2300289] Poland U20 - Estonia U20 | World Championship U20 Division I B | 2026-12-05 18:00:00")
    a = I.IihfCom()
    assert a.applies(p, {}, {})
    c = asyncio.run(a.find(p, {}, {}))
    assert c and c[0]["url"] == "https://www.iihf.com/tournaments/2027/2027-iihf-wm20-ib/games/2-pol-est"
    assert c[0]["confidence"] >= 0.8, c[0]["reasons"]
