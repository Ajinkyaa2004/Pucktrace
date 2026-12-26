"""Team names that carry a USA Hockey code, as New York's association enters them on GameSheet:

    TB NYH0132-014 LIGULLS 15O - BRDEY        ->  Long Island Gulls 15O Brdey
    TB NYH1019-002 Mohawk Valley 15 Only Jackson -> Notre Dame Hockey Academy 15U Jackson
    NYH3143-017 RJA 14U Ferreri               ->  Rochester Jr. Americans 14U Ferreri

About 10,000 games are written that way, and a header's "Long Island Gulls 15U AAA" never matched
them. The code's first part is the club (data/usah_clubs.json, learned from analysts' reports); the
coach's name stays, since a club can have two teams of an age group."""
from __future__ import annotations
import json, re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "usah_clubs.json"
CODE = re.compile(r"\(?\b(?:(?:TB|SB)[\s-]+)?([A-Z]{2}H\d{4})\s*-?\s*(?:\d{3}\b)?\)?")
AGE = re.compile(r"(?<![\w.])(?:u\s?(?P<u>\d{1,2})\b|(?P<n>\d{1,2})\s?(?P<k>u|o|only)?(?=[a-d]{0,3}\b))", re.I)
_clubs = None


def clubs() -> dict:
    global _clubs
    if _clubs is None:
        try:
            _clubs = json.loads(DATA.read_text(encoding="utf-8"))["clubs"]
        except Exception:
            _clubs = {}
    return _clubs


def _calm(text: str) -> str:
    """'ARROWS HOCKEY' -> 'Arrows Hockey'; short words stay ('LI', 'PAL', 'NYC')."""
    return re.sub(r"\b[A-Z]{4,}\b", lambda m: m.group(0).capitalize(), text)


@lru_cache(maxsize=20000)
def plain(name: str) -> str:
    m = CODE.search(name or "")
    if not m:
        return name
    rest = re.sub(r"\s+", " ", (name[:m.start()] + " " + name[m.end():]).replace("(", " ").replace(")", " ")).strip(" -")
    a = next((x for x in AGE.finditer(rest) if 5 <= int(x["u"] or x["n"]) <= 22), None)
    club, tail = (rest[:a.start()], rest[a.start():]) if a else (rest, "")
    if a:
        tail = AGE.sub(lambda x: x.group(0) if x["u"] else f"{x['n']}{'O' if (x['k'] or '').lower() == 'o' else 'U'}", tail, count=1)
    girls = bool(re.search(r"\bgirls?\b|\blady\b|\bwomen", rest, re.I))
    for rule in clubs().get(m.group(1), []):
        if not rule.get("if") or re.search(rule["if"], rest, re.I):
            club = rule["girls"] if girls and rule.get("girls") else rule["club"]
            break
    else:
        club = _calm(club)
    out = f"{club} {_calm(tail)}".replace(" - ", " ")
    return re.sub(r"\s+", " ", re.sub(r"(?<=\w)-(?=\s|$)|(?<=\s)-(?=\w)|(?<=\d[UO])-", " ", out)).strip(" -")
