# UMMA Frame Art

Personal recovery fork of [Frame Energy Art](https://github.com/ediplomat/Home-Assistant-Frame-Energy-Art), based on upstream 1.4.2. Preserves the UMMA prayer and daily-weather customisation successfully uploaded to a Samsung Frame on 10 December 2026.

Creates a 1920 × 1080 JPEG with the next published UMMA adhan, date, update time and up to six days of weather. Uses SamsungTV Smart and Art Mode to upload only while the TV is in Art Mode. It does not interrupt normal viewing. Updates follow the interval configured in the integration (15 minutes in the working installation).

## Restore after an HA failure

The preferred recovery is a full Home Assistant backup stored outside the HA laptop. This repository restores this custom integration, not HA accounts, all integrations, credentials or the rest of the household configuration.

1. Restore/install Home Assistant. Set its timezone to `Australia/Melbourne`.
2. Install [SamsungTV Smart and Art Mode](https://github.com/TheFab21/ha-samsungtv-smart). The working installation used version 9.9.1. Pair while the TV is showing its normal Home/apps screen. Accept the request and keep that device Allowed. This fork expects `media_player.samsung_frame_art` and `switch.samsung_frame_art_art_mode`; rename restored entities to those IDs or adjust the two IDs in `custom_components/frame_energy/__init__.py`.
3. Download this repository using **Code → Download ZIP**. Copy the entire `custom_components/frame_energy` folder into HA's `/config/custom_components/frame_energy`, including the bundled fonts and backgrounds. Alternatively add this fork as a custom integration repository in HACS if using HACS. Do not install the upstream repository alongside this fork: both use the `frame_energy` domain.
4. Prefer the standalone [UMMA package](../umma/README.md) to restore all prayer entities. The older minimal REST-only alternative is in `examples/umma-rest.yaml`; choose one installation method only. To use that REST-only alternative, copy `examples/umma-rest.yaml` to `/config/umma-rest.yaml`. Add `rest: !include umma-rest.yaml` to `configuration.yaml` only if no `rest:` key already exists; otherwise merge these entries into your existing REST configuration. Confirm the resulting entity ID is `sensor.umma_published_timetable` and its `days` attribute includes today's date. The renderer does not need the iqamah sensor; the second feed is retained as a reference to the existing setup.
5. Restore/add a weather integration providing **daily forecasts** and note its entity ID (the working setup used `weather.home`).
6. Check configuration and restart HA. On a fresh Frame entry, the inherited setup wizard also requests its own direct-TV pairing; approve that setup request if shown. Routine artwork uploads then use the already-paired SamsungTV Smart service. Add **UMMA Frame Art** in Devices & services (an existing Frame Energy Art entry is retained when restoring a full backup). Select your weather entity, output `/media/frame/frame_energy_live.jpg`, desired refresh interval and TV address. The inherited setup form still contains upstream energy/car fields; this fork's custom renderer uses the UMMA timetable and weather instead. The upload uses the SamsungTV Smart service, not the upstream direct uploader.
7. Put the TV in Art Mode. Run `frame_energy.render` in Developer tools → Actions. Inspect `sensor.frame_energy_last_generated`: `last_upload_confirmed` should update, `content_id` should be populated and `error` should be empty. Confirm the actual image on the TV, then verify another update after sleep/wake.

## Timetable maintenance

The included REST example points to UMMA's published 1448 AH JSON calendar. Its dates are finite: replace the URL when UMMA publishes a replacement calendar, and verify today's prayer times against UMMA. Missing dates produce “Prayer timetable unavailable”, not calculated substitute times. Normal Asr is used, rather than the separate Hanafi Asr column.

## Pairing and updates

A TV-side Deny entry blocked pairing during recovery. Clearing the stale entries and accepting **Samsung Frame Art** restored uploads. Do not clear other devices as routine maintenance. HA may have multiple Samsung integrations with separate device permissions. Pairing tokens and network credentials are deliberately not included here.

Use this fork for future reinstallations. Reinstalling/updating the upstream integration can overwrite the custom renderer. Review upstream changes before merging them. Keep a full, encrypted HA backup outside the HA machine, and retain its recovery key separately.

## Validation and provenance

The two custom Python files match the saved customisation restored to the working HA installation on 10 December 2026. The manifest identifies this fork as `1.5.0` and declares the existing SamsungTV Smart dependency. Fresh-machine recovery has not been end-to-end tested. Upstream documentation is preserved in [UPSTREAM-README.md](UPSTREAM-README.md); upstream license and font notices remain included.

For picture uploads and drag positioning after restoration, open **Frame Layout** in HA’s sidebar. See [LAYOUT-EDITOR.md](LAYOUT-EDITOR.md). Back up `/config/frame_energy/backgrounds/` and the layout Store along with the full HA configuration.
