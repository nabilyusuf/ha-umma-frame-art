"""Generate live art locally and show it on Samsung The Frame."""
import asyncio
import functools
import logging
from pathlib import Path

import voluptuous as vol
from homeassistant.core import ServiceCall, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import schedule, tv
from .const import (CONF_SHOW_UPDATE_TIME, CONF_TV_HOST, CONF_TV_TOKEN, CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL,
                    DOMAIN, ENTITY_DEFAULTS, MAX_DELETE_FAILURES, SCHEDULE_SECOND, STARTUP_DELAY, STORAGE_VERSION)
from .render import LABEL_DEFAULTS
from .prayer_weather import render
from .editor import async_setup_editor, active_profile

_LOGGER = logging.getLogger(__name__)


def merged_config(entry):
    return {**entry.data, **entry.options}


async def async_setup_entry(hass, entry):
    store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.uploads")
    saved = await store.async_load() or {}
    paired = merged_config(entry).get(CONF_TV_TOKEN)
    token = saved.get("token") if saved.get("paired_token") == paired else paired
    runtime = {
        "token": token,
        "lock": asyncio.Lock(),
        "last_generated": None,
        "last_upload_attempt": None,
        "last_upload_confirmed": None,
        "content_id": None,
        "error": None,
        "uploaded_ids": list(saved.get("ids", [])),
        "delete_failures": dict(saved.get("delete_failures", {})),  # ID -> refusals in a row
        "late_ids": [],  # IDs the TV confirmed to an upload that never finished
        "store": store,
    }
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = runtime
    await async_setup_editor(hass, entry, runtime)
    entry.async_on_unload(entry.add_update_listener(_reload_on_options))
    await hass.config_entries.async_forward_entry_setups(entry, ["sensor"])

    async def handle_render(call: ServiceCall):
        await _render_and_upload()

    async def _render_and_upload():
        async with runtime["lock"]:
            config = merged_config(entry)
            now = dt_util.now()
            snapshot = {}
            for key in ENTITY_DEFAULTS:
                state = hass.states.get(config.get(key, ""))
                snapshot[key] = None if state is None else {
                    "state": state.state,
                    "attributes": dict(state.attributes),
                    "updated": state.last_updated.isoformat(),
                }
            prayer = hass.states.get('sensor.umma_published_timetable')
            snapshot['prayer'] = None if prayer is None else {'state': prayer.state, 'attributes': dict(prayer.attributes)}
            forecast = []
            try:
                response = await hass.services.async_call("weather", "get_forecasts",
                    {"entity_id": config["weather"], "type": "daily"}, blocking=True, return_response=True)
                forecast = (response or {}).get(config["weather"], {}).get("forecast", [])
            except Exception as exc:
                _LOGGER.warning("Forecast unavailable: %s", exc)
            try:
                labels = {key: config.get(key) for key in LABEL_DEFAULTS}
                cars = [key for key in ("tesla", "hyundai") if config.get(key)]  # empty field = no such car
                profile = active_profile(runtime)
                paint = functools.partial(render, profile["background"] if profile else config.get("background_path"),
                    config["output_path"], snapshot, forecast, now, labels, cars, bool(config.get(CONF_SHOW_UPDATE_TIME)),
                    layout=profile["layout"] if profile else None)
                await hass.async_add_executor_job(paint)
                runtime["last_generated"] = dt_util.utcnow()
                runtime["error"] = None
                async_dispatcher_send(hass, f"{DOMAIN}_updated")
                runtime["last_upload_attempt"] = dt_util.utcnow().isoformat()
                await _upload(hass, runtime, config)
            except Exception as exc:
                runtime["error"] = str(exc)
                _LOGGER.exception("Frame Energy rendering/upload failed")
                raise
            finally:
                async_dispatcher_send(hass, f"{DOMAIN}_updated")

    hass.services.async_register(DOMAIN, "render", handle_render, schema=vol.Schema({}))

    async def _talk_to_tv(func, *args):
        """Run one short TV session under the same lock and time limit as an update."""
        config = merged_config(entry)
        if not config.get(CONF_TV_HOST):
            raise HomeAssistantError("No TV paired: open Configure on Frame Energy Art and enter the TV IP address")
        job = functools.partial(func, config[CONF_TV_HOST], runtime["token"], *args)
        try:
            result = await asyncio.wait_for(hass.async_add_executor_job(job), timeout=tv.TOTAL_TIMEOUT + 30)
        except asyncio.TimeoutError as exc:
            raise HomeAssistantError("The TV did not answer in time") from exc
        except tv.FrameError as exc:
            raise HomeAssistantError(str(exc)) from exc
        if result.get("token"):
            runtime["token"] = result["token"]
        return config, result

    async def handle_list_images(call: ServiceCall):
        async with runtime["lock"]:
            _, result = await _talk_to_tv(tv.list_images)
        ours = set(runtime["uploaded_ids"])
        images = [{
            "content_id": item.get("content_id"),
            "date": item.get("image_date"),
            "width": item.get("width"),
            "height": item.get("height"),
            "current": item.get("content_id") == runtime["content_id"],
            "tracked_by_frame_energy": item.get("content_id") in ours,
        } for item in result["images"]]
        return {"count": len(images), "images": images}

    async def handle_delete_images(call: ServiceCall):
        ids = [i.strip() for i in call.data["content_ids"] if i.strip()]
        async with runtime["lock"]:
            config, result = await _talk_to_tv(tv.delete_images, ids)
            deleted = set(result["deleted"])
            runtime["uploaded_ids"] = [i for i in runtime["uploaded_ids"] if i not in deleted]
            for content_id in deleted:
                runtime["delete_failures"].pop(content_id, None)
            await _save(runtime, config)
        async_dispatcher_send(hass, f"{DOMAIN}_updated")
        return {"deleted": result["deleted"], "failed": result["failed"]}

    hass.services.async_register(DOMAIN, "list_images", handle_list_images, schema=vol.Schema({}),
                                 supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "delete_images", handle_delete_images,
                                 schema=vol.Schema({vol.Required("content_ids"): vol.All(cv.ensure_list, [cv.string])}),
                                 supports_response=SupportsResponse.OPTIONAL)

    minutes = schedule.interval_minutes(merged_config(entry).get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL))
    if minutes:
        async def scheduled_update(_now=None):
            if schedule.should_skip(runtime["lock"].locked(), runtime["last_generated"], dt_util.utcnow(), minutes):
                _LOGGER.debug("Scheduled update skipped: a picture was just made or an update is running")
                return
            try:
                await _render_and_upload()
            except Exception:  # already logged and shown on the status sensor
                pass

        @callback
        def start_update(now=None):
            entry.async_create_background_task(hass, scheduled_update(now), f"{DOMAIN} scheduled update")

        entry.async_on_unload(async_track_time_change(
            hass, start_update, minute=schedule.schedule_minutes(minutes), second=SCHEDULE_SECOND))
        entry.async_on_unload(async_call_later(hass, STARTUP_DELAY, start_update))
    return True


async def _upload(hass, runtime, config):
    """Use the configured SamsungTV uploader; never interrupt live television."""
    entity = 'media_player.samsung_frame_art'
    if not hass.states.is_state('switch.samsung_frame_art_art_mode', 'on'):
        runtime['error'] = 'Artwork prepared; TV is not in Art Mode, upload skipped'
        return
    response = await hass.services.async_call('samsungtv_smart', 'art_upload', {
        'entity_id': entity, 'file_path': config['output_path'],
        'matte_id': 'none', 'file_type': 'jpg', 'show': True,
    }, blocking=True, return_response=True)
    result = (response or {}).get(entity, response or {})
    content_id = result.get('content_id')
    if not result.get('success') or not content_id:
        raise RuntimeError('SamsungTV upload was not confirmed: ' + str(result))
    previous = [item for item in runtime['uploaded_ids'] if item != content_id]
    runtime['content_id'] = content_id
    runtime['last_upload_confirmed'] = dt_util.utcnow().isoformat()
    runtime['uploaded_ids'] = [content_id, *previous]
    await _save(runtime, config)
    pending = []
    for old in previous[:5]:
        try:
            await hass.services.async_call('samsungtv_smart', 'art_delete', {
                'entity_id': entity, 'content_id': old,
            }, blocking=True)
        except Exception as exc:
            pending.append(old)
            _LOGGER.warning('Generated artwork cleanup deferred: %s', exc)
    runtime['uploaded_ids'] = [content_id, *pending, *previous[5:]]
    await _save(runtime, config)
    runtime['error'] = None if not pending else 'Uploaded; previous generated artwork cleanup pending'

def _count_delete_failures(runtime, pending: list[str], failed: dict) -> list[str]:
    """Return the IDs to try again, after giving up on hopeless ones.

    The TV may refuse to delete a picture forever, for example because it no
    longer exists. After MAX_DELETE_FAILURES refusals in a row the ID is
    dropped with a warning; frame_energy.delete_images can still remove it.
    """
    failures = runtime["delete_failures"]
    for content_id in list(failures):
        if content_id not in pending:
            failures.pop(content_id)  # deleted (or no longer tracked)
    keep = []
    for content_id in pending:
        if content_id in failed:
            failures[content_id] = failures.get(content_id, 0) + 1
        if failures.get(content_id, 0) >= MAX_DELETE_FAILURES:
            failures.pop(content_id)
            _LOGGER.warning(
                "The TV refused to delete %s %d times (%s). It is no longer retried. If it is still on the TV, "
                "remove it with frame_energy.delete_images.", content_id, MAX_DELETE_FAILURES, failed.get(content_id))
            continue
        keep.append(content_id)
    return keep


def _merge_late(runtime):
    """Move IDs confirmed by a stuck or cancelled upload into the retry list.

    A picture the TV confirmed is on the TV, so its ID must not be forgotten.
    The list may still grow while a stuck thread ends later, so only the part
    already read is removed.
    """
    late = runtime["late_ids"]
    seen = list(late)
    for content_id in seen:
        if content_id not in runtime["uploaded_ids"]:
            runtime["uploaded_ids"].append(content_id)
    del late[:len(seen)]


async def _save(runtime, config):
    # The token is stored next to the token it came from: after a new pairing
    # in the options, the freshly paired token wins over an older stored one.
    await runtime["store"].async_save({
        "ids": runtime["uploaded_ids"],
        "delete_failures": runtime["delete_failures"],
        "token": runtime["token"],
        "paired_token": config.get(CONF_TV_TOKEN),
    })


async def _reload_on_options(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass, entry):
    if await hass.config_entries.async_unload_platforms(entry, ["sensor"]):
        for service in ("render", "list_images", "delete_images"):
            hass.services.async_remove(DOMAIN, service)
        hass.data[DOMAIN].pop(entry.entry_id, None)
        return True
    return False


async def async_remove_entry(hass, entry):
    """Forget stored upload IDs and token when the integration is deleted."""
    await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.uploads").async_remove()
