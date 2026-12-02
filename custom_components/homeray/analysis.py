"""Health checks that the dashboard cannot do on its own.

Everything here reads the registries and the state machine; nothing is sent to devices.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BATTERY,
    CONF_EXCLUDE_LABEL,
    CONF_IGNORE_RECHARGEABLE,
    CONF_SILENT_HOURS,
    CONF_SILENT_SCOPE,
    GRACE,
    INTEGRATION_BAD,
    LEARN_FACTOR,
    LEARN_MAX_H,
    LEARN_MIN_H,
    LEARN_MIN_POINTS,
    LEARN_MIN_SPAN_H,
    SCOPE_BATTERY,
    STANDBY_DOMAINS,
)

BAD_STATES = ("unavailable", "unknown")
MEASURING = ("sensor", "binary_sensor")
LOW_WORDS = ("low", "critical", "empty", "very_low")
RECHARGEABLE_PLATFORMS = ("mobile_app",)


def all_devices(reg: dr.DeviceRegistry):
    """Every device entry. Iterating the registry gives entries on new Home Assistant versions
    (mapping access is deprecated there) and IDs on older ones."""
    for d in reg.devices:
        yield d if isinstance(d, dr.DeviceEntry) else reg.devices[d]


def _device_name(dev: dr.DeviceEntry) -> str:
    return dev.name_by_user or dev.name or dev.id


def _is_battery(ent: er.RegistryEntry | None, st: State) -> bool:
    dc = st.attributes.get("device_class")
    if dc == "battery":
        return True
    if dc != "enum":
        return False
    hint = " ".join(
        str(x or "")
        for x in (
            st.entity_id,
            ent and ent.translation_key,
            ent and ent.original_name,
            st.attributes.get("friendly_name"),
        )
    ).lower()
    return "batter" in hint


def _excluded(dev: dr.DeviceEntry | None, ent: er.RegistryEntry | None, label: str) -> bool:
    if not label:
        return False
    return bool((dev and label in dev.labels) or (ent and label in ent.labels))


def _devices(hass: HomeAssistant):
    """Enabled, real devices with their enabled entities and current states."""
    dev_reg = dr.async_get(hass)
    ent_reg = er.async_get(hass)
    for dev in all_devices(dev_reg):
        if dev.disabled_by or dev.entry_type == dr.DeviceEntryType.SERVICE:
            continue
        rows = []
        for ent in er.async_entries_for_device(ent_reg, dev.id):
            st = hass.states.get(ent.entity_id)
            if st is not None:
                rows.append((ent, st))
        yield dev, rows


def tracking_since(hass: HomeAssistant) -> datetime | None:
    """Oldest last_reported in the state machine: a safe estimate of when tracking began.

    last_reported starts again at every restart, so a device cannot be judged silent
    for longer than this.
    """
    oldest = None
    for st in hass.states.async_all():
        lr = getattr(st, "last_reported", None) or st.last_updated
        if oldest is None or lr < oldest:
            oldest = lr
    return oldest


def silent_candidates(hass: HomeAssistant, opts: dict[str, Any]):
    """Devices that can be judged for silence: (device, measuring entities that look fine)."""
    label = opts[CONF_EXCLUDE_LABEL]
    for dev, rows in _devices(hass):
        if label and label in dev.labels:
            continue
        good = [(e, s) for e, s in rows if s.state not in BAD_STATES and not _excluded(None, e, label)]
        if not any(s.domain in MEASURING for _, s in good):
            continue  # nothing to judge, or the whole device is unavailable (that is "not responding")
        if opts[CONF_SILENT_SCOPE] == SCOPE_BATTERY and not any(_is_battery(e, s) for e, s in rows):
            continue
        if opts[CONF_IGNORE_RECHARGEABLE] and any(e.platform in RECHARGEABLE_PLATFORMS for e, _ in rows):
            continue  # a phone app that goes quiet is normal (closed app, phone away)
        yield dev, [(e, s) for e, s in good if s.domain in MEASURING]


def rhythm_hours(points: Iterable[tuple[float, bool]], now_ts: float) -> float | None:
    """Silence threshold learned from a device's recorded reports.

    points: (timestamp, ok) pairs from the recorder; ok is False for unavailable/unknown rows.
    The longest gap between two good reports (not crossing an outage) times LEARN_FACTOR,
    kept between LEARN_MIN_H and LEARN_MAX_H. None when there is too little history.
    """
    pts = sorted(points)
    good = [t for t, ok in pts if ok]
    if len(good) < LEARN_MIN_POINTS or (now_ts - good[0]) / 3600 < LEARN_MIN_SPAN_H:
        return None
    longest, prev = 0.0, None
    for t, ok in pts:
        if not ok:
            prev = None  # an outage is not a quiet spell
            continue
        if prev is not None:
            longest = max(longest, t - prev)
        prev = t
    if longest <= 0:
        return None
    return round(min(LEARN_MAX_H, max(LEARN_MIN_H, longest / 3600 * LEARN_FACTOR)), 1)


def silent_devices(
    hass: HomeAssistant,
    opts: dict[str, Any],
    now: datetime | None = None,
    learned: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Devices that still look available but have not reported anything for a while.

    This is the case the built-in checks miss: a battery device that died at 80 % keeps its
    last values and is never marked unavailable. With learned rhythms each device gets its own
    threshold; the others use the fixed one from the options.
    """
    now = now or dt_util.utcnow()
    hours = float(opts[CONF_SILENT_HOURS])
    learned = learned or {}
    since = tracking_since(hass)
    tracked_h = (now - since).total_seconds() / 3600 if since else 0.0
    out: list[dict[str, Any]] = []
    for dev, good in silent_candidates(hass, opts):
        limit = learned.get(dev.id, hours)
        if tracked_h < limit:
            continue
        last = max(getattr(s, "last_reported", None) or s.last_updated for _, s in good)
        age = (now - last).total_seconds() / 3600
        if age >= limit:
            out.append(
                {
                    "device_id": dev.id,
                    "name": _device_name(dev),
                    "area_id": dev.area_id,
                    "model": dev.model or dev.manufacturer or "",
                    "last_reported": last.isoformat(),
                    "hours": round(age, 1),
                    "limit_hours": limit,
                    "learned": dev.id in learned,
                }
            )
    out.sort(key=lambda x: -x["hours"])
    return {
        "devices": out,
        "ready": tracked_h >= hours,
        "ready_in_hours": max(0.0, round(hours - tracked_h, 1)),
        "hours": hours,
        "learned": len(learned),
    }


def unavailable_devices(hass: HomeAssistant, opts: dict[str, Any], now: datetime | None = None) -> list[dict[str, Any]]:
    """Devices whose entities are all unavailable, as the issues card shows them (same grace period)."""
    now = now or dt_util.utcnow()
    label = opts[CONF_EXCLUDE_LABEL]
    ent_reg = er.async_get(hass)
    out = []
    for dev in all_devices(dr.async_get(hass)):
        if dev.disabled_by or (label and label in dev.labels):
            continue
        un = alive = 0
        since = None
        standby = False
        for ent in er.async_entries_for_device(ent_reg, dev.id):
            st = hass.states.get(ent.entity_id)
            if st is None:
                continue
            if st.domain in STANDBY_DOMAINS:
                standby = True
            if st.state == "unavailable":
                un += 1
                since = st.last_changed if since is None else max(since, st.last_changed)
            elif st.state != "unknown":
                alive += 1
        if un and not alive and since is not None and now - since >= GRACE:
            out.append(
                {
                    "device_id": dev.id,
                    "name": _device_name(dev),
                    "area_id": dev.area_id,
                    "since": since.isoformat(),
                    "standby": standby,
                }
            )
    out.sort(key=lambda x: x["since"])
    return out


def integration_issues(hass: HomeAssistant, running: bool = True) -> list[dict[str, Any]]:
    """Config entries that are not working. "not_loaded" only counts when Home Assistant is running."""
    out = []
    for entry in hass.config_entries.async_entries():
        state = entry.state.value if hasattr(entry.state, "value") else str(entry.state)
        if entry.disabled_by or entry.source == "ignore" or state not in INTEGRATION_BAD:
            continue
        if state == "not_loaded" and not running:
            continue
        out.append({"entry_id": entry.entry_id, "domain": entry.domain, "title": entry.title, "state": state})
    return out


def _rechargeable(rows) -> bool:
    for ent, st in rows:
        dc = st.attributes.get("device_class")
        if dc in ("battery_charging", "energy_storage"):
            return True
        if ent.platform in RECHARGEABLE_PLATFORMS:
            return True
    return False


def low_batteries(hass: HomeAssistant, opts: dict[str, Any]) -> list[dict[str, Any]]:
    """Low batteries from percentage, binary and low/medium/high sensors, one row per device."""
    lim = float(opts[CONF_BATTERY])
    label = opts[CONF_EXCLUDE_LABEL]
    best: dict[str, dict[str, Any]] = {}
    rank = {"level": 0, "low": 1, "unavailable": 2}

    def add(key: str, item: dict[str, Any]) -> None:
        cur = best.get(key)
        if cur is None or rank[item["kind"]] < rank[cur["kind"]] or (
            item["kind"] == cur["kind"] == "level" and item["level"] < cur["level"]
        ):
            best[key] = item

    for dev, rows in _devices(hass):
        if label and label in dev.labels:
            continue
        if opts[CONF_IGNORE_RECHARGEABLE] and _rechargeable(rows):
            continue
        dev_ok = any(s.state not in BAD_STATES for _, s in rows)
        for ent, st in rows:
            if _excluded(None, ent, label) or not _is_battery(ent, st):
                continue
            base = {
                "entity_id": st.entity_id,
                "device_id": dev.id,
                "name": st.attributes.get("friendly_name") or _device_name(dev),
            }
            if st.state in BAD_STATES:
                # a battery that stopped reporting while the rest of the device still works
                if dev_ok and st.domain == "sensor":
                    add(dev.id, {**base, "kind": "unavailable", "level": None})
                continue
            if st.domain == "binary_sensor":
                if st.state == "on":
                    add(dev.id, {**base, "kind": "low", "level": None})
                continue
            if st.attributes.get("device_class") == "enum":
                if str(st.state).lower() in LOW_WORDS:
                    add(dev.id, {**base, "kind": "low", "level": None, "text": st.state})
                continue
            try:
                lvl = float(st.state)
            except (TypeError, ValueError):
                continue
            if lvl < lim:
                add(dev.id, {**base, "kind": "level", "level": round(lvl)})
    out = list(best.values())
    out.sort(key=lambda x: (rank[x["kind"]], x["level"] if x["level"] is not None else 0))
    return out
