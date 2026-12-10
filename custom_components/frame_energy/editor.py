"""Admin-only layout editor using HA's authenticated WebSocket connection."""
import asyncio
import base64
from copy import deepcopy
import io
from pathlib import Path
import tempfile
import uuid

import voluptuous as vol
from PIL import Image, ImageOps
from homeassistant.components import panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .layout import default_layout, validate_layout
from .prayer_weather import render, overlay_content
from .render import BUILTIN_BACKGROUND

MAX_UPLOAD = 12 * 1024 * 1024


def image_data(path):
    """Only server-selected configured/background paths reach this function."""
    with Image.open(path) as source:
        image = ImageOps.fit(ImageOps.exif_transpose(source).convert('RGB'), (1920,1080))
        output = io.BytesIO(); image.save(output, 'JPEG', quality=90)
    return base64.b64encode(output.getvalue()).decode()


def save_picture(encoded, folder):
    if not isinstance(encoded, str) or len(encoded) > MAX_UPLOAD * 4 // 3 + 8:
        raise ValueError('Choose a JPEG or PNG smaller than 12 MB')
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) > MAX_UPLOAD:
        raise ValueError('Picture exceeds 12 MB')
    with Image.open(io.BytesIO(raw)) as source:
        if source.format not in ('JPEG','PNG') or source.width*source.height > 40_000_000:
            raise ValueError('Choose a JPEG or PNG up to 40 megapixels')
        image = ImageOps.fit(ImageOps.exif_transpose(source).convert('RGB'), (1920,1080))
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (uuid.uuid4().hex + '.jpg')
        image.save(path, 'JPEG', quality=94)
    return str(path)


async def collect_content(hass, config):
    prayer = hass.states.get('sensor.umma_published_timetable')
    snapshot = {'prayer': None if prayer is None else {'state':prayer.state,'attributes':dict(prayer.attributes)}}
    forecast = []
    try:
        response = await hass.services.async_call('weather','get_forecasts',
            {'entity_id':config['weather'],'type':'daily'},blocking=True,return_response=True)
        forecast = (response or {}).get(config['weather'],{}).get('forecast',[])
    except Exception:
        pass  # The same visible unavailable message is used by the renderer.
    return snapshot, forecast, dt_util.now()


async def async_setup_editor(hass, entry, runtime):
    store = Store(hass,1,f'{DOMAIN}.{entry.entry_id}.layouts')
    config = {**entry.data,**entry.options}
    saved = await store.async_load()
    initial_layout = default_layout()
    initial_layout['items']['updated']['visible'] = bool(config.get('show_update_time'))
    default = {'name':'Original painting','background':config.get('background_path') or str(BUILTIN_BACKGROUND),'layout':initial_layout}
    state = saved or {'active':'original','profiles':{'original':default}}
    runtime['editor'] = {'state':state,'store':store,'lock':asyncio.Lock()}
    if hass.data.get('frame_energy_editor_registered'):
        return
    await hass.http.async_register_static_paths([StaticPathConfig('/frame_energy/editor.js',str(Path(__file__).parent/'frontend/editor.js'),False)])
    websocket_api.async_register_command(hass, websocket_editor)
    await panel_custom.async_register_panel(hass,frontend_url_path='umma-frame-editor',webcomponent_name='frame-energy-editor',
        sidebar_title='Frame Layout',sidebar_icon='mdi:image-edit',module_url='/frame_energy/editor.js?v=1.5.0',require_admin=True)
    hass.data['frame_energy_editor_registered'] = True


def active_profile(runtime):
    editor = runtime.get('editor')
    if not editor: return None
    state = editor['state']
    return deepcopy(state['profiles'].get(state['active']))


def preview_image(background, layout, snapshot, forecast, now, show_update):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/'preview.jpg'
        render(background,path,snapshot,forecast,now,show_update_time=show_update,layout=layout)
        return base64.b64encode(path.read_bytes()).decode()


@websocket_api.websocket_command({vol.Required('type'):'frame_energy/editor',vol.Required('action'):str,
    vol.Optional('profile'):str,vol.Optional('name'):str,vol.Optional('layout'):dict,vol.Optional('image'):str})
@websocket_api.async_response
async def websocket_editor(hass, connection, msg):
    if not connection.user.is_admin:
        connection.send_error(msg["id"],"unauthorized","Administrator access required")
        return
    entries = hass.config_entries.async_entries(DOMAIN)
    entry = next((e for e in entries if e.entry_id in hass.data.get(DOMAIN,{})),None)
    if entry is None:
        connection.send_error(msg['id'],'not_loaded','UMMA Frame Art is not loaded');return
    runtime = hass.data[DOMAIN][entry.entry_id]
    editor = runtime.get('editor')
    if editor is None:
        connection.send_error(msg['id'],'not_loaded','Layout editor is not loaded');return
    try:
        async with editor['lock']:
            state = deepcopy(editor['state'])
            key = msg.get('profile',state['active'])
            if key not in state['profiles']: raise ValueError('Choose a saved picture')
            profile = state['profiles'][key]
            action = msg['action']
            if action == 'upload':
                if len(state['profiles']) >= 50: raise ValueError('Maximum 50 saved pictures')
                path = await hass.async_add_executor_job(save_picture,msg.get('image'),Path(hass.config.path('frame_energy','backgrounds')))
                key = uuid.uuid4().hex
                state['profiles'][key] = {'name':str(msg.get('name','New picture'))[:100], 'background':path,'layout':deepcopy(profile['layout'])}
                await editor['store'].async_save(state)
                editor['state'] = state
            elif action == 'save':
                layout = validate_layout(msg.get('layout'))
                state['profiles'][key] = {**profile,'name':str(msg.get('name',profile['name']))[:100],'layout':layout}
                state['active'] = key
                await editor['store'].async_save(state)
                editor['state'] = state
            elif action == 'preview':
                layout = validate_layout(msg.get('layout'))
                config = {**entry.data,**entry.options}
                snapshot,forecast,now = await collect_content(hass,config)
                image = await hass.async_add_executor_job(preview_image,profile['background'],layout,snapshot,forecast,now,bool(config.get('show_update_time')))
                connection.send_result(msg['id'],{'image':image});return
            elif action != 'get':
                raise ValueError('Unknown editor action')
            profile = state['profiles'][key]
            config = {**entry.data,**entry.options}
            snapshot,forecast,now = await collect_content(hass,config)
            image = await hass.async_add_executor_job(image_data,profile['background'])
            connection.send_result(msg['id'],{'active':state['active'],'selected':key,'layout':profile['layout'],'name':profile['name'],
                'profiles':[{'id':i,'name':p['name']} for i,p in state['profiles'].items()],
                'background':image,'defaults':default_layout(),'content':overlay_content(snapshot,forecast,now),'show_update_time':True})
    except (ValueError,OSError,KeyError,Image.DecompressionBombError) as exc:
        connection.send_error(msg['id'],'invalid_layout',str(exc))
