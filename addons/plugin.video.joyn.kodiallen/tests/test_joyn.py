# -*- coding: utf-8 -*-
import hashlib
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

import kodistub  # noqa: F401  (installs the Kodi stubs)

from resources.lib import catalog, iptv, joyn_api, lineup, regions, routing


class Settings(object):
    def __init__(self, **values):
        self.values = values

    def getSetting(self, key):
        return self.values.get(key, '')


class RoutingTest(unittest.TestCase):
    def test_regions_read_their_own_route(self):
        addon = Settings(**{'de.route_mode': '1', 'de.proxy_host': '192.0.2.20', 'de.proxy_port': '8899',
                            'ch.route_mode': '0'})
        self.assertIsNone(routing.addon_http_proxy(addon, 'at'))
        self.assertIsNone(routing.addon_http_proxy(addon, 'ch'))
        self.assertEqual('http://192.0.2.20:8899', routing.addon_http_proxy(addon, 'de'))

    def test_custom_route_without_proxy_fails_closed(self):
        addon = Settings(**{'ch.route_mode': '1'})
        self.assertEqual(routing.BLOCKED_PROXY, routing.addon_http_proxy(addon, 'ch'))
        self.assertEqual({'proxies': {'http': routing.BLOCKED_PROXY, 'https': routing.BLOCKED_PROXY}},
                         routing.request_kwargs(addon, 'ch'))

    def test_custom_media_without_relay_key_fails_closed(self):
        addon = Settings(**{'de.route_mode': '1', 'de.relay_host': '192.0.2.20'})
        router = routing.MediaRouter(addon, prefix='de')
        self.assertEqual(routing.BLOCKED_MEDIA, router.route('https://example.joyn.de/a.mpd'))

    def test_custom_media_is_signed_for_the_region_relay(self):
        addon = Settings(**{'de.route_mode': '1', 'de.relay_host': '192.0.2.20', 'de.relay_port': '34410',
                            'de.relay_signing_key': 'k' * 40})
        url = routing.MediaRouter(addon, prefix='de', now=1000).route('https://example.joyn.de/a.mpd')
        self.assertTrue(url.startswith('http://192.0.2.20:34410/v1/relay?u='))
        # Another region in direct mode is left alone.
        self.assertEqual('https://example.joyn.de/a.mpd',
                         routing.MediaRouter(addon, prefix='at').route('https://example.joyn.de/a.mpd'))


class Response(object):
    def __init__(self, status, body):
        self.status_code = status
        self.body = body

    def json(self):
        if isinstance(self.body, (dict, list)):
            return self.body
        raise ValueError('not JSON')


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.profile = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.profile)

    def test_sessions_are_kept_per_region(self):
        at = joyn_api.Session(self.profile, 'at')
        de = joyn_api.Session(self.profile, 'de')
        at.store({'access_token': 'A', 'expires_in': 86400})
        self.assertNotEqual(at.deviceId, de.deviceId)
        self.assertFalse(joyn_api.Session(self.profile, 'de').valid())
        self.assertTrue(joyn_api.Session(self.profile, 'at').valid())
        self.assertEqual(0o600, os.stat(at.path).st_mode & 0o777)
        joyn_api.Session(self.profile, 'de').clear()
        self.assertEqual('A', joyn_api.Session(self.profile, 'at').data['access_token'])

    def test_requests_carry_the_route_and_the_tenant(self):
        api = joyn_api.JoynApi('ch', self.profile, {'proxies': {'https': 'http://proxy:1'}})
        calls = []

        def request(method, url, **kwargs):
            calls.append((method, url, kwargs))
            if url.endswith('/anonymous'):
                return Response(200, {'access_token': 'T', 'expires_in': 86400})
            return Response(200, {'data': {'navigation': []}})

        api.http.request = request
        api.navigation()
        self.assertEqual(['POST', 'GET'], [method for method, _, _ in calls])
        for _, _, kwargs in calls:
            self.assertEqual({'https': 'http://proxy:1'}, kwargs['proxies'])
            self.assertEqual('JOYN_CH', kwargs['headers']['joyn-distribution-tenant'])
        self.assertFalse(api.http.trust_env)

    def test_playlist_is_signed_over_the_exact_body(self):
        api = joyn_api.JoynApi('at', self.profile)
        api.session.store({'access_token': 'T', 'expires_in': 86400})
        sent = {}

        def request(method, url, **kwargs):
            if 'entitlement' in url:
                return Response(200, {'entitlement_token': 'E'})
            sent.update(url=url, **kwargs)
            return Response(200, {'manifestUrl': 'https://cdn/x.mpd', 'licenseUrl': 'https://lic'})

        api.http.request = request
        api.playlist('orf1-at', joyn_api.LIVE)
        expected = hashlib.sha1(('%s,E%s' % (joyn_api.PLAYLIST_BODY, joyn_api.SIGNATURE_SECRET))
                                .encode('utf-8')).hexdigest()
        self.assertEqual(expected, sent['params']['signature'])
        self.assertEqual(joyn_api.PLAYLIST_BODY, sent['data'])
        self.assertTrue(sent['url'].endswith('/v1/channel/orf1-at/playlist'))

    def test_account_token_is_renewed_and_sign_out_returns_to_anonymous(self):
        api = joyn_api.JoynApi('de', self.profile)
        api.session.data['account'] = 'viewer@example.org'
        api.session.store({'access_token': 'OLD', 'refresh_token': 'R', 'expires_in': 0})
        device = api.session.deviceId
        sent = []

        def request(method, url, **kwargs):
            sent.append((url, kwargs.get('json')))
            if url.endswith('/refresh'):
                return Response(201, {'access_token': 'NEW', 'expires_in': 86400})
            if url.endswith('/anonymous'):
                return Response(200, {'access_token': 'ANON', 'expires_in': 86400})
            return Response(200, {})

        api.http.request = request
        self.assertEqual('NEW', api.token())
        self.assertEqual('R', sent[0][1]['refresh_token'])
        self.assertEqual('R', api.session.data['refresh_token'])
        api.logout()
        self.assertIsNone(api.account)
        self.assertEqual(device, api.session.deviceId)
        self.assertEqual('ANON', api.token())

    def test_a_refused_refresh_ends_the_sign_in(self):
        api = joyn_api.JoynApi('de', self.profile)
        api.session.data['account'] = 'viewer@example.org'
        api.session.store({'access_token': 'OLD', 'refresh_token': 'R', 'expires_in': 0})
        api.http.request = lambda method, url, **kwargs: Response(401, {'error': 'invalid_grant'})
        with self.assertRaises(joyn_api.JoynError) as caught:
            api.token()
        self.assertEqual('SIGNED_OUT', caught.exception.code)
        self.assertIsNone(joyn_api.Session(self.profile, 'de').data.get('account'))

    def test_entitlement_errors_keep_joyns_code(self):
        api = joyn_api.JoynApi('de', self.profile)
        api.session.store({'access_token': 'T', 'expires_in': 86400})
        api.http.request = lambda method, url, **kwargs: Response(
            400, [{'code': 'ENT_USER_VPN_DETECTED', 'msg': 'VPN'}])
        with self.assertRaises(joyn_api.JoynError) as caught:
            api.playlist('daserste-de-hd', joyn_api.LIVE)
        self.assertEqual('ENT_USER_VPN_DETECTED', caught.exception.code)
        self.assertIn('ENT_USER_VPN_DETECTED', joyn_api.MESSAGES)


def stream(streamId, title, kind='LINEAR', groups=(), plus=False, events=()):
    return {'id': streamId, 'title': title, 'type': kind, 'liveStreamGroups': list(groups),
            'markings': ['PLUS'] if plus else [], 'logo': {'url': 'https://img/%s.png' % streamId},
            'epgEvents': [{'startDate': start, 'endDate': end, 'program': {'title': name}}
                          for start, end, name in events]}


STREAMS = [stream('orf1-at', 'ORF1', events=[(200, 300, 'Later'), (100, 200, 'Now')]),
           stream('puls24-at-hd', 'PULS 24', groups=['SPORTS']),
           stream('odc-k11-at', 'K11', kind='ON_DEMAND'),
           stream('prosiebenfun-de-hd', 'ProSieben FUN', plus=True),
           stream('event', 'Event', kind='EVENT')]


class LineUpTest(unittest.TestCase):
    def test_channels_categories_and_programmes(self):
        channels = lineup.channels(STREAMS)
        self.assertEqual(['orf1-at', 'puls24-at-hd', 'odc-k11-at', 'prosiebenfun-de-hd'], list(channels))
        names = dict(lineup.categories(channels, kodistub.STRINGS.get))
        self.assertEqual(['orf1-at', 'puls24-at-hd', 'prosiebenfun-de-hd'], names['All channels'])
        self.assertEqual(['puls24-at-hd'], names['Sport'])
        self.assertEqual(['odc-k11-at'], names['Theme channels'])
        self.assertNotIn('Public service', names)
        guide = lineup.programmes(STREAMS)
        self.assertEqual(['Now', 'Later'], [p['title'] for _, _, p in guide['orf1-at']])
        self.assertEqual([], guide['puls24-at-hd'])


class FeaturedTest(unittest.TestCase):
    @staticmethod
    def lane(kind, *titles):
        return {'__typename': kind, 'assets': [
            {'__typename': 'Movie', 'id': title, 'title': title,
             'primaryImage': {'url': 'https://img.example/%s/profile:x' % title},
             'artLogoImage': {'url': 'https://img.example/%s-logo' % title}} for title in titles]}

    def titles(self, *blocks):
        return [card[1].getLabel() for card in catalog.JoynAddon('at').featured(list(blocks))]

    def test_the_hero_row_fills_the_cards(self):
        self.assertEqual(['H'], self.titles(self.lane('StandardLane', 'A'), self.lane('HeroLane', 'H')))

    def test_an_empty_hero_row_falls_back_to_the_first_poster_row(self):
        live = {'__typename': 'LiveLane', 'assets': [{'__typename': 'EpgEntry', 'id': 'x'}]}
        blocks = (self.lane('HeroLane'), live, self.lane('StandardLane', 'A', 'B'), self.lane('StandardLane', 'C'))
        self.assertEqual(['A', 'B'], self.titles(*blocks))
        _, _, _, art, year, titleArt = catalog.JoynAddon('at').featured(list(blocks))[0]
        self.assertEqual('https://img.example/A/profile:' + catalog.BACKDROP, art)
        self.assertEqual(('', 'https://img.example/A-logo'), (year, titleArt))

    def test_no_titles_leave_the_cards_empty(self):
        self.assertEqual([], self.titles(self.lane('HeroLane')))


class StartPageTest(unittest.TestCase):
    def setUp(self):
        self.addon = catalog.JoynAddon('at')

    def test_rows_and_tiles_keep_joyns_order(self):
        blocks = [
            FeaturedTest.lane('StandardLane', 'A'),
            {'__typename': 'ChannelLane', 'headline': 'Radio', 'assets': [{'title': 'R', 'path': None, 'isRadio': True}]},
            {'__typename': 'ChannelLane', 'headline': 'Libraries', 'assets': [
                {'title': 'ORF1', 'path': '/mediatheken/orf1', 'logo': {'url': 'https://img.example/orf1'}}]},
            {'__typename': 'BigTeaserLane', 'assets': [
                {'title': 'Xmas', 'path': '/xmas', 'description': 'Two\nlines', 'images': [{'url': 'https://img.example/x'}]}]},
            FeaturedTest.lane('StandardLane', 'B')]
        lanes = list(self.addon.lanes(blocks))
        self.assertEqual([catalog.POSTERS, catalog.SQUARE, catalog.BANNER, catalog.POSTERS], [lane[0] for lane in lanes])
        self.assertEqual(('/mediatheken/orf1', 'ORF1'), lanes[1][2][0][3:5])

    def test_a_long_grid_is_split_into_rows(self):
        grid = FeaturedTest.lane('Grid', *['T%d' % n for n in range(40)])
        self.assertEqual([32, 8], [len(items) for _, _, items in self.addon.rows([grid])])


class PageTest(unittest.TestCase):
    """Which query answers for which kind of page."""

    def page(self, path, answers):
        api = joyn_api.JoynApi.__new__(joyn_api.JoynApi)
        asked = []

        def query(name, variables=None):
            asked.append((name, (variables or {}).get('offset')))
            answer = answers.get(name, {})
            return answer(variables) if callable(answer) else answer
        api.query = query
        return api.page(path), [name for name, _ in asked]

    def test_a_theme_has_its_own_query(self):
        blocks, asked = self.page('/collections/x', {'collection': {'page': {'blocks': [{'id': 1}]}}})
        self.assertEqual((1, ['collection']), (len(blocks), asked))

    def test_an_empty_landing_page_is_tried_as_a_channel(self):
        blocks, asked = self.page('/puls24', {'landing': {'page': {}}, 'channel': {'page': {'blocks': [{'id': 1}]}}})
        self.assertEqual((1, ['landing', 'channel']), (len(blocks), asked))

    def test_a_library_is_read_to_its_end(self):
        for size in (0, 5, 32, 40, 160, 661):
            titles = [{'id': n} for n in range(size)]
            api = joyn_api.JoynApi.__new__(joyn_api.JoynApi)
            api.query = lambda name, v: {'page': {'assets': titles[v['offset']:v['offset'] + v['first']]}}
            self.assertEqual(titles, api.library('/mediatheken/x'))


class PlusTest(unittest.TestCase):
    def test_free_licences_are_not_joyn_plus(self):
        for licences, markings, plus in ((['AVOD'], [], False), (['FVOD'], [], False), ([], [], False),
                                         (['SVOD'], [], True), (['AVOD'], ['PLUS'], True), (['SVOD', 'FVOD'], [], False)):
            self.assertEqual(plus, catalog.isPlus({'licenseTypes': licences, 'markings': markings}))

    def test_hidden_joyn_plus_titles_leave_rows_and_cards(self):
        addon = catalog.JoynAddon('at')
        lane = FeaturedTest.lane('StandardLane', 'Free', 'Paid')
        lane['assets'][1]['licenseTypes'] = ['SVOD']
        for hide, count in ((False, 2), (True, 1)):
            addon.hidePlus = hide
            self.assertEqual(count, len(addon.rows([lane])[0][2]))
            self.assertEqual(count, len(addon.featured([lane])))

    def test_the_library_is_sorted_and_named_by_letter(self):
        addon = catalog.JoynAddon('at')
        titles = ['Zorro', '"Anna"', 'Österreich', '13'] + ['M%02d' % n for n in range(60)]
        addon.cached = lambda kind, path, load: FeaturedTest.lane('x', *titles)['assets']
        rows = list(addon.libraryRows('/x', 20))
        self.assertEqual(['0–9 – M', 'M – Z'], [title.split(': ')[1] for title, _, _ in rows])
        order = [item[1].getLabel() for _, _, items in rows for item in items]
        self.assertEqual(['13', '"Anna"', 'M00'], order[:3])
        self.assertEqual(['Österreich', 'Zorro'], order[-2:])
        self.assertEqual(1, len(list(addon.libraryRows('/x', 1))))


class FakeApi(object):
    def __init__(self, streams):
        self.streams = streams
        self.fail = False

    def live(self, hours=12):
        if self.fail:
            raise joyn_api.JoynError('down')
        return self.streams


class IptvTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.store = os.path.join(self.folder, 'iptv.json')

    def tearDown(self):
        shutil.rmtree(self.folder)

    def test_numbers_stay_with_their_channel_and_skip_taken_ones(self):
        numbers = iptv.assignNumbers(['a', 'b'], {}, (6001, 6499), taken=[6002])
        self.assertEqual({'a': 6001, 'b': 6003}, numbers)
        numbers = iptv.assignNumbers(['c', 'b', 'a'], numbers, (6001, 6499))
        self.assertEqual({'a': 6001, 'b': 6003, 'c': 6004}, numbers)
        # Dropped channels keep their numbers reserved.
        self.assertEqual({'a': 6001, 'b': 6003, 'c': 6004, 'd': 6005},
                         iptv.assignNumbers(['d'], numbers, (6001, 6499)))

    def test_full_range_leaves_channels_out(self):
        self.assertEqual({'a': 7001, 'b': 7002}, iptv.assignNumbers(['a', 'b', 'c'], {}, (7001, 7002)))

    def test_streams_are_plugin_routes_in_region_groups(self):
        data = iptv.channels([('at', FakeApi(STREAMS))], self.store, existing=[(1, 'Tubi Channel')])
        first = data['streams'][0]
        self.assertEqual('joyn.at.orf1-at', first['id'])
        self.assertEqual(6001, first['preset'])
        self.assertEqual(['Joyn AT'], first['group'])
        self.assertEqual('plugin://plugin.video.joyn.kodiallen/?id=orf1-at&mode=live&region=at', first['stream'])
        for entry in data['streams']:
            self.assertNotIn('token', entry['stream'])
            self.assertTrue(6001 <= entry['preset'] <= 6499)

    def test_a_failed_region_serves_its_saved_line_up(self):
        api = FakeApi(STREAMS)
        before = iptv.channels([('at', api)], self.store)
        api.fail = True
        after = iptv.channels([('at', api)], self.store)
        self.assertEqual(before['streams'], after['streams'])

    def test_existing_channels_can_be_left_out_and_numbers_are_never_reused(self):
        existing = [(5001, 'ORF 1 HD'), (6001, 'Something else')]
        data = iptv.channels([('at', FakeApi(STREAMS))], self.store, existing=existing, skipExisting=True)
        ids = [entry['id'] for entry in data['streams']]
        self.assertNotIn('joyn.at.orf1-at', ids)
        self.assertNotIn(6001, [entry['preset'] for entry in data['streams']])
        # The add-on's own earlier export does not count as somebody else's.
        own = [(entry['preset'], entry['name']) for entry in data['streams']]
        again = iptv.channels([('at', FakeApi(STREAMS))], self.store, existing=existing + own)
        self.assertEqual(sorted(entry['preset'] for entry in data['streams']),
                         sorted(entry['preset'] for entry in again['streams'] if entry['id'] != 'joyn.at.orf1-at'))

    def test_name_keys_match_across_line_ups(self):
        self.assertEqual(iptv.nameKey('ORF 1 HD'), iptv.nameKey('ORF1'))
        self.assertEqual(iptv.nameKey('Das Erste HD'), iptv.nameKey('Das Erste'))
        self.assertEqual(iptv.nameKey('PULS 4 AT'), iptv.nameKey('PULS 4'))
        self.assertNotEqual(iptv.nameKey('ORF 1'), iptv.nameKey('ORF 2'))

    def test_epg_uses_utc_iso_times_for_exported_channels(self):
        iptv.channels([('at', FakeApi(STREAMS))], self.store)
        guide = iptv.epg([('at', FakeApi(STREAMS))], self.store)['epg']
        self.assertEqual({'start': '1970-01-01T00:01:40+00:00', 'stop': '1970-01-01T00:03:20+00:00',
                          'title': 'Now'}, guide['joyn.at.orf1-at'][0])

    def test_region_ranges_do_not_overlap_existing_ranges(self):
        used = [(1, 190), (2001, 5203)]
        for first, last in regions.CHANNEL_RANGES.values():
            for low, high in used:
                self.assertTrue(last < low or first > high)



class HandoverTest(unittest.TestCase):
    """The windows prepare a stream; the plugin program only passes it on."""
    FILM = 'plugin://plugin.video.joyn.kodiallen/?id=d_1&mode=play&region=at&video=v_1'

    def setUp(self):
        from resources.lib import handover
        self.handover, self.properties, properties = handover, {}, {}
        self.properties = properties

        class Window(object):
            def __init__(self, windowId):
                pass

            def getProperty(self, key):
                return properties.get(key, '')

            def setProperty(self, key, value):
                properties[key] = value

            def clearProperty(self, key):
                properties.pop(key, None)
        patch = mock.patch.object(handover.xbmcgui, 'Window', Window)
        patch.start()
        self.addCleanup(patch.stop)
        del kodistub.RESOLVED[:]

    def stream(self):
        stream = self.handover.Stream('Film', 'https://cdn.example/m.mpd')
        stream.setMimeType('application/dash+xml')
        stream.setProperty('inputstream', 'inputstream.adaptive')
        stream.getVideoInfoTag().setTitle('Film')
        return stream

    def take(self, url, handle='7'):
        base, query = url.split('?')
        with mock.patch.object(self.handover.sys, 'argv', [base, handle, '?' + query]):
            return self.handover.take()

    def prepare(self, lookUp):
        threads = threading.active_count()
        self.handover.prepare(self.FILM, lookUp, lambda *args: None)
        while threading.active_count() > threads:
            time.sleep(0.01)

    def test_a_prepared_stream_arrives_complete_and_once(self):
        self.prepare(self.stream)
        self.assertTrue(self.take(self.FILM))
        (ok, item), = kodistub.RESOLVED
        self.assertTrue(ok)
        self.assertEqual(('https://cdn.example/m.mpd', 'application/dash+xml', 'inputstream.adaptive', 'Film'),
                         (item.path, item.mime, item.getProperty('inputstream'), item.tag.getTitle()))
        self.assertFalse(self.take(self.FILM))

    def test_the_plugin_program_waits_for_the_window(self):
        go = threading.Event()
        self.handover.prepare(self.FILM, lambda: go.wait(5) and self.stream(), lambda *args: None)
        threading.Timer(0.1, go.set).start()
        self.assertTrue(self.take(self.FILM))
        self.assertTrue(kodistub.RESOLVED[0][0])

    def test_a_refused_title_is_answered_and_a_broken_look_up_is_not(self):
        self.prepare(lambda: None)
        self.assertTrue(self.take(self.FILM))
        self.assertFalse(kodistub.RESOLVED[0][0])

        def broken():
            raise ValueError('x')
        self.prepare(broken)
        self.assertFalse(self.take(self.FILM))

    def test_other_addresses_and_old_offers_take_the_usual_way(self):
        self.prepare(self.stream)
        self.assertFalse(self.take(self.FILM.replace('d_1', 'd_2')))
        self.assertFalse(self.take(self.FILM, handle='-1'))
        offer = json.loads(self.properties[self.handover.OFFER])
        self.properties[self.handover.OFFER] = json.dumps(dict(offer, time=offer['time'] - 100))
        self.assertFalse(self.take(self.FILM))
        self.assertEqual([], kodistub.RESOLVED)

    def test_films_and_channels_are_looked_up_by_their_address(self):
        from resources.lib import context
        calls = []
        with mock.patch.object(context.player, 'stream', lambda *args, **kw: calls.append((args[1:], kw))), \
                mock.patch.object(context.handover, 'prepare', lambda url, lookUp, note: lookUp()):
            addon = mock.Mock()
            context.play(addon, self.FILM, 'Film')
            context.play(addon, 'plugin://plugin.video.joyn.kodiallen/?id=77&mode=live&region=at')
        self.assertEqual([(('d_1', 'VOD'), {'videoId': 'v_1', 'title': 'Film'}),
                          (('77', 'LIVE'), {'videoId': None, 'title': None})], calls)


if __name__ == '__main__':
    unittest.main()
