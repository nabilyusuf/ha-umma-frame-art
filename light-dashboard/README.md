# Light Dashboard — iPad Mini 2 / iOS 12

A lightweight household dashboard hosted by Home Assistant. The existing installation was confirmed loading on the iPad on 10 December 2026 at **http://192.168.1.12:8099/**. This directory contains the saved working version 1.0.1, including the freshness correction for unchanged device reports.

## What runs it

| Component | Required? | Purpose |
| --- | --- | --- |
| Home Assistant and its existing Python runtime | Yes | Hosts the `light_dashboard` custom integration and supplies device states/services |
| Python standard-library `ThreadingHTTPServer` | Included | Serves HTML, CSS, JavaScript, login/pairing and dashboard data on port 8099 |
| UMMA public JSON feeds | For prayer times | Annual timetable and iqamah rules fetched directly by this server |
| Existing weather, Powerwall, Tesla and Advantage Air integrations | For their corresponding tiles/controls | Reuse existing entities; no separate polling or vehicle wake at startup |
| Safari on the iPad | Yes | Loads the ES5 frontend without the modern HA UI |
| Modern browser | For initial control sign-in | Completes HA authentication, then creates a one-time iPad pairing code |
| nginx, Apache, Gunicorn, Node.js, Docker, separate add-on/server, NUC, systemd service | **No** | None is used by the current HA-hosted deployment |

Python dependencies: standard library only. HA supplies its own integration/lifecycle and configuration libraries. No additional `pip install`, npm build, package registry, cloud hosting or API subscription is needed. The frontend uses plain ES5 JavaScript, XMLHttpRequest, Flexbox, system fonts and bundled icons.

The previous NUC service on `192.168.1.3:8099` is retired. Do not recreate that service or use that older address for this installation.

## Files to keep

- `server.py`: HTTP server, UMMA feed parsing, read-only data, OAuth sign-in, pairing and allowlisted controls.
- `static/`: complete HTML/CSS/JavaScript and icons; there is no build step.
- `ha-component/__init__.py`: HA startup/shutdown wrapper and native state/forecast adapters.
- `ha-component/manifest.json`: custom integration metadata.
- `config.json`: working network addresses, feed URLs and entity mappings; contains no credentials. Adapt for a new host/network.
- `manual-prayers.example.json`: optional manual timetable fallback template.
- `package_ha.py`: builds the installable component archive from this folder.
- `tests/`: 28 offline/mocked tests.
- [DEPLOYMENT.md](DEPLOYMENT.md): detailed operating rules, freshness limits, security, maintenance and historical installation evidence. Its old backup paths refer to the existing laptop, not files bundled here.

## Clean install / disaster recovery

A full encrypted HA backup stored outside the HA laptop remains the best whole-system recovery. This repository restores the dashboard code; it does not recreate the rest of HA, credentials or device integrations.

1. Install/restore Home Assistant. The working deployment uses HA OS on a ThinkPad, with Terminal & SSH available for file installation. Set HA's timezone to **Australia/Melbourne**. Give HA a stable LAN address/reservation.
2. Restore/configure the device integrations and check the entity IDs below. If their IDs differ, edit `config.json`. Missing integrations disable their tiles/controls; the dashboard can still serve its prayer data.
3. Download this repository (**Code → Download ZIP**) and extract it on a computer with Python 3. In `light-dashboard/config.json`, set:
   - `bind`: HA's LAN address (currently `192.168.1.12`; it must exist on the HA host).
   - `port`: an unused local TCP port (currently `8099`).
   - `base_url`: the dashboard's complete LAN address, without trailing slash, e.g. `http://192.168.1.12:8099`.
   - `ha_url`: the HA address, without trailing slash, e.g. `http://192.168.1.12`.
   - `entities`: the IDs actually present in HA. Keep `bind` and `base_url` consistent.
4. From the repository root run:

```sh
python3 light-dashboard/package_ha.py
```

This creates `light-dashboard/light-dashboard-ha.tar.gz` and prints its SHA-256. Copy that archive to HA (for example `/config/light-dashboard-ha.tar.gz`). On HA, extract it:

```sh
mkdir -p /config/custom_components
tar -xzf /config/light-dashboard-ha.tar.gz -C /config/custom_components
```

The resulting folder must be `/config/custom_components/light_dashboard/` containing `__init__.py`, `manifest.json`, `server.py`, `config.json` and `static/`. There is no extra nested `ha-component` directory in the installed package.

5. Merge one top-level entry into `/config/configuration.yaml`:

```yaml
light_dashboard:
```

Do not duplicate it if restoring an existing configuration. Run `ha core check` (or HA's Check configuration UI). Restart HA only after the check succeeds. The integration starts the HTTP server automatically; no nginx/service/container commands are required.

6. On a computer on the trusted household LAN, open **http://HA-LAN-IP:8099/**. Confirm prayer times and public readouts load. On a modern browser select **Sign in**, authenticate directly with HA, then select **Pair iPad** to generate a one-use, five-minute code. Enter it through **Pair iPad** on the iPad. This avoids trying to load modern HA authentication on iOS 12.
7. On the iPad open the exact **http** address in Safari. Use **Share → Add to Home Screen** to create a new shortcut. Pair again from the Home Screen icon if Safari uses a separate cookie store. Replace shortcuts pointing at the retired NUC address.

## Current entity mappings

| Tile/control | Entity |
| --- | --- |
| Weather + daily forecast | `weather.home` |
| Actual household load | `sensor.powerwall_192_168_1_40_load_power` |
| Model Y doors | `lock.back_yard_model_y_lock` |
| Charge-port door | `cover.back_yard_model_y_charge_port_door` |
| Charge cable | `lock.back_yard_model_y_charge_cable_lock` |
| Air conditioning | `climate.ac` |

Integration names/entities can differ after reinstallation. Tesla credentials, Powerwall pairing, Advantage Air setup and weather-provider setup are not in the archive; restore them through their integrations. The dashboard has no separate Tesla or AGL account connection. `ac_on_mode` is `cool` in the saved configuration; review that choice before using controls in another installation.

## UMMA data is independent

This dashboard fetches its own published timetable/iqamah JSON and does not require the standalone `umma/` sensor package or the Frame TV integration. You may install those separately, but neither is a dependency here. See `config.json` for the two feed URLs and [DEPLOYMENT.md](DEPLOYMENT.md) for parsing/iqamah precedence. The annual URL must be replaced when UMMA publishes the next calendar; the saved calendar's coverage ends 9 July 2027. Missing dates are not calculated or invented.

## Restarts, backups and troubleshooting

- **After every HA restart**, sign in from a modern browser and pair the iPad again to restore controls. HA tokens and dashboard sessions stay only in server memory; they are deliberately absent from Git and archives.
- Back up `/config/custom_components/light_dashboard/`, the `light_dashboard:` YAML entry and any private `manual-prayers.json` you add. For full recovery also retain the complete encrypted HA backup and its recovery key off-device.
- **Page cannot load:** type `http://HA-LAN-IP:8099/` directly in Safari; check iPad Wi-Fi is on a network allowed to reach HA, HA's address matches `bind`, port 8099 is free, and the integration loaded. Review HA logs for “Light Dashboard” or “light_dashboard”.
- **Page loads but controls are disabled:** sign in/pair again; also check entity availability/freshness. Stale or unsupported actions remain disabled by design.
- **Incorrect readings after reinstall:** verify the entity IDs in `config.json`; it reads actual HA states, not display helpers. Rebuild/reinstall or edit installed config and restart after checking configuration.
- **Prayer feed stops updating:** verify the published annual URL/schema/coverage. Use the manual example only with confirmed official dates/times.
- Existing HA authentication and dashboard access rules remain in force. This is a local HTTP service: keep it on the trusted LAN, with no port-forward or public tunnel. It exposes read-only household data to that LAN; controls require sign-in and explicit confirmations for sensitive actions.
- For rollback, remove only the `light_dashboard:` entry and restart after configuration validation. Do not restore an old whole YAML file over newer unrelated settings.

## Validation

```sh
python3 -m unittest discover -s light-dashboard/tests -v
```

All 28 tests pass with actual device commands mocked. The HTTP security tests open only a temporary loopback server. The live dashboard and its current URL were confirmed in this session, and the user confirmed loading on the iPad. A fresh-machine disaster recovery has not been end-to-end tested.
