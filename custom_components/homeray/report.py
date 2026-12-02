"""Summary of the last days from the problem log, for the weekly report and the Pro history card."""

from __future__ import annotations

from typing import Any

from .tracker import Tracker, duration

LINES = {
    "en": {
        "head": "Homeray, last {d} days:",
        "none": "no problems.",
        "count": {
            "unavailable": ("{n} outage", "{n} outages"),
            "silent": ("{n} silent device", "{n} silent devices"),
            "battery": ("{n} low battery", "{n} low batteries"),
            "integration": ("{n} stopped integration", "{n} stopped integrations"),
        },
        "worst": "Most problems: {name} ({n}).",
        "longest": "Longest: {name}, {dur}.",
        "open": "Still open: {n}.",
    },
    "it": {
        "head": "Homeray, ultimi {d} giorni:",
        "none": "nessun problema.",
        "count": {
            "unavailable": ("{n} caduta", "{n} cadute"),
            "silent": ("{n} dispositivo muto", "{n} dispositivi muti"),
            "battery": ("{n} batteria scarica", "{n} batterie scariche"),
            "integration": ("{n} integrazione ferma", "{n} integrazioni ferme"),
        },
        "worst": "Più problemi: {name} ({n}).",
        "longest": "Il più lungo: {name}, {dur}.",
        "open": "Ancora aperti: {n}.",
    },
}


def summary(tracker: Tracker, days: int, lg: str) -> dict[str, Any]:
    rows = tracker.entries(days)
    starts = [r for r in rows if r["event"] == "problem"]
    ends = [r for r in rows if r["event"] == "resolved"]
    by_kind = {k: 0 for k in ("unavailable", "silent", "battery", "integration")}
    for r in starts:
        by_kind[r["kind"]] = by_kind.get(r["kind"], 0) + 1
    per: dict[str, dict[str, Any]] = {}
    for r in starts + ends:
        p = per.setdefault(r["id"] or r["name"], {"name": r["name"], "id": r["id"], "count": 0, "downtime": 0})
        if r["event"] == "problem":
            p["count"] += 1
        else:
            p["downtime"] += r.get("duration", 0)
    top = sorted(per.values(), key=lambda x: (-x["count"], -x["downtime"]))[:5]
    longest = max(ends, key=lambda r: r.get("duration", 0), default=None)
    open_ = tracker.open_problems()
    t = LINES[lg]
    parts = [t["head"].format(d=days)]
    counted = [t["count"][k][0 if n == 1 else 1].format(n=n) for k, n in by_kind.items() if n]
    parts.append((", ".join(counted) + ".") if counted else t["none"])
    if top and top[0]["count"] > 1:
        parts.append(t["worst"].format(name=top[0]["name"], n=top[0]["count"]))
    if longest and longest.get("duration"):
        parts.append(t["longest"].format(name=longest["name"], dur=duration(longest["duration"], lg)))
    if open_:
        parts.append(t["open"].format(n=len(open_)))
    return {
        "days": days,
        "by_kind": by_kind,
        "resolved": len(ends),
        "top": top,
        "longest": {"name": longest["name"], "duration": longest.get("duration", 0)} if longest else None,
        "open": open_,
        "message": " ".join(parts),
    }
