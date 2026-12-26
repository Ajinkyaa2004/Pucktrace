"""Renders every kind of answer in the real page, as a normal user and as an admin, and fails on any
error (6 Dec 2026: the game-number box crashed the page for non-admins). Run: python3 tests/ui_smoke.py"""
import sys, json
from playwright.sync_api import sync_playwright
import os
html = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "frontend", "index.html")
html = os.path.abspath(html)
CHROME = os.environ.get("CHROME", "/opt/pw-browsers/chromium-1243/chrome-linux64/chrome")
P = dict(t1="Team A U15", t2="Team B U15", comp="Some League", date="2026-12-04", id="1")
base = lambda auto, steps=[]: dict(parsed=P, steps=steps, teams=dict(t1n=dict(), t2n=dict()), auto=auto)
g = dict(source="gamesheet", adapter="gamesheet", site="gamesheetstats.com", league="L", home="Team A", away="Team B", date="2026-12-04",
         kind="protocol", url="https://gamesheetstats.com/seasons/1/games/2", confidence=0.9, team_scores=[1, 1], reasons=["same date"])
cz = dict(g, site="hokej.cz", url="https://www.hokej.cz/zapas/1", vpn="hokej.cz", kind="schedule")
ht = dict(g, site="lscluster.hockeytech.com", url="https://lscluster.hockeytech.com/game_reports/official-game-report.php?client_code=ohl&game_id=1", game_center="https://ontariohockeyleague.com/gamecentre/1")
cands = [
  dict(source="spordle", adapter="spordle", site="page.spordle.com", league="Thunder Bay Minor Hockey Association", home="Thunder Bay Queens U15 AA",
       away="South end rangers u15AA", date="2026-11-22", when="Sun 22 Nov, 3:00 PM Thunder Bay time", kind="schedule",
       url="https://page.spordle.com/thunder-bay-minor-hockey-association/schedule", confidence=0.5, team_scores=[0, 0],
       blocked="page.spordle.com", pdf="https://pdf.play.spordle.com/game/", spordle=True, message="This game is on Spordle", reasons=["x"]),
  dict(source="blocked", adapter="blocked", site="rseqhockey.com", league="RSEQ", home="A", away="B", date="2026-11-22", kind="schedule",
       url="https://scolaire.rseqhockey.com/schedule", confidence=0.5, team_scores=[0, 0], blocked="rseq", pdf="https://pdf.play.spordle.com/game/", reasons=["y"]),
]
owha = dict(g, site="owhlu22elite.ca", url="https://www.owhlu22elite.ca/division/1594/14813/game/view/2050145", mirror=True,
            report_url="https://www.owha.on.ca/division/0/14783/gamesheet/2050145", games_url="https://www.owha.on.ca/division/0/14783/games",
            message="OWHA hides its gamesheets from the public, so this opens the same game (#2050145) on OWHA's U22 Elite site.")
gthl = dict(source="blocked", adapter="blocked", site="gthlcanada.com", league="GTHL", home="A", away="B", date="2026-12-14", kind="schedule", url="https://gthlcanada.com/schedule/",
            confidence=0.5, team_scores=[0, 0], blocked="gthlcanada.com", message="GTHL game reports open only with a GTHL login.", todo="Open the schedule, set From and To to 14 Dec 2026.", reasons=["z"])
MUST = {"owha: same game on its U22 site": ["2050145", "gamesheet/2050145", "OWHA games page", "U22 Elite"], "closed league with its own steps": ["GTHL login", "14 Dec 2026"]}
shapes = {
 "blocked: Spordle + RSEQ number box": base(dict(verdict="check", candidates=cands, adapters=[], seconds=3)),
 "owha: same game on its U22 site": base(dict(verdict="found", best=owha, candidates=[owha], adapters=[], seconds=1)),
 "owha: two games to pick from": base(dict(verdict="check", candidates=[owha, g], adapters=[], seconds=1)),
 "closed league with its own steps": base(dict(verdict="check", candidates=[gthl], adapters=[], seconds=1)),
 "found": base(dict(verdict="found", best=g, candidates=[g], adapters=[], seconds=2)),
 "found+gamecenter": base(dict(verdict="found", best=ht, candidates=[ht, g], adapters=[], seconds=2)),
 "check+vpn": base(dict(verdict="check", candidates=[cz, g], adapters=[], seconds=2)),
 "none": base(dict(verdict="none", candidates=[], adapters=[dict(name="gamesheet", site="gamesheetstats.com", ok=True, n=0)], seconds=4)),
 "saved": base(None, steps=[dict(links=[dict(kind="protocol", url=g["url"], note="saved by X")])]),
}
RESULTS = []
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=CHROME if os.path.exists(CHROME) else None)
    pg = b.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.route("**/api/**", lambda route: route.fulfill(status=200, body="{}", content_type="application/json"))
    pg.goto("file://" + html); pg.wait_for_timeout(800)
    for admin in (False, True):
        for name, r in shapes.items():
            out = pg.evaluate("""([r,admin])=>{try{IS_ADMIN=admin}catch(e){}
              try{render(r,'[1] x');return 'ok '+document.querySelector('#out').innerText.slice(0,40).replace(/\\n/g,' ')}catch(e){return 'ERROR '+e}}""", [r, admin])
            text = pg.evaluate("()=>document.querySelector('#out').innerText")
            miss = [w for w in MUST.get(name, []) if w not in text]
            out = out if not miss else "ERROR missing " + ", ".join(miss)
            RESULTS.append(out)
            print(("admin " if admin else "user  ") + name.ljust(36), out)
    print("page errors:", errs[:5]); b.close()
    bad = [1 for l in RESULTS if not l.startswith("ok")] + errs
    print("ALL PASS" if not bad else "FAILED"); sys.exit(1 if bad else 0)
