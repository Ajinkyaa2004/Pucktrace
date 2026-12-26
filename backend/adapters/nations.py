"""National teams: federations write them as codes ("FIN - USA") or in their own language
("NORVEGE", "EDF U16"), headers in English ("Finland U17", "USNTDP U17")."""
from __future__ import annotations
import re
from ..lookup import strip_accents

CODES = {"FIN": "Finland", "SWE": "Sweden", "NOR": "Norway", "DEN": "Denmark", "CZE": "Czechia", "SVK": "Slovakia", "SUI": "Switzerland", "GER": "Germany",
         "AUT": "Austria", "LAT": "Latvia", "LTU": "Lithuania", "EST": "Estonia", "POL": "Poland", "HUN": "Hungary", "FRA": "France", "ITA": "Italy", "GBR": "Great Britain",
         "SLO": "Slovenia", "CAN": "Canada", "USA": "United States", "JPN": "Japan", "KOR": "Korea", "CHN": "China", "UKR": "Ukraine", "KAZ": "Kazakhstan", "BLR": "Belarus",
         "NED": "Netherlands", "BEL": "Belgium", "ESP": "Spain", "ROU": "Romania", "CRO": "Croatia", "SRB": "Serbia", "ISL": "Iceland", "AUS": "Australia"}
FRENCH = {"edf": "France", "equipe de france": "France", "france": "France", "norvege": "Norway", "danemark": "Denmark", "suede": "Sweden", "finlande": "Finland",
          "slovenie": "Slovenia", "slovaquie": "Slovakia", "hongrie": "Hungary", "italie": "Italy", "pologne": "Poland", "allemagne": "Germany", "autriche": "Austria",
          "suisse": "Switzerland", "lettonie": "Latvia", "lituanie": "Lithuania", "estonie": "Estonia", "tchequie": "Czechia", "republique tcheque": "Czechia",
          "grande bretagne": "Great Britain", "grande-bretagne": "Great Britain", "ukraine": "Ukraine", "japon": "Japan", "coree": "Korea", "etats-unis": "United States",
          "etats unis": "United States", "canada": "Canada", "pays-bas": "Netherlands", "belgique": "Belgium", "espagne": "Spain", "roumanie": "Romania", "kazakhstan": "Kazakhstan"}
_ENGLISH = sorted(set(CODES.values()) | {"USA", "USNTDP", "US National Team", "Czech Republic", "South Korea", "UK"}, key=len, reverse=True)
_TEAM = re.compile(r"^\W*(?:team\s+)?(?:" + "|".join(map(re.escape, _ENGLISH)) + r")(?:\s+(?:national(?:\s+team)?|white|red|black|gold|select))?"
                   r"(?:\s+(?:U-?\s?\d{2}|\d{2}\s?U|women|men|girls|boys|junior|\((?:W|F|G)\)))*\W*$", re.I)
_USA = re.compile(r"\b(USNTDP|USA|United States|US National Team)\b", re.I)


def is_national(name: str) -> bool:
    return bool(_TEAM.match(strip_accents(name or "")))


def both_national(parsed: dict) -> bool:
    return is_national(parsed.get("t1")) and is_national(parsed.get("t2"))


def english(site_name: str, parsed: dict) -> str:
    """A federation's name for a national team as the header writes it; any other name as it is."""
    raw = re.sub(r"\s+", " ", site_name or "").strip()
    age = re.search(r"\b(?:U-?\s?(\d{2})|(\d{2})\s?U)\b", raw, re.I)
    base = re.sub(r"\b(?:U-?\s?\d{2}|\d{2}\s?U)\b", " ", raw, flags=re.I).strip(" -")
    name = CODES.get(base.upper()) if len(base) == 3 else None
    name = name or FRENCH.get(strip_accents(base).lower()) or (base if is_national(base) else None)
    if not name:
        return raw
    if _USA.search(name):
        m = _USA.search(parsed.get("t1") or "") or _USA.search(parsed.get("t2") or "")
        name = m.group(1) if m else "United States"
    return f"{name} U{age.group(1) or age.group(2)}" if age else name
