"""sihf.ch (Switzerland): the game center as rebuilt in December 2026.

Run: .venv/bin/python -m pytest -q tests/test_sihf.py      (no network)
"""
import asyncio, sys
sys.path.insert(0, ".")
from backend import lookup
from backend.adapters import sihf as S, decide


def row(gid, home, away, tm, hs, as_, day="2026-12-18"):
    return (f'<a href="https://www.sihf.ch/de/game-center/game/{gid}" class="c-game-row  js-live-game" hx-get="/umbraco/GameCenter/GameShort/Get?gameId={gid}" '
            f'data-game-id="{gid}" data-is-live="false"><span class="c-game-row__when"><span class="c-game-row__day u-gc-body-small">Fr</span>'
            f'<time class="c-game-row__date u-gc-body-small-bold" datetime="{day}"><span class="c-game-row__date-short">18.12.</span></time>'
            f'<span class="c-game-row__time u-gc-body-small">{tm}</span></span>'
            f'<span class="c-game-row__team c-game-row__team--home is-winner "><span class="c-game-row__team-main"><span class="c-game-row__team-name u-gc-body">{home}</span></span></span>'
            f'<span class="c-game-row__team c-game-row__team--away is-loser"><span class="c-game-row__team-main"><span class="c-game-row__team-name u-gc-body">{away}</span></span></span>'
            f'<span class="c-game-row__score u-gc-leadtext-bold"><span class="c-game-row__score-team c-game-row__score-team--home ">{hs}</span>'
            f'<span class="c-game-row__score-separator" aria-hidden="true">:</span><span class="c-game-row__score-team c-game-row__score-team--away is-loser">{as_}</span></span>'
            f'<span class="c-game-row__period ">1:1</span><span class="c-game-row__status c-game-row__status--finished"><span class="c-game-row__status-tag u-gc-tiny-bold"> Ende </span></span></a>')


def table(league, region, *rows):
    return (f'<section class="c-game-table c-game-table--single-day js-games-league" data-league-key="1-1" data-league-name="{league}" data-region-name="{region}" '
            f'data-count-label="{{0}} Spiele"><div class="c-game-table__body">{"".join(rows)}</div></section>')


PAGE = (table("National League", "", row(20271105000204, "HC Ajoie", "EHC Kloten", "19:45", 7, 4),
              row(20271105000206, "Fribourg-Gott&#233;ron", "HC Davos", "19:45", 2, 1),
              row(20271105000207, "SC Rapperswil-Jona Lakers", "Gen&#232;ve-Servette HC", "19:45", 2, 1),
              row(20271105000208, "HC Lugano", "EV Zug", "19:45", 4, 3), row(20271105000210, "ZSC Lions", "SC Bern", "19:45", 2, 3))
        + table("Sky Swiss League", "", row(20271115000126, "EHC Basel", "EHC Arosa", "19:45", 8, 2), row(20271115000130, "HC Thurgau", "GCK Lions", "19:45", 4, 1),
                row(20271115000129, "EHC Olten", "GDT Bellinzona Snakes", "19:45", 3, 5))
        + table("U21-Elit", "", row(20270009261688, "EV Zug", "HC Lugano", "20:15", 6, 5))
        + table("U18-A", "Zentralschweiz", row(20270009259724, "EV Zug", "HC Luzern", "20:30", 5, 2))
        + table("Postfinance Women&#39;s League", "", row(20270009250001, "EV Zug", "HC Lugano", "19:45", 1, 0)))


def answer(monkeypatch, header):
    seen = []

    async def fake(url, **k):
        seen.append(url)
        return PAGE
    monkeypatch.setattr(S, "get_text", fake)
    p = lookup.parse_header(header)
    d = decide(p, asyncio.run(S.Sihf().find(p, {}, {})))
    assert seen == ["https://www.sihf.ch/de/game-center/?date=2026-12-18"]
    return d["verdict"], (d["best"] or {}).get("url", "").rsplit("/", 1)[-1]


def test_every_league_game_missed_on_18_december(monkeypatch):
    for header, gid in (
        ("[2213317] ZSC Lions 0 - 0 SC Bern | National League A | 2026-12-18T21:45:00 | RL:5", "20271105000210"),
        ("[2213314] HC Lugano 0 - 0 EV Zug | National League A | 2026-12-18T21:45:00 | RL:5", "20271105000208"),
        ("[2213318] SC Rapperswil-Jona Lakers 0 - 0 Geneve-Servette HC | National League A | 2026-12-18T21:45:00 | RL:8", "20271105000207"),
        ("[2213319] HC Fribourg-Gotteron 0 - 0 HC Davos | National League A | 2026-12-18T21:45:00 | RL:8", "20271105000206"),
        ("[2213316] HC Ajoie 0 - 0 EHC Kloten | National League A | 2026-12-18T21:45:00 | RL:8", "20271105000204"),
        ("[2308583] EHC Basel - EHC Arosa | Swiss League | 2026-12-18 21:45:00", "20271115000126"),
        ("[2308674] EHC Olten 0 - 0 GDT Bellinzona Snakes | Swiss League | 2026-12-18T21:45:00 | RL:8", "20271115000129"),
        ("[2308576] HC Thurgau - GC Kusnacht Lions | Swiss League | 2026-12-18 21:45:00", "20271115000130"),
        ("[2217060] EV Zug U21 0 - 0 HC Lugano U21 | U21-Elit | 2026-12-18T22:15:00 | RL:8", "20270009261688"),
    ):
        assert answer(monkeypatch, header) == ("found", gid), header


def test_applies_to_every_swiss_competition():
    a, none = S.Sihf(), {"t1n": {"best": None, "candidates": []}, "t2n": {"best": None, "candidates": []}}
    for comp in ("U21-Elit", "U18-Top", "U16-A", "National League A", "Swiss League", "SWHL B"):
        assert a.applies(lookup.parse_header(f"[1] A - B | {comp} | 2026-12-18 21:45:00"), none, {}), comp
    assert not a.applies(lookup.parse_header("[1] A - B | USA Hockey 16U AA | 2026-12-18 21:45:00"), none, {})
