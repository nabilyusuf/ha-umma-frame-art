"""Offline checks of the installable UMMA package, without importing Frame/HA."""
import re
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from jinja2 import Environment, StrictUndefined

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = yaml.safe_load((ROOT / 'umma/umma.yaml').read_text())
SENSORS = {s['default_entity_id']: s for block in PACKAGE['template'] for s in block['sensor']}
TZ = ZoneInfo('Australia/Melbourne')

class UmmaTests(unittest.TestCase):
    def setUp(self):
        self.clock = datetime(2026, 12, 10, 14, 0, tzinfo=TZ)
        self.days = {d: {'Fajr': '03:58', 'Dhuhr': '13:16', 'Asr': '17:06', 'Maghrib': '20:38', 'Isha': '22:08'}
                     for d in ['2026-12-10', '2026-12-11', '2026-12-12']}
        self.rules = {'iqamahFixed': {'Fajr': '05:00'},
                      'iqamahOffsets': {'Dhuhr': 10, 'Maghrib': 3, 'Isha': 10},
                      'iqamahSchedule': {'Isha': [{'from': '2026-12-10', 'until': '2026-12-10', 'time': '22:30'}]},
                      'jummah': [{'time': '13:00'}, {'time': '14:10'}]}
        self.available = True
        self.env = Environment(undefined=StrictUndefined)
        self.env.filters['regex_match'] = lambda v, p: bool(re.match(p, v))
        self.env.globals.update(now=lambda: self.clock, timedelta=timedelta,
                                has_value=lambda e: self.available,
                                state_attr=lambda e,k: ({'days':self.days} if e.endswith('published_timetable') else self.rules).get(k),
                                today_at=lambda t: self.clock.replace(hour=int(t.split(':')[0]),minute=int(t.split(':')[1]),second=0,microsecond=0))

    def value(self, suffix, field='state'):
        s=SENSORS['sensor.umma_'+suffix]
        return self.env.from_string(s[field]).render().strip()

    def test_standalone_inventory(self):
        self.assertEqual(set(PACKAGE), {'rest', 'template'})
        self.assertEqual(len(PACKAGE['rest']), 2)
        self.assertEqual(len(SENSORS), 14)
        ids=[s['unique_id'] for s in SENSORS.values()]
        self.assertEqual(len(set(ids)), len(ids))
        for source in PACKAGE['rest']:
            self.assertTrue(source['resource'].startswith('https://www.umma.org.au/'))
        for sensor in SENSORS.values():
            self.env.parse(sensor['state'])
            self.env.parse(sensor['availability'])

    def test_daily_adhan_and_iqamah(self):
        self.assertIn('13:16:00', self.value('dhuhr_adhan'))
        self.assertIn('13:26:00', self.value('dhuhr_iqamah'))
        self.assertIn('05:00:00', self.value('fajr_iqamah'))
        self.assertIn('17:16:00', self.value('asr_iqamah'))
        self.assertIn('22:30:00', self.value('isha_iqamah'))

    def test_next_adhan_and_after_adhan_before_iqamah(self):
        self.assertIn('17:06:00', self.value('next_adhan'))
        self.clock=self.clock.replace(hour=17,minute=10)
        self.assertIn('17:16:00', self.value('next_salah'))
        self.assertIn('20:38:00', self.value('next_adhan'))

    def test_friday_second_session(self):
        self.clock=self.clock.replace(day=11,hour=13,minute=30)
        self.assertIn('14:10:00', self.value('next_salah'))
        sensor=SENSORS['sensor.umma_next_salah']
        self.assertEqual(self.env.from_string(sensor['attributes']['prayer']).render().strip(), 'Jummah')
        self.assertIn('13:00:00',self.value('dhuhr_iqamah'))
        self.assertIn('14:10:00',self.value('jummah_session_2'))

    def test_midnight_rollover_and_expired_dated_rule(self):
        self.clock=self.clock.replace(hour=23)
        self.assertTrue(self.value('next_adhan').startswith('2026-12-11T03:58:00'))
        self.assertTrue(self.value('next_salah').startswith('2026-12-11T05:00:00'))
        self.clock=self.clock.replace(day=11,hour=0)
        self.assertIn('22:18:00', self.value('isha_iqamah'))

    def test_missing_source_or_today_is_unavailable(self):
        self.available=False
        for sensor in SENSORS.values():
            self.assertEqual(self.env.from_string(sensor['availability']).render().strip(),'False')
        self.available=True;self.days={}
        self.assertEqual(self.value('next_adhan','availability'),'False')
        self.assertEqual(self.value('fajr_adhan','availability'),'False')
        self.assertEqual(self.value('next_adhan'),'None')

    def test_no_future_prayer_is_unknown_not_stale(self):
        self.clock=self.clock.replace(hour=23);self.days.pop('2026-12-11')
        self.assertEqual(self.value('next_adhan'),'None')
        self.assertEqual(self.value('next_salah'),'None')

if __name__=='__main__': unittest.main()
