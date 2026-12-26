"""The local game index as a source: games already harvested or seen in earlier searches.
Answers in milliseconds, so it runs first; the live sources run only when it has no single
strong match."""
from __future__ import annotations
import re
from .base import Adapter, score_candidate, keep


_CODE = re.compile(r"\b[A-Z]{3,5}\b")
_LEVELS = {"AAA", "BBB", "NCDC", "ACHA", "GAA"}


def alias_words(name: str) -> frozenset:
    """The words of the other spellings known for a team ("Fairbanks Hockey Club" is "HCF 14")."""
    from .. import gameindex
    from .base import aliases
    from ..lookup import tokens
    out = set()
    for alt in aliases().get(tokens(name)[0], ()):
        out |= gameindex.words(alt)
    return frozenset(out)


def club_codes(name: str) -> tuple:
    """How a club's code could begin: the initials of the name's words, and known codes of its words
    ("Calgary Northstars" -> CN..., "Sherwood Park" -> SPKAC)."""
    from .base import WORD_SYN
    words = re.findall(r"[A-Za-z][A-Za-z'.]*", name or "")
    low = (name or "").lower()
    known = {k.upper() for k, v in WORD_SYN.items() if len(k) >= 3 and v.lower().split()[0] in low}
    return "".join(w[0].upper() for w in words), known


def codes_fit(sides: tuple, home: str, away: str) -> bool:
    """Neither team shares a word with the site's names, but both are written as club codes there
    ("CNHA Black v CNHA Gold" for Calgary Northstars Black - Gold, "YHA v BWC")."""
    h, a = (set(_CODE.findall(x or "")) - _LEVELS for x in (home, away))
    if not h or not a:
        return False

    def hit(codes, side):
        initials, known = side
        return any(c in known or c[:2] in initials for c in codes)
    return (hit(h, sides[0]) and hit(a, sides[1])) or (hit(h, sides[1]) and hit(a, sides[0]))


class Index(Adapter):
    name = "index"
    site = "local game index"

    def applies(self, parsed, tm, kb):
        return True

    async def find(self, parsed, tm, kb):
        # scoring a few thousand games is CPU work: done in a thread so other people's searches
        # keep moving while it runs
        import asyncio
        return await asyncio.to_thread(self._scan, parsed)

    def _scan(self, parsed):
        from .. import gameindex
        want1, want2 = gameindex.words(parsed["t1"]), gameindex.words(parsed["t2"])
        if want1 and want2:
            want1, want2 = want1 | alias_words(parsed["t1"]), want2 | alias_words(parsed["t2"])
        sides = (club_codes(parsed["t1"]), club_codes(parsed["t2"]))
        out = []
        # a header without a start time ("...T00:00:00") sometimes carries the wrong date: look three
        # days either side; a game more than a day off is only ever offered under Pick one
        wide = parsed.get("time") in (None, "", "00:00")
        for g in gameindex.games_on(gameindex.around(parsed["date"], 3 if wide else 1, 3 if wide else 1)):
            gw = gameindex.words(g["home"]) | gameindex.words(g["away"])
            # cheap filter before the full scorer: a distinctive word of either team must appear,
            # or the names are short/odd enough that words don't help
            if want1 and want2 and not ((want1 | want2) & gw) and not codes_fit(sides, g["home"], g["away"]):
                continue
            cand = dict(g, adapter=g["source"], kind="protocol", via="index")
            score_candidate(cand, parsed, g.get("league") or "")
            if keep(cand):
                out.append(cand)
        return out
