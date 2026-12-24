# Changelog

## Unreleased

- Add the Cavius icon and logo, shown by Home Assistant 2026.3 and later.
- Recognize `MAINSSMOKECAVIUS` (mains powered) as a smoke detector, using the existing smoke alarm and diagnostic handling.
- Report **Signal loss** from the explicit cloud warning, so it no longer stays unknown until an event arrives.
- Add **Warning** and **Signal strength** diagnostic sensors.
- Add **Health problem**, **Unacknowledged alarms**, **Last tested** and **Last hushed alarm** to hubs, and test details to Smart Remotes.
- Translate entity names and states, and add icons. Entity IDs and unique IDs are unchanged.
- Add a **Reconfigure** option to change the account password without removing the integration.
- Allow deleting devices that the cloud no longer reports.
- **Last WebSocket message** is disabled by default on new installations because it changes on every message.
- Show an unknown rather than unavailable **Last cloud update** when an online hub omits the timestamp.

## 0.1.1

- Recognize `SMOKECAVIUS_BLACK` as a smoke detector, using the existing smoke alarm and diagnostic handling.
- Warn in the Home Assistant log about unsupported device models, with a count at first discovery and privacy-filtered model identifiers. Repeated polling does not repeat warnings; unsupported models remain excluded.

## 0.1.0

- Previous integration version.
