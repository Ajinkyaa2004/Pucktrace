"""A league site that stops giving games is noticed (backend/sitewatch.py).

Run: .venv/bin/python -m pytest -q tests/test_sitewatch.py      (no network)
"""
import sys
sys.path.insert(0, ".")
from backend import sitewatch as W


def ans(n, adapter="ayhl", ok=True):
    return [dict(adapter=adapter, site="atlantichockey.org", ok=ok, candidates=[{}] * n)]


def test_quiet_after_a_rebuild(monkeypatch, tmp_path):
    monkeypatch.setattr(W, "STATE", tmp_path / "w.json"); monkeypatch.setattr(W, "_state", None)
    for i in range(20):
        W.note(f"h{i}", ans(1 if i % 4 else 0))          # three of four searches find the game
    assert W.quiet() == []
    for i in range(7):
        W.note(f"q{i}", ans(0))
    assert W.quiet() == []
    for i in range(7, 12):
        W.note(f"q{i}", ans(0))
    assert [q["site"] for q in W.quiet()] == ["atlantichockey.org"]
    W.note("again", ans(1))                              # the reader was fixed
    assert W.quiet() == []


def test_no_false_alarm(monkeypatch, tmp_path):
    monkeypatch.setattr(W, "STATE", tmp_path / "w.json"); monkeypatch.setattr(W, "_state", None)
    for i in range(200):                                 # asked for many games that are elsewhere: one in twenty is here
        W.note(f"r{i}", ans(1 if i % 20 == 0 else 0, "ramp"))
    for i in range(50):
        W.note(f"s{i}", ans(0, "ramp"))
    assert W.quiet() == []
    for i in range(30):                                  # one search repeated, timeouts, and a source that never found anything
        W.note("same", ans(0, "sihf")); W.note(f"t{i}", ans(0, "sihf", ok=False)); W.note(f"n{i}", ans(0, "never"))
    assert W.quiet() == []
