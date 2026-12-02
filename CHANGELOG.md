# Changelog

## 1.1.0 - 2026-12-XX

- Learned rhythm: from the last 7 days of history, each device gets its own silence threshold (1.5 × its longest quiet spell, from 2 hours to 7 days). New option, on by default; devices without enough history keep the fixed hours.
- Snooze: `homeray/snooze` and `homeray/unsnooze` hide a device for some hours or until it is fine again. Used by the Homeray issues card 1.3.0.
- New `sensor.homeray_problems`: devices not responding, silent devices, low batteries and stopped integrations in one number.
- Events `homeray_problem` and `homeray_resolved` with a ready-made message (English or Italian), and two blueprints: phone notifications and a weekly report.
- Problem log of the last 30 days (`homeray/log`) and the `homeray.report` action.
- `homeray/status` also lists unavailable devices, stopped integrations and snoozes.

## 1.0.2 - 2026-11-09

- The WebSocket commands `homeray/status` and `homeray/network` now answer only administrators: they return device names, areas and network addresses, which guest or kiosk accounts should not read. The Homeray cards keep working for other users without the integration's extra panels.

## 1.0.1 - 2026-11-09

- Homeray icon inside the integration (`brand/` folder), shown by Home Assistant 2026.3 and newer.

## 1.0.0 - 2026-11-09

- First release: silent devices, every battery, home network discovery for the Homeray Pro map, two sensors, options in English and Italian.
- Install from the Marketplace of Home Assistant 2026.11 or from HACS as a custom repository.
