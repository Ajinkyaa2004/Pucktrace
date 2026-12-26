"""Notices a league site that has gone quiet.

In November and December 2026 two sites were rebuilt (atlantichockey.org, sihf.ch): their readers
kept answering "no game", every search of those leagues became Not found, and nobody could see why.
This counts, per source, how often a search it was asked for found something. A source that used to
find games and now finds none for longer than chance allows is listed as quiet: on the Status
screen, and in /api/healthz. It costs nothing: no page is read for it."""
from __future__ import annotations
import hashlib, json, math, threading, time
from pathlib import Path

STATE = Path(__file__).resolve().parent.parent / "data" / "site_watch.json"
MIN_HITS = 5            # a source must have found this many games before its silence means anything
MIN_STREAK = 8
CHANCE = 0.001          # quiet when so many empty answers in a row would be this unlikely
SKIP = {"index", "web search", "blocked league"}
_lock = threading.Lock()
_state: dict | None = None
_saved = 0.0


def _load() -> dict:
    global _state
    if _state is None:
        try:
            _state = json.loads(STATE.read_text(encoding="utf-8"))
        except Exception:
            _state = {}
    return _state


def note(header: str, results: list[dict]) -> None:
    """results: what each asked source gave for one search ({adapter, site, ok, candidates})."""
    global _saved
    header = hashlib.sha1(header.encode()).hexdigest()[:12]        # only to recognise the same search again
    with _lock:
        st = _load()
        for r in results:
            if r["adapter"] in SKIP or not r.get("ok"):
                continue                       # an error or a timeout shows itself elsewhere
            s = st.setdefault(r["adapter"], dict(site=r.get("site"), asked=0, hits=0, streak=0, last_hit=None, last=None))
            if s.get("last") == header:        # the same search again
                continue
            s["last"], s["site"] = header, r.get("site")
            # the last 400 searches or so count: a rate from September says little in March
            if s["asked"] >= 400:
                s["asked"], s["hits"] = s["asked"] / 2, s["hits"] / 2
            s["asked"] += 1
            if r.get("candidates"):
                s["hits"] += 1
                s["streak"], s["last_hit"] = 0, time.strftime("%Y-%m-%d")
            else:
                s["streak"] += 1
        if time.time() - _saved > 60:
            _saved = time.time()
            try:
                STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
            except Exception:
                pass


def limit(s: dict) -> int:
    """Empty answers in a row that are still normal for this source."""
    before = max(s["asked"] - s["streak"], 1)          # its rate while it still answered
    p = min(max(s["hits"] / before, 0.01), 0.95)
    return max(MIN_STREAK, math.ceil(math.log(CHANCE) / math.log(1 - p)))


def quiet() -> list[dict]:
    with _lock:
        return [dict(source=k, site=s.get("site"), empty=s["streak"], last_hit=s.get("last_hit")) for k, s in _load().items()
                if s["hits"] >= MIN_HITS and s["streak"] >= limit(s)]
