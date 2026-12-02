"""Constants for the Homeray integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "homeray"

CONF_SILENT_HOURS = "silent_hours"
CONF_SILENT_SCOPE = "silent_scope"
CONF_BATTERY = "battery_threshold"
CONF_EXCLUDE_LABEL = "exclude_label"
CONF_IGNORE_RECHARGEABLE = "ignore_rechargeable"
CONF_LEARN = "learn_rhythm"

SCOPE_BATTERY = "battery"
SCOPE_ALL = "all"

DEFAULTS = {
    CONF_SILENT_HOURS: 24,
    CONF_SILENT_SCOPE: SCOPE_BATTERY,
    CONF_BATTERY: 20,
    CONF_EXCLUDE_LABEL: "fuori_monitoraggio",
    CONF_IGNORE_RECHARGEABLE: True,
    CONF_LEARN: True,
}

UPDATE_INTERVAL = timedelta(minutes=5)

# Learned rhythm: how often each device usually reports, read from the recorder.
LEARN_DAYS = 7
LEARN_EVERY = timedelta(hours=6)
LEARN_FACTOR = 1.5  # silent after 1.5 x the longest quiet spell seen in the window
LEARN_MIN_H = 2.0
LEARN_MAX_H = 168.0
LEARN_MIN_POINTS = 6
LEARN_MIN_SPAN_H = 24.0

# A device that has just gone unavailable is left out for a few minutes (same as the card).
GRACE = timedelta(minutes=5)
STANDBY_DOMAINS = ("media_player",)
# Integration states that mean "stopped" (not_loaded only counts once Home Assistant is running).
INTEGRATION_BAD = ("setup_error", "setup_retry", "migration_error", "failed_unload", "not_loaded")

# Snoozes, problem log and events.
STORE_VERSION = 1
SNOOZE_STORE = "homeray.snooze"
LOG_STORE = "homeray.log"
LOG_DAYS = 30
LOG_MAX = 3000
SNOOZE_MIN_AGE = timedelta(minutes=10)  # "until fixed" is never cleared sooner than this
EVENT_PROBLEM = "homeray_problem"
EVENT_RESOLVED = "homeray_resolved"
KINDS = ("unavailable", "silent", "battery", "integration")

# Labels that place or hide a device on the network map.
LABEL_TYPES = {
    "homeray_router": "router",
    "homeray_switch": "switch",
    "homeray_ap": "ap",
    "homeray_powerline": "plc",
    "homeray_powerline_wifi": "plcwifi",
    "homeray_server": "server",
    "homeray_alarm": "alarm",
}
LABEL_HIDE = "homeray_hide"

# Lists in sensor attributes are capped so the state machine stays small.
ATTR_LIMIT = 50
