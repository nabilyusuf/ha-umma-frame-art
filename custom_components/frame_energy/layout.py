"""Validated per-picture layouts shared by the editor and JPEG renderer."""
from copy import deepcopy
import math
import re

WIDTH, HEIGHT = 1920, 1080

def default_layout():
    items = {}
    def item(key, x, y, size, color='#444936', align='center'):
        items[key] = dict(x=x, y=y, size=size, color=color, align=align, visible=True)
    item('date', 100, 55, 32, align='left')
    item('updated', 1820, 55, 30, '#6f6c5c', 'right')
    item('heading', 960, 126, 28, '#6f6c5c')
    item('prayer', 960, 194, 66)
    item('prayer_date', 960, 247, 25, '#6f6c5c')
    for i in range(6):
        item(f'weather_{i}', 760+i*206, 300, 28)
    return {'version': 1, 'items': items}


def validate_layout(value):
    if not isinstance(value, dict) or value.get('version') != 1:
        raise ValueError('Unsupported layout version')
    result = default_layout()
    if not isinstance(value.get('items'), dict) or set(value['items']) - set(result['items']):
        raise ValueError('Unknown layout items')
    for key, item in value['items'].items():
        if not isinstance(item, dict):
            raise ValueError('Invalid layout item')
        target = result['items'][key]
        for field, limit in [('x', WIDTH), ('y', HEIGHT), ('size', 160)]:
            number = item.get(field, target[field])
            if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(number):
                raise ValueError('Positions and sizes must be finite numbers')
            if not (12 if field == 'size' else 0) <= number <= limit:
                raise ValueError('Position or size outside the canvas')
            target[field] = round(number)
        color = item.get('color', target['color'])
        if not isinstance(color, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
            raise ValueError('Use a six-digit hex colour')
        target['color'] = color
        align = item.get('align', target['align'])
        if align not in ('left', 'center', 'right'):
            raise ValueError('Invalid text alignment')
        target['align'] = align
        visible = item.get('visible', True)
        if not isinstance(visible, bool):
            raise ValueError('Visibility must be true or false')
        target['visible'] = visible
    return deepcopy(result)
