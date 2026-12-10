"""Local Frame artwork: published UMMA adhan and daily weather."""
from datetime import datetime, timedelta
from pathlib import Path
import os
import tempfile
from PIL import Image, ImageDraw, ImageOps
from .render import BUILTIN_BACKGROUND, load_font, draw_weather, WEATHER_NAMES
from .layout import default_layout, validate_layout


def next_adhan(days, now):
    candidates = []
    for offset in (0, 1):
        date = (now + timedelta(days=offset)).date()
        for name in ('Fajr', 'Dhuhr', 'Asr', 'Maghrib', 'Isha'):
            value = days.get(date.isoformat(), {}).get(name)
            if not isinstance(value, str):
                continue
            try:
                parsed = datetime.strptime(value, '%H:%M').time()
                stamp = datetime.combine(date, parsed, tzinfo=now.tzinfo)
            except ValueError:
                continue
            if stamp > now:
                candidates.append((stamp, name))
    return min(candidates) if candidates else None


def overlay_content(snapshot, forecast, now):
    """The editor and final image use identical text and forecast selection."""
    text = {'date': now.strftime('%A, %d %B %Y'),
            'updated': 'Updated at ' + now.strftime('%I:%M %p').lstrip('0'),
            'heading': 'NEXT ADHAN · UMMA', 'prayer': 'Prayer timetable unavailable',
            'prayer_date': ''}
    prayer = snapshot.get('prayer') or {}
    days = prayer.get('attributes', {}).get('days', {}) if prayer.get('state') not in ('unknown','unavailable',None) else {}
    upcoming = next_adhan(days, now)
    if upcoming:
        stamp, name = upcoming
        text['prayer'] = name + '  ' + stamp.strftime('%I:%M %p').lstrip('0')
        if stamp.date() != now.date():
            text['prayer_date'] = stamp.strftime('%A, %d %B')
    weather = []
    for item in forecast:
        try:
            stamp = datetime.fromisoformat(item['datetime'].replace('Z','+00:00')).astimezone(now.tzinfo)
        except (KeyError, ValueError, TypeError):
            continue
        if stamp.date() >= now.date():
            weather.append((stamp, item))
    weather.sort(key=lambda item:item[0])
    result = []
    for stamp, item in weather[:6]:
        condition = item.get('condition', '')
        high, low = item.get('temperature'), item.get('templow')
        hi = '%g' % high if isinstance(high,(float,int)) else '—'
        lo = '%g' % low if isinstance(low,(float,int)) else '—'
        result.append({'day': 'Today' if stamp.date()==now.date() else stamp.strftime('%a %d'),
                       'condition': condition, 'description': WEATHER_NAMES.get(condition, condition.replace('-',' ').title()) or '—',
                       'temperature': f'{hi} / {lo}°C'})
    return {'text': text, 'weather': result}


def render(background, output, snapshot, forecast, now, labels=None, cars=None, show_update_time=True, layout=None):
    items = (validate_layout(layout) if layout is not None else default_layout())['items']
    image = ImageOps.fit(Image.open(background or BUILTIN_BACKGROUND).convert('RGB'), (1920, 1080))
    draw = ImageDraw.Draw(image)
    content = overlay_content(snapshot, forecast, now)

    def text(value, x, y, size, color, align='center', width=1820):
        anchor = {'left':'lm','center':'mm','right':'rm'}[align]
        size = int(size)
        font = load_font(size)
        while draw.textbbox((0,0),str(value),font=font)[2] > width and size > 12:
            size -= 1; font = load_font(size)
        box = draw.textbbox((x,y),str(value),font=font,anchor=anchor)
        x += max(10-box[0],0) - max(box[2]-1910,0)
        y += max(10-box[1],0) - max(box[3]-1070,0)
        draw.text((x,y),str(value),font=font,fill=color,anchor=anchor)

    for key, value in content['text'].items():
        style = items[key]
        if style['visible'] and value and (key != 'updated' or layout is not None or show_update_time):
            text(value, style['x'], style['y'], style['size'], style['color'], style['align'])
    for index, item in enumerate(content['weather']):
        style = items[f'weather_{index}']
        if not style['visible']:
            continue
        # Keep the entire forecast day on the picture when dragged or enlarged.
        scale = min(style['size']/28, 2.5)
        x = min(max(style['x'],100*scale),1920-100*scale)
        y = min(max(style['y'],25*scale),1080-190*scale)
        text(item['day'],x,y,27*scale,style['color'],width=195*scale)
        draw_weather(draw,x,y+55*scale,item['condition'],0.8*scale)
        text(item['temperature'],x,y+115*scale,28*scale,style['color'],width=180*scale)
        text(item['description'],x,y+165*scale,24*scale,style['color'],width=195*scale)
    if not content['weather'] and items['weather_0']['visible']:
        s=items['weather_0'];text('Daily forecast unavailable',s['x'],s['y'],s['size'],s['color'])
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(suffix='.jpg', dir=target.parent)
    os.close(fd)
    try:
        image.save(temporary, 'JPEG', quality=94)
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary): os.unlink(temporary)
