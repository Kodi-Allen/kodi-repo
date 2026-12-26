# -*- coding: utf-8 -*-
import base64
import gzip
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
import zlib

import kodistub  # noqa: F401  (installs the Kodi stubs)
import xbmcgui

from resources.lib import data, iptv

def lineup(*categories):
    """LG's answer: base64 over zlib over JSON."""
    return base64.b64encode(zlib.compress(json.dumps({'channelList': [
        {'categoryName': name, 'categoryCode': code, 'channelInfo': [
            {'channelId': i, 'channelNumber': n, 'channelName': label} for i, n, label in channels]}
        for name, code, channels in categories]}).encode()))


PLUTO_ID = '64be7398e4391c0008cdedfe'
LINEUP = lineup(('ETC', '999', [('X1', 205, 'Odd One')]),
                ('Filme', '41', [('F2', 212, 'Second Film'), ('F1', 210, 'First Film HD'), ('F3', 213, 'No Stream'), ('F4', 214, 'Moved')]),
                ('Sport', '23', [(PLUTO_ID, 700, 'Pluto TV Snooker')]))
PLAYLIST = b'''#EXTM3U
#EXTINF:-1 tvg-logo="https://logo/x",205 Odd One
https://s/x.m3u8
#EXTINF:-1 tvg-logo="https://logo/1",210 First Film
https://s/1.m3u8?did=[DEVICE_ID]&lat=[LMT]&w=5
#EXTINF:-1 tvg-logo="https://logo/2",212 Second Film
https://s/2.m3u8
#EXTINF:-1 tvg-logo="https://logo/4",214 Someone Else
https://s/4.m3u8
#EXTINF:-1 tvg-logo="",700 Pluto TV Snooker
https://s/p.m3u8
'''
SAMSUNG = b'''<?xml version="1.0"?><tv>
<channel id="S1"><display-name>First Film</display-name></channel><channel id="S9"><display-name>Pluto TV Snooker</display-name></channel>
<programme channel="S1" start="20261021110000 +0000" stop="20261021120000 +0000"><title>Next</title></programme>
<programme channel="S1" start="20261021100000 +0000" stop="20261021110000 +0000"><title>Now</title><desc>d</desc><icon src="https://img/1"/></programme>
<programme channel="S1" start="20261021150000 +0200" stop="20261021160000 +0200"><title>Shifted</title></programme>
<programme channel="S1" start="20261021080000 +0000" stop="20261021090000 +0000"><title>Over</title></programme>
<programme channel="S9" start="20261021100000 +0000" stop="20261021110000 +0000"><title>Wrong source</title></programme></tv>'''
PLUTO = ('''<?xml version="1.0"?><tv><channel id="%s"><display-name>Snooker 900</display-name></channel>
<channel id="other"><display-name>Second Film</display-name></channel>
<programme channel="%s" start="20261021100000 +0000" stop="20261021110000 +0000"><title>Frame</title></programme>
<programme channel="other" start="20261021100000 +0000" stop="20261021110000 +0000"><title>x</title></programme></tv>''' % (PLUTO_ID, PLUTO_ID)).encode()
NOW = 1792576800 + 1800   # 2026-10-21 10:30 UTC


class DataTest(unittest.TestCase):
    def setUp(self):
        self.profile = tempfile.mkdtemp()
        self.down = set()
        self.requested = []
        self.original, self.clock = data._get, data.time.time
        data._get = self.get
        data.time.time = lambda: NOW

    def tearDown(self):
        data._get, data.time.time = self.original, self.clock
        shutil.rmtree(self.profile)

    def get(self, url, headers=None):
        self.requested.append(url)
        for part, body in (('lineupapi', LINEUP), ('apsattv', PLAYLIST), ('SamsungTVPlus', gzip.compress(SAMSUNG)),
                           ('PlutoTV', gzip.compress(PLUTO))):
            if part in url:
                if part in self.down or 'all' in self.down:
                    raise data.requests.ConnectionError('down')
                return body

    def test_channels_need_a_stream_of_the_same_name_and_follow_lgs_numbers(self):
        region = data.Region(self.profile, 'at')
        self.assertEqual(['X1', 'F1', 'F2', PLUTO_ID], list(region.channels))
        self.assertEqual('https://logo/1', region.channels['F1']['logo'])

    def test_lgs_unsorted_category_comes_last(self):
        self.assertEqual(['Filme', 'Sport', 'ETC'], data.Region(self.profile, 'at').groups())

    def test_no_placeholder_reaches_the_provider(self):
        self.assertEqual('https://s/1.m3u8?did=&lat=1&w=5', data.Region(self.profile, 'at').playUrl('F1'))

    def test_pluto_goes_by_id_and_the_others_by_name(self):
        region = data.Region(self.profile, 'at')
        guide = region.guide()
        self.assertEqual({'F1', PLUTO_ID}, set(guide))
        self.assertEqual(['Frame'], [p['title'] for _, _, p in guide[PLUTO_ID]])
        self.assertEqual([1792576800, 1792580400, 1792576800 + 3 * 3600], [start for start, _, _ in guide['F1']])
        current, following = region.nowNext('F1', NOW)
        self.assertEqual(('Now', 'https://img/1'), (current[2]['title'], current[2]['icon']))
        self.assertEqual('Next', following[2]['title'])
        self.assertEqual((None, None), region.nowNext('F2', NOW))

    def test_one_missing_guide_leaves_the_other(self):
        self.down = {'PlutoTV'}
        self.assertEqual({'F1'}, set(data.Region(self.profile, 'at').guide()))

    def test_channels_stay_without_any_guide(self):
        self.down = {'PlutoTV', 'SamsungTVPlus'}
        region = data.Region(self.profile, 'at')
        self.assertEqual({}, region.guide())
        self.assertEqual(4, len(region.channels))

    def test_a_second_start_uses_the_cache_and_an_outage_the_old_copy(self):
        data.Region(self.profile, 'at').guide()
        del self.requested[:]
        data.Region(self.profile, 'at').guide()
        self.assertEqual([], self.requested)
        for name in os.listdir(os.path.join(self.profile, 'cache')):
            os.utime(os.path.join(self.profile, 'cache', name), (0, 0))
        self.down = {'all'}
        region = data.Region(self.profile, 'at')
        self.assertEqual((4, 2), (len(region.channels), len(region.guide())))

    def test_without_cache_an_outage_is_an_error(self):
        self.down = {'apsattv'}
        self.assertRaises(data.DataError, data.Region, self.profile, 'at')


class LiveTest(unittest.TestCase):
    def test_a_channel_without_guide_gets_one_entry_that_says_so(self):
        from resources.lib import live
        now = live.time.time()
        known = [(now - 60, now + 60, {'title': 'Known'})]
        region = type('Region', (), {'channels': {c: {'name': c, 'logo': '', 'group': 'ETC'} for c in ('A', 'B', 'C')}, 'other': 'ETC',
                                     'groups': lambda self: ['ETC'],
                                     'guide': lambda self: {'A': known, 'C': [(1, 2, {'title': 'Old'})]}})()
        addon = type('Addon', (), {'data': region, 'favourites': lambda self: [], 'localLang': lambda self, n: 'L%d' % n,
                                   'groupName': lambda self, group: 'More'})()
        categories, _, guide = live.lineUp(addon)
        self.assertEqual(['L30401', 'More'], [name for name, _ in categories])
        self.assertEqual(known, guide['A'])
        for channelId in ('B', 'C'):
            self.assertEqual(['L30413'], [p['title'] for _, _, p in guide[channelId]])
            self.assertTrue(guide[channelId][0][0] < now < guide[channelId][0][1])


class PlayerTest(unittest.TestCase):
    def play(self, status):
        from resources.lib import player
        region = type('Region', (), {'channels': {'A': {'name': 'A', 'logo': ''}}, 'headers': {'User-Agent': 'x'},
                                     'playUrl': lambda self, channelId: 'https://s/a.m3u8'})()
        addon = type('Addon', (), {'data': region, 'addonName': 'LG', 'regionName': 'Germany', 'localLang': lambda self, n: '%s',
                                   'note': lambda self, *args: None, 'mediaUrl': lambda self, url: url})()
        reply = type('Reply', (), {'status_code': status, '__enter__': lambda self: self, '__exit__': lambda self, *args: None})()
        original, player.requests.get = player.requests.get, lambda *args, **kwargs: reply
        try:
            return player.resolve(addon, 1, 'A')
        finally:
            player.requests.get = original

    def test_a_refused_stream_is_reported_and_not_started(self):
        self.assertFalse(self.play(403))
        self.assertTrue(self.play(200))


class StartTest(unittest.TestCase):
    def test_a_second_press_does_not_start_twice(self):
        from resources.lib import player
        opened, go, done = [], threading.Event(), threading.Event()

        def item(addon, channelId):
            opened.append(channelId)
            go.wait(5)
            done.set()
        original, player.streamItem = player.streamItem, item
        try:
            self.assertTrue(player.start(None, 'A'))
            self.assertFalse(player.start(None, 'B'))
            go.set()
            done.wait(5)
            for _ in range(100):
                if player.start(None, 'C'):
                    break
                time.sleep(0.01)
            time.sleep(0.05)
        finally:
            player.streamItem = original
        self.assertEqual(['A', 'C'], opened)


class RegionTest(unittest.TestCase):
    def test_every_region_has_its_name_and_route_settings(self):
        from resources.lib import regions
        with open(os.path.join(kodistub.ADDON_ROOT, 'resources/settings.xml')) as handle:
            settings = handle.read()
        for region in regions.ORDER:
            self.assertTrue(kodistub.STRINGS.get(regions.REGIONS[region]['name']))
            self.assertIn('"%s.route_mode"' % region, settings)

    def test_links_keep_their_region(self):
        from resources.lib.catalog import LgcAddon
        self.assertIn('region=it', LgcAddon('it').url('play', id='A'))
        self.assertEqual('at', LgcAddon().region)


class Lineup(object):
    region = 'at'

    def __init__(self, ids):
        self.channels = dict((cid, {'name': cid, 'logo': '', 'group': 'Film'}) for cid in ids)


class IptvTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.store = os.path.join(self.folder, 'iptv.json')

    def tearDown(self):
        shutil.rmtree(self.folder)

    def test_numbers_are_stable_and_skip_taken_ones(self):
        numbers = iptv.assignNumbers(['a', 'b'], {}, taken=[9002])
        self.assertEqual({'a': 9001, 'b': 9003}, numbers)
        self.assertEqual({'a': 9001, 'b': 9003, 'c': 9004}, iptv.assignNumbers(['c', 'b', 'a'], numbers))

    def test_nothing_is_exported_when_another_source_uses_the_range(self):
        result = iptv.channels(lambda: Lineup(['IT1']), self.store, existing=[(9001, 'Cine Paura')])
        self.assertEqual([], result['streams'])

    def test_own_earlier_export_is_not_a_conflict(self):
        first = iptv.channels(lambda: Lineup(['IT1', 'IT2']), self.store)
        own = [(s['preset'], s['name']) for s in first['streams']]
        again = iptv.channels(lambda: Lineup(['IT1', 'IT2']), self.store, existing=own)
        self.assertEqual(first['streams'], again['streams'])
        self.assertEqual('plugin://plugin.video.lgchannels.kodiallen/?id=IT1&mode=play&region=at', first['streams'][0]['stream'])

    def test_a_data_failure_serves_the_saved_line_up(self):
        first = iptv.channels(lambda: Lineup(['IT1']), self.store)

        def broken():
            raise data.DataError('down')
        self.assertEqual(first['streams'], iptv.channels(broken, self.store)['streams'])


class HomeRowsTest(unittest.TestCase):
    """Home shows every LG category, however many there are."""

    def load(self, groups, favourites=()):
        from resources.lib import home
        channels = {'C%d' % n: {'id': 'C%d' % n, 'name': 'C%d' % n, 'group': 'G%d' % n, 'logo': ''}
                    for n in range(groups)}
        region = type('Region', (), {'channels': channels, 'groups': lambda self: ['G%d' % n for n in range(groups)],
                                     'nowNext': lambda self, channelId: (None, None)})()
        window = home.LgcHome.__new__(home.LgcHome)
        lists, properties = {}, {}

        def item(channel):
            made = xbmcgui.ListItem(channel['name'])
            made.setArt({'landscape': 'https://img/' + channel['id']})
            return made

        class List(object):
            def __init__(self, controlId):
                self.controlId = controlId

            def addItems(self, items):
                lists.setdefault(self.controlId, []).extend(items)

        window.addon = type('Addon', (), {
            'data': region, 'favourites': lambda self: list(favourites), 'localLang': lambda self, n: 'L%d' % n, 'groupName': lambda self, group: group,
            'channelItem': lambda self, channel: ('url', self.item(channel), False), 'item': staticmethod(item), 'note': lambda self, *args: None})()
        window.lock, window.closed, window.rowItems = threading.RLock(), False, {}
        window.items, window.stills, window.lit, window.focusMoved = [], {}, set(home.ROWS[:3]), False
        window.featuredIndex, window.featuredDirection = 0, 1
        window.getControl, window.setFocusId = List, lambda controlId: None
        window.setProperty = properties.__setitem__
        window.loadRow()
        self.window = window
        return {slot: [i.getLabel() for i in items] for slot, items in lists.items()}, properties

    def test_every_group_gets_a_row(self):
        lists, properties = self.load(20, favourites=['C3'])
        self.assertEqual(21, len(lists))
        self.assertEqual(['C3'], lists[100])
        self.assertEqual('L30402', properties['lgc.row'])
        self.assertEqual(['C0'], lists[110])
        self.assertEqual('G19', properties['lgc.row300'])

    def test_only_rows_on_screen_hold_tile_images(self):
        self.load(20)

        def lit():
            rows = {**self.window.rowItems, 100: self.window.items}
            return [slot for slot in sorted(rows) if rows[slot][0][1].getArt('landscape')]
        self.assertEqual([100, 110, 120], lit())
        self.window.onFocus(200)
        self.assertEqual([180, 190, 200, 210, 220], lit())
        self.assertEqual('https://img/C10', self.window.rowItems[200][0][1].getArt('landscape'))
        self.window.onFocus(290)
        self.assertEqual([270, 280, 290], lit())
        self.window.onFocus(301)
        self.assertEqual([100, 110, 120], lit())

    def test_the_skin_has_a_list_for_every_row(self):
        from resources.lib import home
        with open(os.path.join(kodistub.ADDON_ROOT, 'resources/skins/Default/1080i/LgcHome.xml')) as handle:
            skin = handle.read()
        for slot in (100,) + home.MORE_ROWS:
            self.assertEqual(1, skin.count('<control type="list" id="%d">' % slot))


if __name__ == '__main__':
    unittest.main()
