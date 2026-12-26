# -*- coding: utf-8 -*-
"""LG Channels line-up, streams and programme guide for one country.

    line-up   LG's own channel line-up service: name, number, category
    streams   the playlists apsattv.com publishes per country: logo and
              stream address, joined to the line-up by channel number
    guide     LG's guide is not public for Europe. Pluto TV's channels carry
              the same ids in Pluto's guide; other channels are looked up by
              name in the Samsung TV Plus guide, where the same channel
              usually runs the same schedule. A channel in neither has no
              programme information.

Each source is cached in the add-on's profile; when a download fails the
last good copy is used, so a short outage never empties the channel list.
"""
import base64
import calendar
import gzip
import io
import json
import os
import re
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET
import zlib

import requests

from resources.lib import regions

LINEUP = 'https://api.lgchannels.com/lineupapi/v1.0/channellist'
SITE = 'https://channel-lineup.lgchannels.com'
STREAMS = 'https://www.apsattv.com/%slg.m3u'
SAMSUNG = 'https://i.mjh.nz/SamsungTVPlus/%s.xml.gz'
PLUTO = 'https://i.mjh.nz/PlutoTV/%s.xml.gz'
USER_AGENT = 'Mozilla/5.0'
LINEUP_TTL = 6 * 3600
STREAMS_TTL = 6 * 3600
GUIDE_TTL = 2 * 3600
TIMEOUT = 20
OTHER = '999'                       # LG's category code for everything else
PLUTO_ID = re.compile(r'^[0-9a-f]{24}$')
ENTRY = re.compile(r'#EXTINF:[^\n]*?tvg-logo="([^"]*)"[^\n]*?,(\d+) ([^\n]*)\n(https?://\S+)')
MACRO = re.compile(r'\[[A-Za-z_]+\]')
# Placeholders the television fills in for advertising. They stay empty here,
# apart from the two that ask not to be tracked.
MACROS = {'[LMT]': '1', '[DNT]': '1'}


class DataError(Exception):
    pass


def _cached(profile, name, ttl, download):
    """The file's bytes: fresh from its source, or the cached copy."""
    path = os.path.join(profile, 'cache', name)
    try:
        if time.time() - os.path.getmtime(path) < ttl:
            with open(path, 'rb') as handle:
                return handle.read()
    except OSError:
        pass
    try:
        data = download()
    except Exception as err:
        try:
            with open(path, 'rb') as handle:
                return handle.read()
        except OSError:
            raise DataError('%s: %s' % (name, type(err).__name__))
    _store(path, data)
    return data


def _store(path, data):
    """Best effort: a full or read-only disk must not stop playback."""
    # The interface and a plugin call may load at the same time.
    temporary = '%s.%d.%d.tmp' % (path, os.getpid(), threading.get_ident())
    try:
        if not os.path.isdir(os.path.dirname(path)):
            os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(temporary, 'wb') as handle:
            handle.write(data)
        os.replace(temporary, path)
    except OSError:
        pass


def _get(url, headers=None):
    response = requests.get(url, timeout=TIMEOUT, headers=dict({'User-Agent': USER_AGENT}, **(headers or {})))
    response.raise_for_status()
    return response.content


def parseLineup(raw):
    """LG's categories as [{categoryName, categoryCode, channelInfo}]."""
    return json.loads(zlib.decompress(base64.b64decode(raw)))['channelList']


def parseStreams(raw):
    """{channel number: (name, logo, stream address)}."""
    return dict((int(number), (name.strip(), logo, address))
                for logo, number, name, address in ENTRY.findall(raw.decode('utf-8', 'replace').replace('\r', '')))


def plain(name):
    """A channel name reduced to what identifies it across services."""
    name = unicodedata.normalize('NFKD', name.lower())
    name = re.sub(r'\b(hd|tv|channel|deutschland|austria|italia|germany)\b', ' ', name)
    return re.sub(r'[^a-z0-9]', '', name)


def fillMacros(address):
    return MACRO.sub(lambda match: MACROS.get(match.group(0), ''), address)


class Region(object):
    """One country's channels and guide."""

    def __init__(self, profile, region):
        self.profile = profile
        self.region = region
        lineup = parseLineup(_cached(profile, 'lineup_%s' % region, LINEUP_TTL, self._lineup))
        streams = parseStreams(_cached(profile, 'streams_%s.m3u' % region, STREAMS_TTL, self._streams))
        self.headers = {'User-Agent': USER_AGENT}
        self.addresses = {}
        channels, self.other = [], ''
        for category in lineup:
            group = category.get('categoryName') or ''
            if str(category.get('categoryCode')) == OTHER:
                self.other = group
            for channel in category.get('channelInfo') or []:
                stream = streams.get(channel.get('channelNumber'))
                name = (channel.get('channelName') or '').strip()
                # The number alone could point at another channel after LG moved one.
                if not channel.get('channelId') or stream is None or plain(stream[0]) != plain(name):
                    continue
                self.addresses[channel['channelId']] = stream[2]
                channels.append({'id': channel['channelId'], 'name': name, 'group': group, 'logo': stream[1],
                                 'description': '', 'chno': channel['channelNumber']})
        self.channels = dict((channel['id'], channel) for channel in
                             sorted(channels, key=lambda channel: (channel['chno'], channel['id'])))
        if not self.channels:
            raise DataError('%s: no channel has a stream' % region)
        self._guide = None
        self._lock = threading.Lock()

    # ---------------------------------------------------------- downloads

    def _lineup(self):
        data = _get(LINEUP, {'x-device-country': self.region.upper(),
                             'x-device-language': regions.REGIONS[self.region]['language'], 'Origin': SITE})
        parseLineup(data)                             # refuse a broken download
        return data

    def _streams(self):
        data = _get(STREAMS % self.region)
        if not parseStreams(data):
            raise ValueError('empty playlist')
        return data

    # ----------------------------------------------------------- channels

    def playUrl(self, channelId):
        return fillMacros(self.addresses[channelId])

    def groups(self):
        """LG's categories in the order of their channel numbers, the unsorted one last."""
        seen = []
        for channel in self.channels.values():
            if channel['group'] and channel['group'] not in seen:
                seen.append(channel['group'])
        return sorted(seen, key=lambda group: group == self.other)

    # -------------------------------------------------------------- guide

    def guide(self):
        """{channel id: [(start, stop, {title, description, icon})]}, sorted by start."""
        with self._lock:
            if self._guide is None:
                try:
                    raw = json.loads(_cached(self.profile, 'guide_%s.json' % self.region, GUIDE_TTL, self._merge))
                except (DataError, ValueError):
                    raw = {}
                self._guide = dict((channelId, [
                    (start, stop, {'title': title, 'description': description, 'episode_title': '', 'icon': icon})
                    for start, stop, title, description, icon in items])
                    for channelId, items in raw.items() if channelId in self.channels)
        return self._guide

    def _merge(self):
        """This country's programmes from the public guides, as JSON."""
        region = regions.REGIONS[self.region]
        wanted = dict(self.channels)
        guide, failed = {}, 0
        sources = [PLUTO % region['pluto']] + [SAMSUNG % name for name in region['guides']]
        for source in sources:
            pluto = source.startswith(PLUTO.split('%')[0])
            try:
                found = readGuide(_get(source), [channel for channel in wanted.values()
                                                 if pluto == bool(PLUTO_ID.match(channel['id']))], byId=pluto)
            except Exception:
                failed += 1
                continue
            for channelId, items in found.items():
                guide[channelId] = items
                wanted.pop(channelId, None)
        if failed and not guide:
            raise DataError('no guide source answered')
        return json.dumps(guide).encode('utf-8')

    def nowNext(self, channelId, now=None):
        """(now, next) programme dicts with their times, None where the guide has none."""
        now = time.time() if now is None else now
        current = following = None
        for start, stop, programme in self.guide().get(channelId) or []:
            if start <= now < stop:
                current = (start, stop, programme)
            elif start >= now and following is None:
                following = (start, stop, programme)
                break
        return current, following


def readGuide(packed, channels, byId, now=None):
    """The channels' programmes in one XMLTV file: {our id: [[start, stop, title, description, icon]]}.

    Read piece by piece: Pluto's file holds many channels this add-on does
    not need, and a small device should not build a tree of all of them.
    """
    now = time.time() if now is None else now
    names = dict((plain(channel['name']), channel['id']) for channel in channels)
    ids = dict((channel['id'], channel['id']) for channel in channels) if byId else {}
    out = {}
    root = None
    for event, element in ET.iterparse(gzip.GzipFile(fileobj=io.BytesIO(packed)), events=('start', 'end')):
        if root is None:
            root = element
        if event != 'end' or element.tag not in ('channel', 'programme'):
            continue
        if element.tag == 'channel':
            if not byId:
                for label in element.findall('display-name'):
                    ours = names.get(plain(label.text or ''))
                    if ours and ours not in ids.values():
                        ids[element.get('id')] = ours
                        break
        else:
            ours = ids.get(element.get('channel'))
            start, stop = _epoch(element.get('start')), _epoch(element.get('stop'))
            if ours and start is not None and stop is not None and stop > start and stop > now:
                icon = element.find('icon')
                out.setdefault(ours, []).append([
                    start, stop, element.findtext('title') or '', element.findtext('desc') or '',
                    (icon.get('src') or '') if icon is not None else ''])
        root.clear()
    for items in out.values():
        items.sort(key=lambda item: item[0])
    return out


def _epoch(stamp):
    """XMLTV time 'YYYYmmddHHMMSS +hhmm' as Unix time."""
    if not stamp or len(stamp) < 14:
        return None
    try:
        seconds = calendar.timegm(time.strptime(stamp[:14], '%Y%m%d%H%M%S'))
    except ValueError:
        return None
    offset = stamp[14:].strip()
    if len(offset) == 5 and offset[0] in '+-':
        sign = 1 if offset[0] == '+' else -1
        seconds -= sign * (int(offset[1:3]) * 3600 + int(offset[3:5]) * 60)
    return seconds
