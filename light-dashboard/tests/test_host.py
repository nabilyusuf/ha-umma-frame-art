"""Verify HA lifecycle with a stubbed HA host; no actual device or HA calls."""
import datetime as dt
import asyncio,importlib.util,logging,pathlib,sys,types,unittest
from unittest.mock import Mock,patch
class HostTests(unittest.IsolatedAsyncioTestCase):
 def load(self):
  vol=types.ModuleType('voluptuous');vol.ALLOW_EXTRA=object();vol.Schema=lambda *a,**k:object()
  const=types.ModuleType('homeassistant.const');const.EVENT_HOMEASSISTANT_STOP='stop'
  spec=importlib.util.spec_from_file_location('light_dashboard_host',pathlib.Path(__file__).resolve().parents[1]/'ha-component/__init__.py')
  module=importlib.util.module_from_spec(spec)
  with patch.dict(sys.modules,{'voluptuous':vol,'homeassistant':types.ModuleType('homeassistant'),'homeassistant.const':const}):spec.loader.exec_module(module)
  return module
 async def test_start_and_stop(self):
  host=self.load();server=Mock();server.server_address=('192.168.1.12',8099)
  service=types.SimpleNamespace(ENT={'door':'lock.test'},Handler=object(),CONFIG={'bind':'192.168.1.12','port':8099},ThreadingHTTPServer=Mock(return_value=server),ANNUAL=Mock(),IQAMAH=Mock())
  reported=dt.datetime.now(dt.timezone.utc)
  sample=types.SimpleNamespace(as_dict=lambda:{'entity_id':'lock.test','state':'locked','last_updated':'2020-01-01T00:00:00+00:00'},last_reported=reported)
  hass=types.SimpleNamespace(data={},bus=Mock(),states=types.SimpleNamespace(get=lambda entity:sample),async_add_executor_job=asyncio.to_thread)
  with patch.object(host.importlib,'import_module',return_value=service):self.assertTrue(await host.async_setup(hass,{}))
  self.assertEqual(service.STATE_READER()[0]['last_reported'],reported.isoformat())
  handler=hass.bus.async_listen_once.call_args.args[1];await handler(None)
  server.shutdown.assert_called_once();server.server_close.assert_called_once();self.assertTrue(hass.data['light_dashboard']['stopped'].is_set())
 async def test_port_failure_does_not_crash_ha(self):
  host=self.load();service=types.SimpleNamespace(Handler=object(),CONFIG={'bind':'192.168.1.12','port':8099},ThreadingHTTPServer=Mock(side_effect=OSError('port occupied')))
  hass=types.SimpleNamespace(data={},bus=Mock(),async_add_executor_job=asyncio.to_thread)
  with patch.object(host.importlib,'import_module',return_value=service),patch.object(host._LOGGER,'exception'):
   self.assertFalse(await host.async_setup(hass,{}))
  self.assertEqual(hass.data,{})
