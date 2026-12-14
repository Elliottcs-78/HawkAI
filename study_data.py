"""The researchers' view of the study logs: who took part, what each participant typed and did,
and a spreadsheet of every action. Reads the events table (or the local log files when no database is set)."""
import csv
import io
import json
import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from config import DATABASE_URL, LOG_DIR

EASTERN = ZoneInfo("America/New_York")
INTENTS = {"definition": "Asking what the sociological imagination is",
           "own_story": "Describing their own life", "explore": "A topic or question"}


# ---- where the data is ---------------------------------------------------------------------
def storage() -> str:
    """'database' when study data is saved for good, 'temporary' on the live site without a database,
    'local' when running on a computer (saved to files in logs/)."""
    if DATABASE_URL:
        return "database"
    return "temporary" if os.getenv("VERCEL") else "local"


def load_events() -> list[dict]:
    if DATABASE_URL:
        import psycopg
        with psycopg.connect(DATABASE_URL, connect_timeout=10) as conn:
            rows = conn.execute("SELECT ts, event, session, pid, data FROM events ORDER BY ts, id").fetchall()
        return [{"ts": ts, "event": ev, "session": s or "", "pid": p or "", **(d or {})} for ts, ev, s, p, d in rows]
    events = []
    for path in sorted(LOG_DIR.glob("events-*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            e["ts"] = datetime.fromisoformat(e["ts"])
            e.setdefault("session", "")
            e.setdefault("pid", "")
            events.append(e)
    return sorted(events, key=lambda e: e["ts"])


# ---- reading the events --------------------------------------------------------------------
def who(e: dict) -> str:
    return e["pid"] or f"no ID ({e['session'][:6] or 'unknown'})"


def eastern(ts: datetime) -> datetime:
    return (ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)).astimezone(EASTERN)


def participants(events: list[dict]) -> list[dict]:
    people = {}
    for e in events:
        p = people.setdefault(who(e), {"id": who(e), "first": e["ts"], "last": e["ts"], "sessions": set(),
                                       "questions": 0, "opened": 0, "actions": 0})
        p["last"] = e["ts"]
        p["sessions"].add(e["session"])
        p["actions"] += 1
        p["questions"] += e["event"] == "chat"
        p["opened"] += e["event"] == "story"
    out = []
    for p in people.values():
        out.append({**p, "sessions": len(p["sessions"]), "start": eastern(p["first"]),
                    "minutes": max(0, round((p["last"] - p["first"]).total_seconds() / 60))})
    return sorted(out, key=lambda p: p["first"], reverse=True)


def describe(e: dict, title) -> dict:
    """One event as plain words: what the participant did, what they typed, what HawkAI gave back."""
    ev = e["event"]
    shown = [title(s) for s in e.get("stories") or []]
    d = {"action": ev, "typed": "", "answer": "", "shown": shown, "opened": "", "note": ""}
    if ev == "start":
        d.update(action="Typed on the home page", typed=e.get("message", ""),
                 note=f"HawkAI read it as: {INTENTS.get(e.get('intent'), e.get('intent', ''))}")
    elif ev == "story":
        d.update(action="Opened a narrative", opened=title(e.get("story_id")))
    elif ev == "read_full":
        d.update(action="Opened the full narrative", opened=title(e.get("story_id")))
    elif ev == "more":
        d.update(action={"similar": "Read a similar narrative", "different": "See it in another part of life"}
                 .get(e.get("kind"), "More narratives"), opened=title(e.get("story_id")))
    elif ev == "connect":
        d.update(action="Connect it to your own life", typed=e.get("story", ""), answer=e.get("noticed", ""))
    elif ev == "chat":
        how = "clicked a suggested question" if e.get("via") == "suggested" else "typed a question"
        d.update(action=f"Asked HawkAI ({how})", typed=e.get("message", ""), answer=e.get("response", ""),
                 opened=title(e.get("story_id")), note=f"Question {e.get('turn', '')} about this narrative")
    else:
        d.update(action=ev, typed=e.get("message") or e.get("query") or "")
    return d


def timeline(events: list[dict], pid: str, title) -> list[dict]:
    return [{"time": eastern(e["ts"]), "session": e["session"], **describe(e, title)} for e in events if who(e) == pid]


def spreadsheet(events: list[dict], title) -> str:
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["participant", "session", "date", "time (Eastern)", "action", "student typed", "HawkAI answered",
                "narrative", "narratives shown", "note"])
    for e in sorted(events, key=lambda e: (who(e), e["ts"])):
        d, t = describe(e, title), eastern(e["ts"])
        w.writerow([who(e), e["session"], t.strftime("%Y-%m-%d"), t.strftime("%H:%M:%S"), d["action"], d["typed"],
                    d["answer"], d["opened"], " | ".join(d["shown"]), d["note"]])
    return "﻿" + out.getvalue()  # the mark at the start makes Excel read the file as UTF-8
