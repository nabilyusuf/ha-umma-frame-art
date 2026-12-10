# Light Dashboard — hosted on Home Assistant

URL: **http://192.168.1.12:8099/**

The lightweight page now runs on the existing Home Assistant ThinkPad, inside the `light_dashboard` custom integration. It uses the existing HA REST API and the user's HA permissions. It is separate from Lovelace so iOS 12 does not have to load the modern HA frontend. Nothing runs on the NUC. No cloud service, external hosting, additional hardware or package dependency is required.

Information tiles and device states are available read-only to the household LAN. Controls require an authenticated dashboard session. Read-only data comes directly from HA’s existing in-memory states; the daily forecast uses the existing weather integration.

## Using it on the iPad Mini 2

1. On a modern desktop open the dashboard URL, select **Sign in**, and complete Home Assistant sign-in. Passwords go only to Home Assistant. The dashboard keeps the resulting HA tokens only in server memory.
2. On that signed-in desktop choose **Pair iPad** to generate a case-sensitive code. On the iPad open the same URL, choose **Pair iPad**, and enter the code. It is single-use and expires after five minutes. Five failed attempts per IP block pairing for five minutes.
3. Use Safari **Share → Add to Home Screen**. Open the saved icon. If standalone Safari uses a separate cookie store, pair once more there.
4. Set Auto-Lock to Never and adjust brightness if you want an always-on display. The page cannot change iPad sleep settings.

Pairing grants the same dashboard access as the signed-in HA account. All vehicle unlocking and charging-port actions require explicit confirmation; AC On selects cooling while retaining the existing target temperature. The port button opens a closed port, or unlocks the cable when the port is open and the cable reports locked. Unsupported, unavailable or stale controls are disabled.

Sessions last up to 30 days. HA restarts clear in-memory sessions and require desktop sign-in and iPad pairing again. Network outages recover automatically without a reload or repeated commands. Sign out revokes the shared identity used by browsers paired from that desktop session. Obsolete HA grants after a restart may be removed from the user's profile security page.

Access is local HTTP, consistent with the existing HA installation. Authentication, one-use confirmations and CSRF/origin checks are present, but HTTP is not encrypted. Keep this URL on the trusted household LAN; do not port-forward it or create a tunnel. No public exposure was configured.

## Installed files and maintenance

- `/config/custom_components/light_dashboard/`: integration wrapper, server, frontend and `config.json`.
- `/config/configuration.yaml`: one new top-level `light_dashboard:` entry.
- Full pre-install backup: **Before Light Dashboard on HA 2026-12-06**, slug **d4a0c943**.
- Exact pre-edit YAML copy: `/config/light-dashboard-backup-2026-12-06/configuration.yaml`.
- Existing Lovelace dashboards and integration/entity configuration were preserved.

The integration starts with Home Assistant and shuts its server down cleanly when HA stops. If its port is occupied, it logs a setup failure without stopping HA. Listen address is `192.168.1.12`, port `8099`; change `bind` and `base_url` together in the component's `config.json` if the HA address changes. The URL intentionally uses the same HA address as the existing authenticated desktop session.

To install from these local sources, run `python3 light-dashboard/package_ha.py`, extract `light-dashboard-ha.tar.gz` to `/config/custom_components/`, append `light_dashboard:` if absent, run `ha core check`, then restart HA. Back up first. Never add HA tokens to any source or configuration file.

For later code changes, replace only this component's files, validate with `ha core check`, then restart HA. A restart signs paired browsers out. Keep the local source copy in this project up to date.

Rollback: remove only the new `light_dashboard:` YAML entry, run `ha core check` and restart HA. Then archive or remove `/config/custom_components/light_dashboard/`. Revoke the dashboard's HA grants in the user profile. Do not restore the whole YAML backup over later unrelated changes; the backup is available for comparison.

## Data sources

| Tile/control | Existing entity |
| --- | --- |
| Weather and daily forecast | `weather.home` |
| Actual household load, kW | `sensor.powerwall_192_168_1_40_load_power` |
| Model Y doors | `lock.back_yard_model_y_lock` |
| Charge-port door | `cover.back_yard_model_y_charge_port_door` |
| Charge cable lock | `lock.back_yard_model_y_charge_cable_lock` |
| Main Advantage Air AC | `climate.ac` |

Readings come from HA's existing state cache, never from last-known display helpers. Household power is the Powerwall **Load power** sensor, not grid import or battery discharge. The dashboard reads at 15-second intervals with a 10-second server cache; daily forecasts refresh every 30 minutes. It does not wake vehicles or change integration polling.

Freshness limits use HA last_reported, falling back to last_updated: home load/AC three minutes, vehicles twenty minutes, weather two hours. Stale data is labelled and controls disabled. A sleeping car may need its normal integration update before controls become available. Commands are pending until a new HA report confirms the target state; timeout means unconfirmed, not success. Delivery failures are never automatically retried.

## UMMA timetable and fallback

Official board: https://www.umma.org.au/prayer-times

- Annual Athan feed: https://www.umma.org.au/assets/data/prayer-times-1448.json (six-hour refresh).
- Centre-set Iqamah feed: https://www.umma.org.au/assets/data/iqamah.json (hourly refresh).
- Current annual coverage ends **9 July 2027**. When UMMA replaces it, update `timetable_url` and restart HA. A missing date is unavailable; no astronomical calculation is substituted.
- Iqamah precedence: dated mosque rules, fixed mosque times, then published offsets from Athan. Friday Dhuhr uses Jumuah session 1 and both sessions are noted below the table. All displayed times use Melbourne local time and 24-hour notation.
- Feed fetches run in background threads. Failures retain available cached rows with a STALE warning; missing rows show unavailable. The next highlight refers to the next Athan, including tomorrow's Fajr after Isha.

For manual fallback, copy the component's `manual-prayers.example.json` to `manual-prayers.json`. Replace `YYYY-MM-DD` and every example time with the official UMMA notice for the exact date, and record its reference in `source`. Matching manual days override all five rows and are labelled Manual. Unlisted dates use the feeds. Validate with `python3 -m json.tool manual-prayers.json`. The file is reread each refresh; no restart is needed for manual entries.

## Verification

28 automated tests passed, with all device commands mocked. They cover timetable rules, Friday/DST/rollover, missing dates, stale states, action support, unauthenticated denial, CSRF/origin enforcement, one-use confirmations, pairing limits, OAuth token isolation, mocked command results, feed recovery and HA lifecycle startup/shutdown/failure handling, and isolation of public read-only data from control access.

The frontend passes ES5 syntax parsing and uses XMLHttpRequest, Flexbox and system fonts. No modern HA frontend, fetch, Promise, module scripts, service worker or frontend framework is needed on the iPad. Browser layouts were checked at 1024×768 landscape, 768×1024 portrait and a reduced landscape viewport. This is not a test on an actual iOS 12 device.

HA's configuration check passed before deployment. Desktop HA sign-in and one-time pairing into a separate browser session were verified on 6 December. Signed-in layouts have no page overflow at 1024×768 and 768×1024. The vehicle unlock confirmation was opened and cancelled; no physical command was sent. The Model Y door mapping is correct and its unlock action becomes available when signed in with a fresh locked state.

At the final check, the charge port reported open and the cable already unlocked, so no charge-port command was offered. AC was stale in both the native HA read-only cache and the authenticated dashboard, so its control stayed disabled under the three-minute freshness policy. Actual iOS 12 hardware, Safari Add to Home Screen, and physical command delivery remain untested. Run the iPad pairing step on the actual device to complete acceptance.

Run local tests: `python3 -m unittest discover -s light-dashboard/tests -v`.


## Lock timestamp correction — 6 December 2026

Version 1.0.1 explicitly reads HA State.last_reported. HA state JSON omits this timestamp, so the original code fell back to last_updated and incorrectly expired unchanged lock values. Authenticated REST responses are enriched only for already-visible entities whose state and last_updated match the native HA state; permissions are not expanded. Vehicle freshness is now 20 minutes, allowing margin around the integration’s normal ten-minute polling. Actual unavailable/unknown states and genuinely old reports remain blocked. Home load and weather freshness limits are unchanged. The same timestamp correction applies to AC. A backup of 1.0.0 is at /config/light-dashboard-backup-2026-12-06/component-before-report-time-fix. No physical unlock was tested.
