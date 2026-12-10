"""Renderer-level checks for persisted layouts, independent of HA."""
import importlib.util
import sys
import tempfile
import types
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from PIL import Image, ImageChops

ROOT=Path(__file__).resolve().parents[1]/'custom_components/frame_energy'
PKG='frame_layout_test'
pkg=types.ModuleType(PKG);pkg.__path__=[str(ROOT)];sys.modules[PKG]=pkg
for name in ('render','layout','prayer_weather'):
    spec=importlib.util.spec_from_file_location(PKG+'.'+name,ROOT/(name+'.py'))
    module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
layout=sys.modules[PKG+'.layout'];renderer=sys.modules[PKG+'.prayer_weather']

class LayoutTests(unittest.TestCase):
    def test_defaults_and_no_aliasing(self):
        original=layout.default_layout();validated=layout.validate_layout(original)
        validated['items']['prayer']['x']=10
        self.assertEqual(original['items']['prayer']['x'],960)
        self.assertEqual(len(validated['items']),11)

    def test_rejects_invalid_layouts(self):
        cases=[{'version':2,'items':{}},{'version':1,'items':{'bad':{}}}]
        for field,value in [('x',-1),('y',1081),('x',float('nan')),('size',True),('size',1000),('color','red'),('visible','false'),('align','evil')]:
            data=layout.default_layout();data['items']['prayer'][field]=value;cases.append(data)
        for case in cases:
            with self.subTest(case=case),self.assertRaises(ValueError):layout.validate_layout(case)

    def render(self, path, settings):
        now=datetime(2026,12,10,14,tzinfo=ZoneInfo('Australia/Melbourne'))
        snapshot={'prayer':{'state':'ready','attributes':{'days':{'2026-12-10':{'Asr':'17:06'}}}}}
        renderer.render(None,path,snapshot,[],now,layout=settings)

    def test_moving_hiding_recoloring_changes_final_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/'a.jpg',Path(tmp)/'b.jpg'
            settings=layout.default_layout();self.render(a,settings)
            settings['items']['prayer'].update(x=500,y=700,color='#ffffff',size=90)
            self.render(b,settings)
            with Image.open(a) as first,Image.open(b) as second:
                self.assertIsNotNone(ImageChops.difference(first,second).getbbox())
                self.assertEqual(second.size,(1920,1080))
            settings['items']['prayer']['visible']=False;self.render(b,settings)
            with Image.open(a) as first,Image.open(b) as second:self.assertIsNotNone(ImageChops.difference(first,second).getbbox())

    def test_overnight_and_unavailable_content(self):
        now=datetime(2026,12,10,23,tzinfo=ZoneInfo('Australia/Melbourne'))
        days={'2026-12-11':{'Fajr':'03:57'}}
        content=renderer.overlay_content({'prayer':{'state':'ok','attributes':{'days':days}}},[],now)
        self.assertEqual(content['text']['prayer'],'Fajr  3:57 AM')
        self.assertTrue(content['text']['prayer_date'])
        self.assertEqual(renderer.overlay_content({},[],now)['text']['prayer'],'Prayer timetable unavailable')

if __name__=='__main__':unittest.main()
