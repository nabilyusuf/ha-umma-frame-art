# Standalone UMMA data and entities

Install this part alone to use UMMA prayer data in Home Assistant. It uses native REST and Template integrations only. No Frame TV, Samsung integration, HACS, custom Python component, weather entity or account is required.

## What is extracted

Home Assistant requests the published JSON feeds directly; this is not HTML scraping or astronomical calculation:

- Annual timetable: `https://www.umma.org.au/assets/data/prayer-times-1448.json`, every six hours. The `days` object maps local date → prayer name → `HH:MM`. `timezone` and `source` metadata are retained.
- Congregation rules: `https://www.umma.org.au/assets/data/iqamah.json`, every hour. Extracts `location`, `iqamahFixed`, `iqamahOffsets`, `iqamahSchedule` and `jummah`.

Each source sensor's state records the fetch/render time as a timestamp; prayer times are in its attributes. Templates select today's date in HA's local timezone, then convert the published times into timestamp entities. They recompute with time and source changes; they do not refetch the web on every minute tick.

## Fresh installation

1. Download this repository ZIP and extract it.
2. Set HA's timezone to `Australia/Melbourne` (these published times are for UMMA Centre, Melbourne).
3. Create `/config/packages` if needed. Copy **only `umma/umma.yaml`** from the repository to `/config/packages/umma.yaml`.
4. In `configuration.yaml`, merge the following under the existing `homeassistant:` key. Do not create a second `homeassistant:` key or replace other settings:

```yaml
homeassistant:
  packages: !include_dir_named packages
```

If your installation already loads packages this way, just copy the file. If it uses a different package layout, merge `umma: !include packages/umma.yaml` into the existing `packages:` mapping instead. The package file has top-level `rest:` and `template:` keys; do not include it directly under `rest:` or `template:`.

5. Run **Developer tools → YAML → Check configuration** (or `ha core check` on HA OS). Restart HA only after the check passes.
6. In Developer tools → States, confirm `sensor.umma_published_timetable` has today's date under `days`, and check the entities in [ENTITIES.md](ENTITIES.md). If an entity acquired a `_2` suffix because an older entity exists, resolve that duplicate and retain the documented IDs.
7. Optionally use `dashboard-card.json` as a native Markdown card through the dashboard card code editor. It is separate from sensor installation and needs no custom frontend card.

**Existing working installation:** do not load this package alongside the current `umma-prayer-times.yaml` REST include and UMMA blocks in `operations-last-known.yaml`; that would duplicate the same entities. For migration, back up configuration, remove only those UMMA definitions, retain all unrelated blocks, then enable this package. The 12 original template unique IDs and two REST unique IDs are retained to help preserve entity registry associations. This repository task does not modify the running HA configuration.

## Meanings and rules

- Daily adhan and iqamah entities represent **today**, even after that prayer has passed.
- Iqamah uses an active dated rule (latest `from`), then a fixed time, then an offset from adhan. The saved setup explicitly uses **Asr adhan + 10 minutes** before other rules. This is a local policy from the working configuration and must be reviewed against UMMA if their rules change.
- Friday Dhuhr iqamah is the first Jummah session; the two Jummah entities show the upcoming Friday (today if Friday).
- **Next Adhan** chooses the next normal adhan from today/tomorrow; it uses normal Asr, not Hanafi Asr.
- **Next Salah** chooses the next iqamah/congregation from today/tomorrow, retaining a prayer after adhan until iqamah. On Friday it considers both Jummah sessions instead of ordinary Dhuhr. Its state is the congregation timestamp and its `prayer` attribute names it.
- Missing source data/today's date makes dependent sensors unavailable; there is no stale-date or calculated-time fallback. An exhausted timetable can leave no future candidate. Treat `unknown`/`unavailable` as missing data in automations.

## Annual maintenance and limits

The 1448 AH timetable currently covers 15 June 2026–9 July 2027 according to the saved source metadata. Check the actual source coverage during restoration. When UMMA publishes the next annual JSON, update the **annual resource URL** inside `umma.yaml`, check today's values against https://www.umma.org.au/prayer-times, and reload/restart after configuration validation. No automatic URL discovery or annual rollover is implemented.

This package preserves the saved operating rules; it is not an official UMMA integration. It depends on their published endpoint/schema continuing to exist. The complete annual `days` attribute is stored on the source sensor; consider excluding the two source sensors from Recorder if database size becomes an issue, while retaining the derived sensors you want history for.

## Validate locally

```sh
python -m pip install PyYAML Jinja2
python -m unittest discover -s tests -p 'test_umma_package.py'
```

These checks emulate the HA template helpers for the relevant logic; they do not replace HA's own configuration/schema check. Native HA docs: [packages](https://www.home-assistant.io/docs/configuration/packages/), [REST sensors](https://www.home-assistant.io/integrations/sensor.rest/), [template entities](https://www.home-assistant.io/integrations/template/).
