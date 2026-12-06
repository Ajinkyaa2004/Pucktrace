"""Regystra / 200x85 tournament schedules (backend/adapters/regystra.py): playoff rows carry seed
notes next to the team names ('(2nd Seed Game)'); those games must still be read.

Run: .venv/bin/python tests/test_regystra.py     (no network: the rows are copied from the 2026
Nations Cup, 2016 TACKS division, where header 2301306 got Saturday's game instead of Sunday's)
"""
import pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from backend.adapters import regystra as R                       # noqa: E402

failures = []


def check(label, condition, detail=""):
    print(("ok   " if condition else "FAIL ") + label + (f"  [{detail}]" if detail and not condition else ""))
    if not condition:
        failures.append(label)


T = "https://my.200x85.com/tournaments/64a95ba3-43f1-4a75-bfd2-240994bee337"


def row(gid, n, time, home, hs, away, vs, rnd, home_note="", away_note="", trophy=False):
    cup = '<i class="fas fa-trophy gold mr-2" title="Champion" alt="Champion"></i>' if trophy else ""
    hn = f'<i class="text-muted small mr-1" >{home_note}</i>' if home_note else ""
    an = f'<i class="text-muted small mr-1" >{away_note}</i>' if away_note else ""
    return f'''<tr id="row-{gid}" data-id="{gid}" onclick="window.location.href='{T}/games/{gid}/show'">
 <td class="align-middle small text-muted" >{n}</td> <td class="align-middle text-nowrap">{time} </td>
 <td class="align-middle" align="right"> <div class="d-flex"> <!-- check if the game is a champion --> {cup}
 <!-- check if the home team is a team and has a seed --> {hn} <a href="{T}/teams/x"> {home} </a> </div> </td>
 <td class="align-middle" align="center"> </td> <td class="align-middle" align="center"><span class=" won " > {hs} </span> </td>
 <td class="align-middle text-center"><span class="text-uppercase game-status-sm"> final</span></td>
 <td class="align-middle" align="center"><span class="" > {vs} </span> </td> <td class="align-middle" align="center"> </td>
 <td class="align-middle"> <div class="d-flex"> <a href="{T}/teams/y"> {away} </a> {an} </div> </td>
 <td class="align-middle"> <a href="{T}/venues/v" class="venue-link"> BBA <span class="text-muted">/ Rink 4</span> </a> </td>
 <td class="align-middle text-capitalize"> <a href="{T}/schedules?division=1042"> 2016 TACKS </a> </td>
 <td class="align-middle text-capitalize">{rnd}</td> <td class="text-center"><span>2</span></td> <td class="text-center"><span>-</span></td> </tr>'''


def day(label):
    return f'<thead> <tr class="bg-gray-50 p-0" > <td colspan="14"> <span> <i class="fas fa-calendar-alt mr-2"></i> {label} </span> </td> </tr> </thead> <tbody>'


TABLE = ("<table>" + day("Saturday, November 28th")
         + row("305a8718-8166-4cc9-bb33-0f877cbd4598", 8, "06:40 PM", "Compuware", 2, "Cleveland Barons Elite", 7, "pool")
         + "</tbody>" + day("Sunday, November 29th")
         + row("972316ed-e68e-4b18-a42d-0b75919df94e", 10, "09:00 AM", "Geulph Gryphons", 3, "Windy City Storm", 0, "final",
               "(3rd Seed Game)", "(3rd Seed Game)", trophy=True)
         + row("2bb7d21f-dd83-4a00-878c-ffd0eee04e5f", 11, "09:10 AM", "Cleveland Barons Elite", 1, "Compuware", 0, "final",
               "(2nd Seed Game)", "(2nd Seed Game)", trophy=True)
         + "</tbody></table>")

games = R.parse_schedule(TABLE, 2026)
by = {g["gid"][:8]: g for g in games}
check("all three games are read", len(games) == 3, str(games))
sun = by.get("2bb7d21f") or {}
check("the Sunday playoff game keeps the plain team names (no seed note)",
      sun.get("home") == "Cleveland Barons Elite" and sun.get("away") == "Compuware", str(sun))
check("the Sunday playoff game is on Sunday at 09:10 with its result",
      sun.get("date") == "2026-11-29" and sun.get("time") == "09:10" and sun.get("score") == "1-0", str(sun))
check("Saturday's pool game is unchanged", (by.get("305a8718") or {}).get("home") == "Compuware")

for raw, want in [("(2nd Seed Game) Cleveland Barons Elite", "Cleveland Barons Elite"),
                  ("Windy City Storm (3rd Seed Game)", "Windy City Storm"),
                  ("Compuware (Winner Game 5)", "Compuware"),
                  ("(A1st) Foothills Flyers", "Foothills Flyers"),
                  ("14' Naperville Sabres (CONS)", "Naperville Sabres"),
                  ("Bay State Breakers (Gold)", "Bay State Breakers (Gold)"),       # a team colour stays
                  ("Chicago Mission (Black)", "Chicago Mission (Black)"),
                  ("Team Ohio 2012 - Metzger", "Team Ohio 14U - Metzger")]:
    got = R.clean_team(raw)
    check(f"clean_team({raw!r})", got == want, got)

print("\nALL PASS" if not failures else f"\n{len(failures)} FAILED")
sys.exit(1 if failures else 0)
