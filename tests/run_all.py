"""Every offline test, in one go: the checks GitHub runs on each push before the office PC takes the
new version (.github/workflows/tests.yml, deploy/windows/update.ps1).

    python tests/run_all.py            # all unit tests, then the page test in a real browser
    python tests/run_all.py --no-ui    # without the browser test

Files with pytest functions run under pytest; the others are scripts that print ok / FAIL and end
with a non-zero code on any failure. probe_*.py files read live sites and are not run here."""
import os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
env = dict(os.environ, LIGHT_MODE="1", GAME_LIST="0", PYTHONPATH=str(ROOT))
failed = []
for f in sorted((ROOT / "tests").glob("test_*.py")):
    pytest_style = "\ndef test_" in f.read_text(encoding="utf-8")
    cmd = [sys.executable, "-m", "pytest", "-q", str(f)] if pytest_style else [sys.executable, str(f)]
    r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    print(f"{'ok  ' if r.returncode == 0 else 'FAIL'} {f.name:28} {last[:90]}")
    if r.returncode != 0:
        failed.append(f.name)
        print(r.stdout[-3000:], r.stderr[-2000:], sep="\n")
if "--no-ui" not in sys.argv:
    r = subprocess.run([sys.executable, str(ROOT / "tests" / "ui_smoke.py")], cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    print(f"{'ok  ' if r.returncode == 0 else 'FAIL'} {'ui_smoke.py':28} {last[:90]}")
    if r.returncode != 0:
        failed.append("ui_smoke.py")
        print(r.stdout[-3000:], r.stderr[-2000:], sep="\n")
print("\nALL PASS" if not failed else f"\n{len(failed)} FAILED: {', '.join(failed)}")
sys.exit(1 if failed else 0)
