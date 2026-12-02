"""Learns how often each device usually reports, from the recorder's history.

Runs a few times a day, in the recorder's own thread pool. Without the recorder (or for
entities it does not record) the fixed threshold from the options is used.
"""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .analysis import BAD_STATES, rhythm_hours, silent_candidates
from .const import LEARN_DAYS

_LOGGER = logging.getLogger(__name__)


def _rows_to_points(rows: list[Any]) -> list[tuple[float, bool]]:
    pts = []
    for r in rows:
        if isinstance(r, dict):
            t = r.get("lu", r.get("lc"))
            st = r.get("s", r.get("state"))
        else:
            t = r.last_updated.timestamp()
            st = r.state
        if t is not None:
            pts.append((float(t), st not in BAD_STATES))
    return pts


async def async_learn(hass: HomeAssistant, opts: dict[str, Any]) -> dict[str, float]:
    """device_id -> silence threshold in hours, for the devices with enough history."""
    if "recorder" not in hass.config.components:
        return {}
    from homeassistant.components.recorder import get_instance, history  # noqa: PLC0415

    devices = {dev.id: [e.entity_id for e, _ in good] for dev, good in silent_candidates(hass, opts)}
    entity_ids = sorted({eid for ids in devices.values() for eid in ids})
    if not entity_ids:
        return {}
    now = dt_util.utcnow()
    start = now - timedelta(days=LEARN_DAYS)

    def _read() -> dict[str, list[Any]]:
        return history.get_significant_states(
            hass,
            start,
            now,
            entity_ids,
            include_start_time_state=False,
            significant_changes_only=False,
            minimal_response=True,
            no_attributes=True,
            compressed_state_format=True,
        )

    try:
        res = await get_instance(hass).async_add_executor_job(_read)
    except Exception:  # noqa: BLE001 - the recorder can be busy or migrating; keep the fixed threshold
        _LOGGER.debug("Could not read the history to learn device rhythms", exc_info=True)
        return {}
    out: dict[str, float] = {}
    now_ts = now.timestamp()
    for dev_id, ids in devices.items():
        pts: list[tuple[float, bool]] = []
        for eid in ids:
            pts.extend(_rows_to_points(res.get(eid, [])))
        h = rhythm_hours(pts, now_ts)
        if h is not None:
            out[dev_id] = h
    return out
