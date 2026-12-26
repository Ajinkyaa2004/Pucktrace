"""Atlantic Youth Hockey League on its rebuilt site (November 2026).

Run: .venv/bin/python -m pytest -q tests/test_ayhl.py      (no network)
"""
import asyncio, json, sys
sys.path.insert(0, ".")
from backend import lookup
from backend.adapters import ayhl as Y, decide
from backend.adapters.links import fix_link
from backend.replay import canonical, same_game

GAMES = """46392|2026-09-20|16:15|14U Major 12|Long Island Gulls Elite|Valley Forge Minutemen Elite
45999|2026-12-12|16:00|15 Pure 11|Long Island Gulls Elite|Philadelphia Little Flyers Elite
45788|2026-12-12|12:05|14U Major 12|New Jersey Colonials Premier|Philadelphia Hockey Club Premier
45789|2026-12-12|17:05|14U Major 12|New Jersey Colonials Premier|Philadelphia Hockey Club Premier
46730|2026-12-13|12:00|15 Pure 11|Elite Hockey Elite|Long Island Gulls Elite
46819|2026-12-19|15:45|15 Pure 11|Long Island Gulls Elite|New Jersey Jr. Titans Elite
46259|2026-12-20|15:40|13 Pure 13|Long Island Gulls|Long Island Royals
46001|2026-12-13|09:30|12U Minor 15|Long Island Royals|Long Island Gulls
46002|2026-12-13|11:00|12U Major 14|Long Island Royals|Long Island Gulls
46003|2026-12-11|17:00|18U 08/09|WB/Scranton Jr. Knights Premier|Elite Hockey Premier
46004|2026-12-10|17:00|18U 08/09|WB/Scranton Jr. Knights Premier|Elite Hockey Premier"""
DOC = json.dumps({"season": 34, "games": [dict(id=int(i), date=d, time={"label": "", "start": t}, league={"id": 1, "name": lg}, away={"id": 1, "name": a, "score": 1},
                                               home={"id": 2, "name": h, "score": 2}, status="final") for i, d, t, lg, a, h in (x.split("|") for x in GAMES.split("\n"))]})
NONE = {"t1n": {"best": None}, "t2n": {"best": None}}


def answer(monkeypatch, header):
    async def fake(url, **k):
        assert url == "https://atlantichockey.org/wp-json/ayhl/v1/schedule"
        return DOC
    monkeypatch.setattr(Y, "get_text", fake)
    p = lookup.parse_header(header)
    assert Y.Ayhl().applies(p, NONE, {})
    d = decide(p, asyncio.run(Y.Ayhl().find(p, NONE, {})))
    return d["verdict"], (d["best"] or {}).get("url", "")


def test_games_missed_after_the_site_changed(monkeypatch):
    for h, gid in (
        ("[2265353] Valley Forge Minutemen 14U 0 - 0 Long Island Gulls 14U AAA | Atlantic Youth Hockey League 14U | 2026-09-20T23:15:00", 46392),
        ("[2312702] Philadelphia Little Flyers 15U AAA - Long Island Gulls 15U AAA | Atlantic Youth Hockey League 15U | 2026-12-13 00:00:00", 45999),
        ("[2313440] Philadelphia HC 14U AAA 0 - 0 New Jersey Colonials U14 AAA | Atlantic Youth Hockey League 14U | 2026-12-13T01:05:00", 45789),
        ("[2313441] Philadelphia HC 14U AAA 0 - 0 New Jersey Colonials U14 AAA | Atlantic Youth Hockey League 14U | 2026-12-12T20:05:00", 45788),
        ("[2312707] Long Island Gulls 15U AAA - Connecticut Elite Hockey Academy 15U AAA | Atlantic Youth Hockey League 15U | 2026-12-13 20:00:00", 46730),
        ("[2322543] New Jersey Jr. Titans 15U 0 - 0 Long Island Gulls 15U AAA | Atlantic Youth Hockey League 15U | 2026-12-19T23:45:00", 46819),
        ("[2320599] LI Royals 13U AAA 0 - 0 Long Island Gulls 13U AAA | AYHL 13U | 2026-12-20T23:40:00", 46259),
        # '12U Minor 15' is the 11U league; the clubs' 12U teams play the same day
        ("[2312110] Long Island Gulls U11 0 - 0 LI Royals 11U AAA | Atlantic Youth Hockey League | 2026-12-13T16:30:00", 46001),
        ("[1] Long Island Gulls 12U AAA 0 - 0 LI Royals 12U AAA | Atlantic Youth Hockey League | 2026-12-13T19:00:00", 46002),
        # an evening game, after midnight in Moscow: not the pair's game of the evening before
        ("[2310431] Elite Hockey Academy 18U AAA 0 - 0 Wilkes-Barre/Scran Knights U18 AAA | AYHL U18 AAA | 2026-12-12T01:00:00", 46003),
        ("[2] Elite Hockey Academy 18U AAA 0 - 0 Wilkes-Barre/Scran Knights U18 AAA | AYHL U18 AAA | 2026-12-11T01:00:00", 46004)):
        assert answer(monkeypatch, h) == ("found", f"https://atlantichockey.org/games/{gid}/recap/"), h


def test_old_links_open_the_new_page():
    old = "https://atlantichockey.org/game_recap.php?gameid=46392"
    assert fix_link(old) == "https://atlantichockey.org/games/46392/recap/" == fix_link(fix_link(old))
    for u in (old, "https://atlantichockey.org/wp-json/ayhl/v1/games/46392/scoresheet"):
        assert same_game(canonical(u), canonical("https://atlantichockey.org/games/46392/recap/")), u
