"""National teams on federation sites (Finland's 'FIN - USA', France's 'NORVEGE').

Run: .venv/bin/python -m pytest -q tests/test_nations.py      (no network)
"""
import asyncio, sys
sys.path.insert(0, ".")
from backend import lookup
from backend.adapters import decide, hockeyfrance as F, leijonat as L
from backend.adapters.nations import both_national, english, is_national

NONE = {"t1n": {"best": None, "candidates": []}, "t2n": {"best": None, "candidates": []}}


def test_names():
    for n in ("Finland U17", "USNTDP U17", "USA U20", "Team Canada White U17", "Canada U18 (W)", "Great Britain", "Czechia U20"):
        assert is_national(n), n
    for n in ("Finland Falcons U17", "USA Hockey Select", "Team Canada Goose", "Norway Maine Lions", "Paris HC U18", "Denmark Blackhawks"):
        assert not is_national(n), n
    p = lookup.parse_header("[1] France U18 - USNTDP U18 | Friendly match | 2026-12-11 21:00:00")
    assert both_national(p)
    assert english("NORVEGE", p) == "Norway" and english("EDF U16", p) == "France U16" and english("USA", p) == "USNTDP" and english("Slovénie", p) == "Slovenia"
    assert english("Dragons de Rouen", p) == "Dragons de Rouen"


FI = {"2026-12-09": [("National Team U17", 2758445, "FIN", "USA", "18:30:00"), ("U20 SM-sarja", 1, "TPS", "HIFK", "18:30:00")],
      "2026-12-13": [("National Team U17", 2758452, "SWE", "FIN", "14:00:00")], "2026-12-12": [("National Team U17", 2758451, "USA", "SWE", "14:00:00")]}


def finland(monkeypatch, header):
    async def fake(url, **k):
        assert "getlevels" not in url                       # only the day lists are asked for national teams
        day = url.split("dog=")[1][:10]
        return [{"LevelName": lv, "Games": [{"GameID": i, "HomeTeamTempName": "XXX" if lv.startswith("National") else h, "HomeTeamAbbrv": h,
                                             "AwayTeamTempName": "XXX" if lv.startswith("National") else a, "AwayTeamAbbrv": a, "GameDateDB": day, "GameTime": t, "GameStatus": 3, "HomeGoals": 1, "AwayGoals": 2}]}
                for lv, i, h, a, t in FI.get(day, [])]
    monkeypatch.setattr(L, "get_json", fake)
    p = lookup.parse_header(header)
    assert L.Leijonat().applies(p, NONE, {})
    d = decide(p, asyncio.run(L.Leijonat().find(p, NONE, {})))
    return d["verdict"], (d["best"] or {}).get("url", "")


def test_finland(monkeypatch):
    for h, gid in (("[2307141] Finland U17 2 - 6 USNTDP U17 | Friendly match | 2026-12-09T19:30:00 | RL:5", "2758445"),
                   ("[2315989] Sweden U17 0 - 0 Finland U17 | Friendly match | 2026-12-13T15:00:00 | RL:5", "2758452"),
                   ("[2315988] USNTDP U17 0 - 0 Sweden U17 | Friendly match | 2026-12-12T15:00:00 | RL:8", "2758451")):
        v, u = finland(monkeypatch, h)
        assert v == "found" and f"gameid={gid}" in u, (h, v, u)
    assert finland(monkeypatch, "[1] Finland U18 0 - 0 USA U18 | Friendly match | 2026-12-09T19:30:00")[0] != "found"      # the U17 game


FR = [("82344", "2026-12-10 19:00", "FRANCE", "NORVEGE"), ("82331", "2026-12-10 18:00", "FRANCE", "DANEMARK U16"), ("82343", "2026-12-11 19:00", "FRANCE", "NORVEGE"),
      ("89940", "2026-12-11 17:00", "NORVEGE", "EDF U16"), ("82342", "2026-12-12 11:00", "FRANCE", "NORVEGE")]


def france(monkeypatch, header):
    asked = []

    async def fake(data, ttl=0):
        if data["action"] == "get_competition_by_type":
            return {"data": {"data": [{"id": 255, "saison": 2027, "libelle": "Matchs amicaux Internationaux"}, {"id": 274, "saison": 2027, "libelle": "Matchs amicaux U18"}]
                             if data["id_type"] == "14" else []}}
        asked.append(data["competition_id"])
        t = lambda n: {"libelle": "11111 - " + n, "libelle_complet": n.split(" U")[0], "libelle_court": n}
        return {"data": {"data": [{"id": i, "date_rencontre": w, "receveur": t(h), "visiteur": t(a), "etat": "T", "score": []} for i, w, h, a in FR]}}
    monkeypatch.setattr(F, "post", fake)
    p = lookup.parse_header(header)
    assert F.HockeyFrance().applies(p, NONE, {})
    d = decide(p, asyncio.run(F.HockeyFrance().find(p, NONE, {})))
    assert asked == ["255"]
    return d["verdict"], (d["best"] or {}).get("url", "")


def test_france(monkeypatch):
    for h, gid in (("[2308657] France U18 0 - 0 Norway U18 | Friendly match | 2026-12-10T21:00:00 | RL:5", "82344"),
                   ("[2309326] France U18 - Norway U18 | Friendly match | 2026-12-11 21:00:00", "82343"),
                   ("[2310820] France U18 0 - 0 Norway U18 | Friendly match | 2026-12-12T13:00:00 | RL:5", "82342")):
        v, u = france(monkeypatch, h)
        assert v == "found" and u.endswith(f"/{gid}/"), (h, v, u)
    # two hours from every France - Norway game: another age group may be playing
    assert france(monkeypatch, "[1] France U20 0 - 0 Norway U20 | Friendly match | 2026-12-11T16:30:00")[0] != "found"
