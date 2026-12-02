"""Snoozes, the problem log and the events fired when a problem starts or ends."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar, device_registry as dr
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    EVENT_PROBLEM,
    EVENT_RESOLVED,
    LOG_DAYS,
    LOG_MAX,
    LOG_STORE,
    SNOOZE_MIN_AGE,
    SNOOZE_STORE,
    STORE_VERSION,
)

TEXT = {
    "en": {
        "unavailable": ("{name} is not responding", "{name} is responding again"),
        "silent": ("{name} has gone silent", "{name} is reporting again"),
        "battery": ("{name}: battery low", "{name}: battery fine again"),
        "integration": ("{name} has stopped", "{name} is running again"),
        "title": "Homeray",
        "after": " (after {dur})",
    },
    "it": {
        "unavailable": ("{name} non risponde", "{name} risponde di nuovo"),
        "silent": ("{name} è muto", "{name} trasmette di nuovo"),
        "battery": ("{name}: batteria scarica", "{name}: batteria di nuovo a posto"),
        "integration": ("{name} si è fermata", "{name} funziona di nuovo"),
        "title": "Homeray",
        "after": " (dopo {dur})",
    },
}


def lang(hass: HomeAssistant) -> str:
    return "it" if str(hass.config.language or "en").lower().startswith("it") else "en"


def duration(seconds: float, lg: str) -> str:
    m = int(seconds // 60)
    if m < 60:
        return f"{max(m, 1)} min"
    h = m // 60
    if h < 48:
        return f"{h} h" if lg == "en" else (f"{h} ora" if h == 1 else f"{h} ore")
    d = h // 24
    if lg == "it":
        return f"{d} giorno" if d == 1 else f"{d} giorni"
    return f"{d} day" if d == 1 else f"{d} days"


class Tracker:
    """Keeps snoozes and the log on disk and turns snapshot changes into events."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._snooze_store: Store[dict[str, Any]] = Store(hass, STORE_VERSION, SNOOZE_STORE)
        self._log_store: Store[dict[str, Any]] = Store(hass, STORE_VERSION, LOG_STORE)
        self.snoozes: dict[str, dict[str, Any]] = {}
        self.log: list[dict[str, Any]] = []
        self.active: dict[str, dict[str, Any]] | None = None  # key -> problem, None until the baseline

    async def async_load(self) -> None:
        data = await self._snooze_store.async_load() or {}
        self.snoozes = dict(data.get("snoozes", {}))
        data = await self._log_store.async_load() or {}
        self.log = list(data.get("log", []))
        self.active_saved = dict(data.get("active", {}))

    # ---------- snoozes ----------
    def snooze(self, device_id: str, hours: float | None, now: datetime | None = None) -> None:
        now = now or dt_util.utcnow()
        self.snoozes[device_id] = {
            "until": (now + timedelta(hours=hours)).isoformat() if hours else None,
            "since": now.isoformat(),
        }
        self._snooze_store.async_delay_save(lambda: {"snoozes": self.snoozes}, 1)

    def unsnooze(self, device_id: str) -> bool:
        found = self.snoozes.pop(device_id, None) is not None
        self._snooze_store.async_delay_save(lambda: {"snoozes": self.snoozes}, 1)
        return found

    def expire(self, problem_devices: set[str], now: datetime | None = None) -> None:
        """Drop snoozes that ran out, and "until fixed" ones whose device is fine again."""
        now = now or dt_util.utcnow()
        changed = False
        for dev_id, s in list(self.snoozes.items()):
            until = dt_util.parse_datetime(s["until"]) if s.get("until") else None
            since = dt_util.parse_datetime(s.get("since") or "") or now
            if until is not None and until <= now:
                del self.snoozes[dev_id]
                changed = True
            elif until is None and dev_id not in problem_devices and now - since >= SNOOZE_MIN_AGE:
                del self.snoozes[dev_id]
                changed = True
            elif dr.async_get(self.hass).async_get(dev_id) is None:
                del self.snoozes[dev_id]
                changed = True
        if changed:
            self._snooze_store.async_delay_save(lambda: {"snoozes": self.snoozes}, 1)

    def snoozed_list(self) -> list[dict[str, Any]]:
        reg = dr.async_get(self.hass)
        out = []
        for dev_id, s in self.snoozes.items():
            dev = reg.async_get(dev_id)
            out.append(
                {
                    "device_id": dev_id,
                    "name": (dev.name_by_user or dev.name) if dev else dev_id,
                    "until": s.get("until"),
                    "since": s.get("since"),
                }
            )
        out.sort(key=lambda x: (x["until"] is None, x["until"] or ""))
        return out

    # ---------- events and log ----------
    def update(
        self, problems: dict[str, dict[str, Any]], baseline: bool, now: datetime | None = None, snoozed: set[str] | None = None
    ) -> None:
        """problems: key -> {kind, device_id|entry_id, name, area}. Fires events for what changed.

        A problem that disappears because its device was snoozed is dropped without a "resolved" event.
        """
        now = now or dt_util.utcnow()
        if self.active is None:
            if not baseline:
                return
            # first look after start: keep the start time of problems that were already open
            saved = getattr(self, "active_saved", {})
            self.active = {k: {**v, "start": saved.get(k, {}).get("start", now.isoformat())} for k, v in problems.items()}
            self._save_log()
            return
        lg = lang(self.hass)
        for key, p in problems.items():
            if key in self.active:
                continue
            self.active[key] = {**p, "start": now.isoformat()}
            self._event(EVENT_PROBLEM, p, lg, now)
        for key in [k for k in self.active if k not in problems]:
            p = self.active.pop(key)
            if p.get("device_id") and p["device_id"] in (snoozed or ()):
                continue
            start = dt_util.parse_datetime(p.get("start") or "") or now
            self._event(EVENT_RESOLVED, p, lg, now, (now - start).total_seconds())
        self._save_log()

    def _event(self, ev: str, p: dict[str, Any], lg: str, now: datetime, secs: float | None = None) -> None:
        t = TEXT[lg]
        msg = t[p["kind"]][0 if ev == EVENT_PROBLEM else 1].format(name=p["name"])
        if secs is not None:
            msg += t["after"].format(dur=duration(secs, lg))
        area = None
        if p.get("area_id"):
            a = ar.async_get(self.hass).async_get_area(p["area_id"])
            area = a.name if a else None
        data = {
            "kind": p["kind"],
            "device_id": p.get("device_id"),
            "entry_id": p.get("entry_id"),
            "name": p["name"],
            "area": area,
            "title": t["title"],
            "message": msg,
        }
        if secs is not None:
            data["duration"] = round(secs)
        self.hass.bus.async_fire(ev, data)
        self.log.append(
            {
                "t": now.isoformat(),
                "event": "problem" if ev == EVENT_PROBLEM else "resolved",
                "kind": p["kind"],
                "id": p.get("device_id") or p.get("entry_id"),
                "name": p["name"],
                "area": area,
                **({"duration": round(secs)} if secs is not None else {}),
            }
        )

    def _save_log(self) -> None:
        cut = (dt_util.utcnow() - timedelta(days=LOG_DAYS)).isoformat()
        self.log = [x for x in self.log if x["t"] >= cut][-LOG_MAX:]
        self._log_store.async_delay_save(lambda: {"log": self.log, "active": self.active or {}}, 5)

    def entries(self, days: int) -> list[dict[str, Any]]:
        cut = (dt_util.utcnow() - timedelta(days=days)).isoformat()
        return [x for x in self.log if x["t"] >= cut]

    def open_problems(self) -> list[dict[str, Any]]:
        return [
            {"kind": v["kind"], "id": v.get("device_id") or v.get("entry_id"), "name": v["name"], "start": v.get("start")}
            for v in (self.active or {}).values()
        ]
