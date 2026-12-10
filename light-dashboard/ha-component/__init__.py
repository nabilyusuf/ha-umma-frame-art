"""Host the legacy-compatible Light Dashboard on the existing HA machine."""
import asyncio
import importlib
import logging
import threading
import voluptuous as vol
from homeassistant.const import EVENT_HOMEASSISTANT_STOP

DOMAIN = "light_dashboard"
_LOGGER = logging.getLogger(__name__)
CONFIG_SCHEMA = vol.Schema({DOMAIN: vol.Schema({})}, extra=vol.ALLOW_EXTRA)

async def async_setup(hass, config):
    """Start a local-only page; no device action is performed at startup."""
    def start():
        module = importlib.import_module(__package__ + ".server")
        def read_states():
            # State objects are immutable; reading existing HA state never polls a device.
            result = []
            for entity in module.ENT.values():
                state = hass.states.get(entity)
                if state is not None:
                    item = dict(state.as_dict())
                    # HA JSON state serialization omits last_reported. Preserve it explicitly.
                    item['last_reported'] = state.last_reported.isoformat()
                    result.append(item)
            return result
        def forecast():
            future = asyncio.run_coroutine_threadsafe(
                hass.services.async_call('weather', 'get_forecasts',
                    {'entity_id': module.ENT['weather'], 'type': 'daily'},
                    blocking=True, return_response=True), hass.loop)
            return {'service_response': future.result(timeout=15)}
        module.STATE_READER = read_states
        module.FORECAST_READER = forecast
        server = module.ThreadingHTTPServer((module.CONFIG['bind'], module.CONFIG['port']), module.Handler)
        stopped = threading.Event()
        def refresh(feed):
            while not stopped.is_set():
                feed.refresh()
                stopped.wait(30)
        for feed in (module.ANNUAL, module.IQAMAH):
            threading.Thread(target=refresh, args=(feed,), name='light-dashboard-feed', daemon=True).start()
        worker = threading.Thread(target=server.serve_forever, name='light-dashboard-http', daemon=True)
        worker.start()
        return server, stopped
    try:
        server, stopped = await hass.async_add_executor_job(start)
    except Exception:
        _LOGGER.exception("Could not start Light Dashboard; existing Home Assistant remains available")
        return False
    hass.data[DOMAIN] = {'server': server, 'stopped': stopped}
    async def stop(event):
        stopped.set()
        await hass.async_add_executor_job(server.shutdown)
        await hass.async_add_executor_job(server.server_close)
    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop)
    _LOGGER.info("Light Dashboard running on %s:%s", server.server_address[0], server.server_address[1])
    return True
