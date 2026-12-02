# Homeray integration

**The checks your dashboard cannot do on its own.** A small, free Home Assistant integration that works alongside the [Homeray cards](https://github.com/DarkBeccio/homeray-cards). It reads only Home Assistant's own data: it sends nothing to your devices and nothing to the internet.

[![hacs](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://hacs.xyz)
[![release](https://img.shields.io/github/v/release/DarkBeccio/homeray-integration)](https://github.com/DarkBeccio/homeray-integration/releases)
[![license](https://img.shields.io/github/license/DarkBeccio/homeray-integration)](LICENSE)

🇮🇹 [Leggi in italiano](README.it.md)

## What it adds

| | What it does |
| --- | --- |
| **Silent devices** | Finds devices that still look available but have sent nothing for hours. This is how a battery device usually dies: it keeps its last value (often "80 %") and is never marked unavailable, so the built-in Maintenance dashboard does not see it. |
| **Each device's own rhythm** | Learns from the last 7 days of history how often each device reports. A sensor that talks every few minutes is flagged after a couple of hours; one that reports twice a day is left alone until it really is late. No lists to write, fewer false alarms. |
| **Every battery** | Percentage sensors, binary "low" sensors and low/medium/high sensors, one row per device. A battery sensor that stopped reporting while the rest of the device works is listed too. Phones and home storage batteries are left out, because a low level is normal for them. |
| **Notifications** | Fires an event when a problem starts and when it ends, with a ready-made message in English or Italian. Two blueprints turn them into phone notifications and a weekly report. |
| **Snooze** | Silence one device for an hour, a day, a week or until it is fine again, from the Homeray issues card. It leaves the lists, the sensors and the notifications meanwhile. |
| **Your home network** | Finds your router, switches, access points, powerline adapters and servers among your devices, with the floor and room you gave them in Home Assistant and the Ping sensor that watches them. The Homeray Pro map uses this to draw your network with no configuration. |

### Compared with the built-in Maintenance dashboard

| | Maintenance dashboard | Homeray |
| --- | --- | --- |
| Unavailable devices and low batteries | ✓ | ✓ |
| Devices that died without becoming unavailable | | ✓ |
| Low/medium/high battery sensors | | ✓ |
| Ignore phones and home storage batteries | | ✓ |
| Ignore single devices (label) | | ✓ |
| Thresholds learned per device | | ✓ |
| Snooze a device for a while | | ✓ |
| Notifications when a problem starts and ends | | ✓ |
| Weekly report | | ✓ |
| Sensors to use in automations and notifications | | ✓ |

## Installation

**With HACS (recommended):**

1. HACS → search for **Homeray** (type Integration) → **Download**, then restart Home Assistant.
2. Settings → Devices & services → **Add integration** → **Homeray**.

**Home Assistant 2026.11 or newer (Marketplace):**

1. Settings → **Marketplace** → **Add from link** (top right) → `https://github.com/DarkBeccio/homeray-integration` → Add.
2. Find **Homeray** (type Integration) → **Install**. The setup opens by itself; a restart may be asked after updates.

**If Homeray does not show up in the HACS search** (custom repository):

1. HACS → three dots (top right) → **Custom repositories** → `https://github.com/DarkBeccio/homeray-integration`, type **Integration**.
2. Search for **Homeray** in HACS, **Download**, then restart Home Assistant.
3. Settings → Devices & services → **Add integration** → **Homeray**.

Requires Home Assistant 2026.1 or newer.

## Options

Settings → Devices & services → Homeray → **Configure**.

| Option | Default | What it does |
| --- | --- | --- |
| Silent after (hours) | 24 | How long a device may send nothing before it is listed as silent, when its rhythm is not known |
| Learn how often each device reports | On | Silent after 1.5 × the longest quiet spell of the last 7 days (2 hours to 7 days). Needs the recorder |
| Devices to watch | Battery-powered only | Or all devices with sensors |
| Low battery below (%) | 20 | Threshold for percentage sensors |
| Ignore rechargeable batteries | On | Leaves out phones and devices with a charging or storage sensor |
| Label of devices to ignore | `fuori_monitoraggio` | The same label used by the Homeray issues card |

A restart starts the clock again: Home Assistant does not keep the time of the last report across restarts, so right after a restart nothing can be silent yet. The `ready` attribute tells you when the check is active.

## Sensors

| Entity | State | Attributes |
| --- | --- | --- |
| `sensor.homeray_problems` | Open problems: devices not responding, silent devices, low batteries, stopped integrations (not pending updates, not snoozed devices) | `unavailable`, `silent`, `battery`, `integration`, `snoozed`, `problems` (kind, name) |
| `sensor.homeray_silent_devices` | Number of silent devices | `devices` (name, device_id, hours), `silent_after_hours`, `ready` |
| `sensor.homeray_low_batteries` | Number of low batteries | `batteries` (name, entity_id, kind, level) |

## Notifications

**Phone notifications** (needs the Companion app): a message when a device stops responding, goes silent, has a low battery or an integration stops, and optionally when it is fixed ("Lamp is responding again (after 25 min)").

[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDarkBeccio%2Fhomeray-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhomeray%2Fproblem_notification.yaml)

**Weekly report**: once a week, what happened ("Homeray, last 7 days: 3 outages, 1 low battery. Most problems: Garden plug (2). Longest: Garden plug, 4 h.").

[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDarkBeccio%2Fhomeray-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhomeray%2Fweekly_report.yaml)

To build your own automations:

| | Data |
| --- | --- |
| Event `homeray_problem` | `kind` (`unavailable`, `silent`, `battery`, `integration`), `device_id` or `entry_id`, `name`, `area`, `title`, `message` |
| Event `homeray_resolved` | The same, plus `duration` in seconds |
| Action `homeray.report` | Returns the summary of the last `days` (default 7): counts by kind, devices with most problems, longest outage, open problems and `message` |

Problems that are already open when Home Assistant starts do not send a notification again. Snoozed devices send nothing.

## Network map

For devices Homeray does not recognise, or to correct it, add a label to the device: `homeray_router`, `homeray_switch`, `homeray_ap`, `homeray_powerline`, `homeray_powerline_wifi`, `homeray_server` or `homeray_alarm`. `homeray_hide` leaves a device out. Floors and rooms come from Home Assistant (Settings → Areas, labels & zones).

Recognised today: FRITZ!, UniFi, TP-Link Omada, devolo, ASUS, Netgear, MikroTik, OpenWrt, Keenetic, Huawei LTE, Vodafone Station, Freebox, SFR Box, UPnP routers, Synology, QNAP, TrueNAS, Proxmox and the Home Assistant host.

## For card developers

WebSocket commands, for administrators only: `homeray/status` (silent devices, batteries, unavailable devices, stopped integrations, snoozes, options), `homeray/network` (floors and network devices), `homeray/log` (problems of the last `days`, open problems, summary), `homeray/snooze` (`device_id`, optional `hours`; without hours until the device is fine again) and `homeray/unsnooze` (`device_id`). Homeray is meant for whoever runs the smart home; other users get an `unauthorized` error.

## Support

Bugs and ideas: [GitHub issues](https://github.com/DarkBeccio/homeray-integration/issues) or support@homeray.app. If Homeray helps you, you can [buy me a coffee](https://paypal.me/AndreaGuarducci1992).

MIT License © 2026 DarkBeccio
