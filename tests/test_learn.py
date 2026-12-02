"""Learning device rhythms from the recorder (needs the recorder before Home Assistant starts)."""

from datetime import timedelta

import pytest
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.homeray.const import DEFAULTS
from custom_components.homeray.learn import async_learn

from .helpers import device, entity, entry


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    yield


async def test_learn_from_recorder(hass, freezer):
    cfg = entry(hass, "zha")
    quiet = device(hass, cfg, "Door")
    q = entity(hass, cfg, quiet, "sensor", "bat", "80", device_class="battery")
    chatty = device(hass, cfg, "Remote")
    c = entity(hass, cfg, chatty, "sensor", "bat2", "50", device_class="battery")
    for i in range(30):
        freezer.tick(timedelta(hours=1))
        hass.states.async_set(c, str(50 - (i % 3)), {"device_class": "battery"})
        if i % 6 == 0:
            hass.states.async_set(q, str(80 - (i % 4)), {"device_class": "battery"})
        await hass.async_block_till_done()
    await async_wait_recording_done(hass)
    learned = await async_learn(hass, dict(DEFAULTS))
    assert learned[chatty.id] == 3.0  # the first set repeats the value: one 2 h gap
    assert learned.get(quiet.id) is None  # 5 reports: not enough to learn


async def test_learn_off(hass):
    assert await async_learn(hass, {**DEFAULTS, "silent_scope": "battery"}) == {}
