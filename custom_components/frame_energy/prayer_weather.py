"""Local Frame artwork: published UMMA adhan and hourly weather."""
from datetime import datetime, timedelta
from pathlib import Path
import os
import tempfile
from PIL import Image, ImageDraw, ImageOps
from .render import BUILTIN_BACKGROUND, INK, QUIET, load_font, draw_weather, WEATHER_NAMES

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

def render(background, output, snapshot, forecast, now, labels=None, cars=None, show_update_time=True):
    image = ImageOps.fit(Image.open(background or BUILTIN_BACKGROUND).convert('RGB'), (1920, 1080))
    draw = ImageDraw.Draw(image)
    def text(x, y, value, size=30, anchor='mm', color=INK, width=None):
        font = load_font(size)
        while width and draw.textbbox((0,0),str(value),font=font)[2] > width and size > 18:
            size -= 1
            font = load_font(size)
        draw.text((x,y),str(value),font=font,fill=color,anchor=anchor)
    text(100, 55, now.strftime('%A, %d %B %Y'), 32, 'lm')
    text(1820, 55, 'Updated at ' + now.strftime('%I:%M %p').lstrip('0'), 30, 'rm', QUIET)
    prayer = snapshot.get('prayer') or {}
    days = prayer.get('attributes', {}).get('days', {}) if prayer.get('state') not in ('unknown','unavailable',None) else {}
    upcoming = next_adhan(days, now)
    text(960, 126, 'NEXT ADHAN · UMMA', 28, color=QUIET)
    if upcoming:
        stamp, name = upcoming
        text(960, 194, name + '  ' + stamp.strftime('%I:%M %p').lstrip('0'), 66)
        if stamp.date() != now.date():
            text(960, 247, stamp.strftime('%A, %d %B'), 25, color=QUIET)
    else:
        text(960, 192, 'Prayer timetable unavailable', 42)
    upcoming_weather = []
    for item in forecast:
        try:
            stamp = datetime.fromisoformat(item['datetime'].replace('Z','+00:00')).astimezone(now.tzinfo)
        except (KeyError, ValueError, TypeError):
            continue
        if stamp.date() >= now.date():
            upcoming_weather.append((stamp, item))
    upcoming_weather.sort(key=lambda item:item[0])
    for index, (stamp, item) in enumerate(upcoming_weather[:6]):
        x = 760 + index * 206
        condition = item.get('condition', '')
        text(x, 300, ('Today' if stamp.date() == now.date() else stamp.strftime('%a %d')), 27)
        draw_weather(draw, x, 355, condition, 0.80)
        temperature = item.get('temperature')
        low = item.get('templow')
        high_text = ('%g°' % temperature) if isinstance(temperature,(float,int)) else '—'
        low_text = ('%g°' % low) if isinstance(low,(float,int)) else '—'
        text(x, 415, high_text.replace('°','') + ' / ' + low_text + ('C' if low_text != '—' else ''), 28, width=180)
        text(x, 465, WEATHER_NAMES.get(condition, condition.replace('-',' ').title()) or '—', 24, width=195)
    if not upcoming_weather:
        text(960, 399, 'Daily forecast unavailable', 32)
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(suffix='.jpg', dir=target.parent)
    os.close(fd)
    try:
        image.save(temporary, 'JPEG', quality=94)
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
