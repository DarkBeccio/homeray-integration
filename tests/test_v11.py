"""Version 1.1: learned rhythm, snoozes, unavailable devices, events, log and report."""

from datetime import timedelta

from homeassistant import config_entries
from homeassistant.core import CoreState
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import async_capture_events, async_fire_time_changed

from custom_components.homeray.analysis import (
    integration_issues,
    rhythm_hours,
    silent_devices,
    unavailable_devices,
)
from custom_components.homeray.const import DEFAULTS, DOMAIN

from .helpers import device, entity, entry

OPTS = dict(DEFAULTS)
H = 3600.0


def test_rhythm_hours():
    now = 1_000_000.0
    # a report every hour for two days: threshold = 1.5 h -> raised to the 2 h minimum
    pts = [(now - i * H, True) for i in range(48)]
    assert rhythm_hours(pts, now) == 2.0
    # one 11 h gap (29 h -> 40 h ago): 16.5 h
    pts = [(now - i * H, True) for i in range(30)] + [(now - 40 * H, True), (now - 41 * H, True)]
    assert rhythm_hours(pts, now) == 16.5
    # an outage is not a quiet spell
    pts = [(now - i * H, True) for i in range(30)] + [(now - 31 * H, False), (now - 80 * H, True)]
    assert rhythm_hours(pts, now) == 2.0
    # too little history
    assert rhythm_hours([(now - i * H, True) for i in range(4)], now) is None
    assert rhythm_hours([(now - i * 60, True) for i in range(50)], now) is None
    # capped at 7 days
    assert rhythm_hours([(now - i * 200 * H, True) for i in range(7)], now) == 168.0


async def test_learned_threshold_per_device(hass, freezer):
    cfg = entry(hass, "zha")
    fast = device(hass, cfg, "Fast")
    entity(hass, cfg, fast, "sensor", "b1", "80", device_class="battery")
    slow = device(hass, cfg, "Slow")
    entity(hass, cfg, slow, "sensor", "b2", "80", device_class="battery")
    freezer.tick(timedelta(hours=5))
    learned = {fast.id: 3.0, slow.id: 48.0}
    r = silent_devices(hass, OPTS, learned=learned)
    assert [x["name"] for x in r["devices"]] == ["Fast"]
    assert r["devices"][0]["learned"] is True and r["devices"][0]["limit_hours"] == 3.0
    freezer.tick(timedelta(hours=20))  # 25 h: past the fixed 24 h, still under the learned 48 h
    names = {x["name"] for x in silent_devices(hass, OPTS, learned=learned)["devices"]}
    assert names == {"Fast"}
    assert {x["name"] for x in silent_devices(hass, OPTS)["devices"]} == {"Fast", "Slow"}


async def test_unavailable_devices_grace_and_standby(hass, freezer):
    cfg = entry(hass, "demo")
    lamp = device(hass, cfg, "Lamp")
    entity(hass, cfg, lamp, "light", "l", "unavailable")
    tv = device(hass, cfg, "TV")
    entity(hass, cfg, tv, "media_player", "tv", "unavailable")
    half = device(hass, cfg, "Half")
    entity(hass, cfg, half, "sensor", "a", "unavailable")
    entity(hass, cfg, half, "sensor", "b", "3")
    assert unavailable_devices(hass, OPTS) == []  # grace period
    freezer.tick(timedelta(minutes=6))
    rows = {r["name"]: r["standby"] for r in unavailable_devices(hass, OPTS)}
    assert rows == {"Lamp": False, "TV": True}


async def test_integration_issues(hass):
    ok = entry(hass, "demo")
    bad = entry(hass, "broken")
    bad.mock_state(hass, config_entries.ConfigEntryState.SETUP_RETRY)
    nl = entry(hass, "later")
    assert ok.state is config_entries.ConfigEntryState.NOT_LOADED
    got = {i["domain"] for i in integration_issues(hass, running=False)}
    assert got == {"broken"}
    got = {i["domain"] for i in integration_issues(hass, running=True)}
    assert got == {"broken", "demo", "later"} and nl


async def _setup(hass):
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    return r["result"]


async def test_snooze_events_log_and_report(hass, hass_ws_client, freezer):
    hass.set_state(CoreState.running)
    cfg = entry(hass, "demo")
    cfg.mock_state(hass, config_entries.ConfigEntryState.LOADED)
    lamp = device(hass, cfg, "Lamp")
    lamp_e = entity(hass, cfg, lamp, "light", "l", "on")
    remote = device(hass, cfg, "Remote")
    entity(hass, cfg, remote, "sensor", "p", "5", device_class="battery")
    problems = async_capture_events(hass, "homeray_problem")
    resolved = async_capture_events(hass, "homeray_resolved")
    await _setup(hass)
    sensor = hass.states.get("sensor.homeray_problems")
    assert sensor.state == "1" and sensor.attributes["battery"] == 1
    assert problems == []  # problems already open at start are the baseline, not news

    # the lamp goes down: one event after the grace period
    hass.states.async_set(lamp_e, "unavailable")
    freezer.tick(timedelta(minutes=6))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert [e.data["kind"] for e in problems] == ["unavailable"]
    assert problems[0].data["message"] == "Lamp is not responding"
    assert hass.states.get("sensor.homeray_problems").state == "2"

    ws = await hass_ws_client(hass)
    # snooze the remote for 2 hours: out of the lists, the sensor and the events
    await ws.send_json({"id": 1, "type": "homeray/snooze", "device_id": remote.id, "hours": 2})
    msg = await ws.receive_json()
    assert msg["success"] and msg["result"]["snoozed"][0]["until"]
    await ws.send_json({"id": 2, "type": "homeray/status"})
    msg = await ws.receive_json()
    assert msg["result"]["batteries"] == [] and msg["result"]["snoozed"][0]["name"] == "Remote"
    assert [u["name"] for u in msg["result"]["unavailable"]] == ["Lamp"]
    assert hass.states.get("sensor.homeray_problems").state == "1"
    assert resolved == []  # snoozed is not "fixed": no event

    # the lamp is snoozed until fixed and comes back: the snooze goes away by itself
    await ws.send_json({"id": 3, "type": "homeray/snooze", "device_id": lamp.id})
    msg = await ws.receive_json()
    assert any(s["until"] is None for s in msg["result"]["snoozed"])
    hass.states.async_set(lamp_e, "on")
    freezer.tick(timedelta(minutes=11))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    await ws.send_json({"id": 4, "type": "homeray/status"})
    msg = await ws.receive_json()
    assert [s["name"] for s in msg["result"]["snoozed"]] == ["Remote"]

    # two hours later the remote's snooze has run out
    freezer.tick(timedelta(hours=2))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.homeray_problems").state == "1"

    await ws.send_json({"id": 5, "type": "homeray/unsnooze", "device_id": "nope"})
    assert (await ws.receive_json())["success"]
    await ws.send_json({"id": 6, "type": "homeray/snooze", "device_id": "nope"})
    assert (await ws.receive_json())["error"]["code"] == "not_found"

    await ws.send_json({"id": 7, "type": "homeray/log", "days": 7})
    msg = await ws.receive_json()
    log = msg["result"]
    assert [(x["event"], x["kind"]) for x in log["entries"]][:2] == [("problem", "unavailable"), ("problem", "battery")]
    assert log["summary"]["by_kind"]["unavailable"] == 1

    rep = await hass.services.async_call(DOMAIN, "report", {"days": 7}, blocking=True, return_response=True)
    assert rep["message"].startswith("Homeray, last 7 days:")
    assert rep["open"]


async def test_new_ws_commands_require_admin(hass, hass_ws_client, hass_read_only_access_token):
    await _setup(hass)
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    for i, cmd in enumerate(({"type": "homeray/snooze", "device_id": "x"}, {"type": "homeray/unsnooze", "device_id": "x"}, {"type": "homeray/log"}), 1):
        await ws.send_json({"id": i, **cmd})
        msg = await ws.receive_json()
        assert msg["error"]["code"] == "unauthorized"


async def test_italian_messages(hass, freezer):
    hass.config.language = "it"
    hass.set_state(CoreState.running)
    cfg = entry(hass, "demo")
    cfg.mock_state(hass, config_entries.ConfigEntryState.LOADED)
    lamp = device(hass, cfg, "Lampada")
    lamp_e = entity(hass, cfg, lamp, "light", "l", "on")
    problems = async_capture_events(hass, "homeray_problem")
    resolved = async_capture_events(hass, "homeray_resolved")
    await _setup(hass)
    hass.states.async_set(lamp_e, "unavailable")
    freezer.tick(timedelta(minutes=6))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    hass.states.async_set(lamp_e, "on")
    freezer.tick(timedelta(minutes=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert problems[0].data["message"] == "Lampada non risponde"
    assert resolved[0].data["message"] == "Lampada risponde di nuovo (dopo 5 min)"
