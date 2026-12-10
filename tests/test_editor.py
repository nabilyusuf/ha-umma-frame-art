"""Exercise editor persistence and admin boundary without starting Home Assistant."""
import asyncio
import base64
from copy import deepcopy
from datetime import datetime
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo
from PIL import Image
from test_layout import PKG, ROOT, layout


def module(name, **attrs):
    result=types.ModuleType(name)
    for key,value in attrs.items():setattr(result,key,value)
    return result

identity=lambda *a,**kw: (lambda fn:fn)
ws=module('homeassistant.components.websocket_api',websocket_command=identity,async_response=lambda f:f)
components=module('homeassistant.components',panel_custom=module('panel_custom'),websocket_api=ws)
fakes={'voluptuous':module('voluptuous',Required=lambda x:x,Optional=lambda x:x),
       'homeassistant':module('homeassistant'),'homeassistant.components':components,
       'homeassistant.components.websocket_api':ws,
       'homeassistant.components.http':module('http',StaticPathConfig=lambda *a:a),
       'homeassistant.helpers':module('helpers'),
       'homeassistant.helpers.storage':module('storage',Store=object),
       'homeassistant.util':module('util',dt=types.SimpleNamespace(now=lambda:datetime(2026,12,10,14,tzinfo=ZoneInfo('Australia/Melbourne'))))}
with patch.dict(sys.modules,fakes):
    for name in ('const','editor'):
        spec=importlib.util.spec_from_file_location(PKG+'.'+name,ROOT/(name+'.py'))
        current=importlib.util.module_from_spec(spec);sys.modules[spec.name]=current;spec.loader.exec_module(current)
    editor=sys.modules[PKG+'.editor']

class Connection:
    def __init__(self,admin=True):self.user=types.SimpleNamespace(is_admin=admin);self.result=None;self.error=None
    def send_result(self,i,value):self.result=value
    def send_error(self,i,code,message):self.error=(code,message)

class MemoryStore:
    def __init__(self):self.saved=None;self.fail=False
    async def async_save(self,value):
        if self.fail:raise OSError('Disk unavailable')
        self.saved=deepcopy(value)

class EditorTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup)
        self.entry=types.SimpleNamespace(entry_id='test',data={'weather':'weather.home','show_update_time':True},options={})
        profile={'name':'Original','background':str(ROOT/'backgrounds/tuscany.jpg'),'layout':layout.default_layout()}
        # Resolve the actual bundled filename from the renderer, without assumptions.
        profile['background']=str(editor.BUILTIN_BACKGROUND)
        self.store=MemoryStore();self.state={'active':'original','profiles':{'original':profile}}
        self.runtime={'editor':{'state':self.state,'store':self.store,'lock':asyncio.Lock()}}
        async def executor(fn,*args):return fn(*args)
        async def service(*args,**kw):return {'weather.home':{'forecast':[]}}
        self.hass=types.SimpleNamespace(data={'frame_energy':{'test':self.runtime}},
            config_entries=types.SimpleNamespace(async_entries=lambda d:[self.entry]),
            config=types.SimpleNamespace(path=lambda *parts:str(Path(self.folder.name).joinpath(*parts))),
            states=types.SimpleNamespace(get=lambda e:None),
            services=types.SimpleNamespace(async_call=service),async_add_executor_job=executor)

    async def call(self,action,admin=True,**kwargs):
        conn=Connection(admin);await editor.websocket_editor(self.hass,conn,{'id':1,'action':action,**kwargs});return conn

    async def test_admin_boundary(self):
        result=await self.call('get',admin=False)
        self.assertEqual(result.error[0],'unauthorized');self.assertIsNone(result.result)

    async def test_save_active_layout_is_persisted(self):
        value=layout.default_layout();value['items']['prayer']['x']=400
        result=await self.call('save',profile='original',layout=value,name='My picture')
        self.assertIsNone(result.error);self.assertEqual(self.store.saved['profiles']['original']['layout'],value)
        self.assertEqual(editor.active_profile(self.runtime)['layout']['items']['prayer']['x'],400)

    async def test_failed_validation_does_not_change_saved_state(self):
        before=deepcopy(self.runtime['editor']['state'])
        result=await self.call('save',profile='original',layout={'version':999})
        self.assertEqual(result.error[0],'invalid_layout');self.assertEqual(before,self.runtime['editor']['state'])

    async def test_failed_disk_save_does_not_activate_unsaved_state(self):
        before=deepcopy(self.runtime['editor']['state']);self.store.fail=True
        result=await self.call('save',profile='original',layout=layout.default_layout(),name='Unsaved')
        self.assertEqual(result.error[0],'invalid_layout');self.assertEqual(before,self.runtime['editor']['state'])

    async def test_new_picture_inherits_layout_but_is_not_active(self):
        stream=io.BytesIO();Image.new('RGB',(600,400),'blue').save(stream,'PNG')
        result=await self.call('upload',profile='original',name='Second',image=base64.b64encode(stream.getvalue()).decode())
        self.assertIsNone(result.error);self.assertEqual(result.result['active'],'original')
        key=result.result['selected'];self.assertNotEqual(key,'original')
        self.assertEqual(result.result['layout'],layout.default_layout())
        self.assertTrue(Path(self.runtime['editor']['state']['profiles'][key]['background']).exists())
        changed=layout.default_layout();changed['items']['prayer']['x']=300
        await self.call('save',profile=key,layout=changed)
        self.assertEqual(self.runtime['editor']['state']['profiles']['original']['layout']['items']['prayer']['x'],960)

    async def test_exact_preview_does_not_save_or_publish(self):
        conn=await self.call('preview',profile='original',layout=layout.default_layout())
        self.assertIsNone(conn.error);self.assertIsNone(self.store.saved)
        with Image.open(io.BytesIO(base64.b64decode(conn.result['image']))) as image:self.assertEqual(image.size,(1920,1080))

    async def test_invalid_upload_and_unknown_profile(self):
        self.assertEqual((await self.call('upload',image='invalid-base64')).error[0],'invalid_layout')
        self.assertEqual((await self.call('get',profile='missing')).error[0],'invalid_layout')

if __name__=='__main__':unittest.main()
