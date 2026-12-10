# UMMA prayer data, sensors and optional Frame artwork

Independently installable parts:

| Part | Install | Needs a Samsung TV? |
| --- | --- | --- |
| **UMMA data and entities** | [Standalone UMMA package](umma/README.md) | **No** |
| **Frame artwork** | [Optional Frame restore guide](docs/FRAME-RESTORE.md) | Yes; consumes UMMA data |
| **Old iPad dashboard** | [Light Dashboard restore guide](light-dashboard/README.md) | **No**; independent HA-hosted service |

Start with [umma/README.md](umma/README.md) if you only want prayer times in Home Assistant. Copy **one package file**; no custom integration, HACS, weather service or television is required. It fetches UMMA's published JSON and creates 16 entities: two source feeds, 12 individual prayer/congregation sensors and two next-prayer sensors. The [entity register](umma/ENTITIES.md) explains every one.

The optional `custom_components/frame_energy` integration paints the next adhan and daily weather on Samsung The Frame. It is based on upstream Frame Energy Art 1.4.2; our custom renderer and SamsungTV Smart uploader were verified in the home installation on 10 December 2026. Full upstream code, fonts, backgrounds and notices remain included. [Original upstream README](docs/UPSTREAM-README.md).

## Move overlays without editing code

The optional [Frame Layout editor](docs/LAYOUT-EDITOR.md) saves a separate layout for each picture: drag overlays, adjust size/colour, preview the actual JPEG, and save for automatic refreshes.

## Recovery

Download this repository with **Code → Download ZIP**. Install only the part you need using its guide. Keep an encrypted full Home Assistant backup off the HA machine too: this repository contains code and example configuration, not your credentials, pairing tokens, complete HA settings or all dashboards.

Do not install the upstream Frame integration over this fork: both use the same `frame_energy` domain and an upstream reinstall would overwrite the customisation. Do not add duplicate UMMA sensors if restoring an HA backup that already has them.

## Validation

All 59 offline tests pass, including the inherited renderer/TV checks, layout validation, admin access, save failure handling, per-picture separation and exact preview. Standalone template checks cover daily values, dated/fixed/offset iqamah, Friday sessions, next adhan, next congregation, midnight rollover and unavailable feeds. YAML and Jinja are checked without a TV integration. A clean HA instance restore has not been end-to-end tested; run HA's configuration check before restarting after installation.

The existing 12 template sensors are preserved from the saved working export. The next adhan/next salah **entities** are new packaging additions: previously next-salah logic lived in the dashboard card, and next-adhan logic in the Frame renderer. They are not claimed to be pre-existing live entities.

Layout editor 1.5.0 was installed and checked in HA on 10 December 2026: configuration validation, drag positioning, exact preview, save/reload persistence, a second picture with independent coordinates, and TV-confirmed upload. Original painting remains active.
