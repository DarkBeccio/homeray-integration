"""Homeray: health checks and network discovery for the Homeray dashboard cards."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import (
    CoreState,
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .analysis import integration_issues, low_batteries, silent_devices, unavailable_devices
from .const import CONF_LEARN, DEFAULTS, DOMAIN, LEARN_EVERY, UPDATE_INTERVAL
from .learn import async_learn
from .network import discover
from .report import summary
from .tracker import Tracker, lang

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type HomerayConfigEntry = ConfigEntry[HomerayCoordinator]


def entry_options(entry: ConfigEntry) -> dict[str, Any]:
    return {**DEFAULTS, **entry.options}


class HomerayCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Runs the checks every few minutes; they only read Home Assistant's own data."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL)
        self.tracker = Tracker(hass)
        self.learned: dict[str, float] = {}

    def snapshot(self) -> dict[str, Any]:
        """Current results, without what is snoozed. Also returns every open problem by key."""
        opts = entry_options(self.config_entry)
        running = self.hass.state is CoreState.running
        learned = self.learned if opts.get(CONF_LEARN) else {}
        silent = silent_devices(self.hass, opts, learned=learned)
        batteries = low_batteries(self.hass, opts)
        unavailable = unavailable_devices(self.hass, opts)
        integrations = integration_issues(self.hass, running)

        problem_devs = {d["device_id"] for d in silent["devices"]} | {b["device_id"] for b in batteries}
        problem_devs |= {d["device_id"] for d in unavailable}
        self.tracker.expire(problem_devs)
        snoozed = set(self.tracker.snoozes)

        silent = {**silent, "devices": [d for d in silent["devices"] if d["device_id"] not in snoozed]}
        batteries = [b for b in batteries if b["device_id"] not in snoozed]
        unavailable = [d for d in unavailable if d["device_id"] not in snoozed]

        problems: dict[str, dict[str, Any]] = {}
        for d in unavailable:
            if not d["standby"]:
                problems["unavailable:" + d["device_id"]] = {"kind": "unavailable", **_pick(d)}
        for d in silent["devices"]:
            problems["silent:" + d["device_id"]] = {"kind": "silent", **_pick(d)}
        for b in batteries:
            problems["battery:" + b["device_id"]] = {"kind": "battery", **_pick(b)}
        for i in integrations:
            problems["integration:" + i["entry_id"]] = {
                "kind": "integration",
                "entry_id": i["entry_id"],
                "name": i["title"] or i["domain"],
            }
        return {
            "silent": silent,
            "batteries": batteries,
            "unavailable": unavailable,
            "integrations": integrations,
            "snoozed": self.tracker.snoozed_list(),
            "options": opts,
            "_problems": problems,
            "_running": running,
        }

    async def _async_update_data(self) -> dict[str, Any]:
        snap = self.snapshot()
        self.tracker.update(snap["_problems"], baseline=snap["_running"], snoozed=set(self.tracker.snoozes))
        return snap

    async def async_learn(self, *_: Any) -> None:
        if not entry_options(self.config_entry).get(CONF_LEARN):
            self.learned = {}
            return
        self.learned = await async_learn(self.hass, entry_options(self.config_entry))
        _LOGGER.debug("Learned the rhythm of %s devices", len(self.learned))


def _pick(d: dict[str, Any]) -> dict[str, Any]:
    return {"device_id": d["device_id"], "name": d["name"], "area_id": d.get("area_id")}


def public(snap: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in snap.items() if not k.startswith("_")}


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    _register_ws(hass)
    _register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HomerayConfigEntry) -> bool:
    coordinator = HomerayCoordinator(hass, entry)
    await coordinator.tracker.async_load()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))

    async def _learn_now(*_: Any) -> None:
        await coordinator.async_learn()
        await coordinator.async_request_refresh()

    # learning reads days of history: start it once Home Assistant is up, then a few times a day
    @callback
    def _started(_: HomeAssistant) -> None:
        entry.async_create_background_task(hass, _learn_now(), "homeray_learn")

    entry.async_on_unload(async_at_started(hass, _started))
    entry.async_on_unload(async_track_time_interval(hass, _learn_now, LEARN_EVERY))
    return True


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: HomerayConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


def _coordinator(hass: HomeAssistant) -> HomerayCoordinator | None:
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        return entry.runtime_data
    return None


@callback
def _register_ws(hass: HomeAssistant) -> None:
    for cmd in (ws_status, ws_network, ws_snooze, ws_unsnooze, ws_log):
        websocket_api.async_register_command(hass, cmd)


@callback
def _not_loaded(connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    connection.send_error(msg["id"], "not_loaded", "Homeray is not set up")


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "homeray/status"})
@callback
def ws_status(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Silent devices, low batteries and snoozes, computed now."""
    coord = _coordinator(hass)
    if coord is None:
        _not_loaded(connection, msg)
        return
    connection.send_result(msg["id"], {"version": 2, **public(coord.snapshot())})


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "homeray/network"})
@callback
def ws_network(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Floors and network devices for the map card."""
    if _coordinator(hass) is None:
        _not_loaded(connection, msg)
        return
    connection.send_result(msg["id"], {"version": 1, **discover(hass)})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "homeray/snooze",
        vol.Required("device_id"): str,
        # hours to stay quiet; leave out (or null) to stay quiet until the device is fine again
        vol.Optional("hours"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0.1, max=24 * 90))),
    }
)
@websocket_api.async_response
async def ws_snooze(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    coord = _coordinator(hass)
    if coord is None:
        _not_loaded(connection, msg)
        return
    from homeassistant.helpers import device_registry as dr  # noqa: PLC0415

    if dr.async_get(hass).async_get(msg["device_id"]) is None:
        connection.send_error(msg["id"], "not_found", "Unknown device")
        return
    coord.tracker.snooze(msg["device_id"], msg.get("hours"))
    await coord.async_refresh()
    connection.send_result(msg["id"], {"snoozed": coord.tracker.snoozed_list()})


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "homeray/unsnooze", vol.Required("device_id"): str})
@websocket_api.async_response
async def ws_unsnooze(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    coord = _coordinator(hass)
    if coord is None:
        _not_loaded(connection, msg)
        return
    coord.tracker.unsnooze(msg["device_id"])
    await coord.async_refresh()
    connection.send_result(msg["id"], {"snoozed": coord.tracker.snoozed_list()})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "homeray/log", vol.Optional("days", default=7): vol.All(vol.Coerce(int), vol.Range(min=1, max=30))}
)
@callback
def ws_log(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Problems that started or ended in the last days, the ones still open and a summary."""
    coord = _coordinator(hass)
    if coord is None:
        _not_loaded(connection, msg)
        return
    days = msg["days"]
    connection.send_result(
        msg["id"],
        {
            "version": 1,
            "now": dt_util.utcnow().isoformat(),
            "entries": coord.tracker.entries(days),
            "open": coord.tracker.open_problems(),
            "summary": summary(coord.tracker, days, lang(hass)),
        },
    )


@callback
def _register_services(hass: HomeAssistant) -> None:
    async def _report(call: ServiceCall) -> ServiceResponse:
        coord = _coordinator(hass)
        if coord is None:
            raise ServiceValidationError("Homeray is not set up", translation_domain=DOMAIN, translation_key="not_loaded")
        return summary(coord.tracker, call.data["days"], lang(hass))

    hass.services.async_register(
        DOMAIN,
        "report",
        _report,
        schema=vol.Schema({vol.Optional("days", default=7): vol.All(vol.Coerce(int), vol.Range(min=1, max=30))}),
        supports_response=SupportsResponse.ONLY,
    )
