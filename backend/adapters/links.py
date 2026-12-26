"""Links remembered in an older form (the game list, saved answers) turned into the ones that open
today. Used before any link is shown or compared."""
from __future__ import annotations
from . import ayhl, kreezee


def fix_link(url: str) -> str:
    return ayhl.fix_link(kreezee.fix_link(url))
