# -*- coding: utf-8 -*-
"""The add-on object every page shares, and channels as Kodi list items."""
import json
import os
import re
import time
import urllib.parse

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from resources.lib import regions
from resources.lib import routing
from resources.lib.data import Region

ADDON_ID = 'plugin.video.lgchannels.kodiallen'
ROOT = 'plugin://%s/' % ADDON_ID
PROPERTY = 'lgc.channel'

_FALLBACK = {}


def fallbackString(stringId):
    """The English text of a string Kodi has not loaded yet.

    Kodi reads an add-on's strings at start-up or when its installer puts
    the add-on in place; files copied in between leave new ids empty.
    """
    if not _FALLBACK:
        path = os.path.join(xbmcaddon.Addon(ADDON_ID).getAddonInfo('path'), 'resources', 'language',
                            'resource.language.en_gb', 'strings.po')
        try:
            with open(path, 'r') as handle:
                for match in re.finditer(r'msgctxt "#(\d+)"\nmsgid "(.*)"', handle.read()):
                    _FALLBACK[int(match.group(1))] = match.group(2).replace('\\"', '"')
        except (IOError, OSError):
            _FALLBACK[0] = ''
    return _FALLBACK.get(stringId, '')


def clock(seconds):
    return time.strftime('%H:%M', time.localtime(seconds))


class LgcAddon(object):
    def __init__(self, region=None):
        self.addon = xbmcaddon.Addon(ADDON_ID)
        self.addonName = self.addon.getAddonInfo('name')
        self.homeDir = self.addon.getAddonInfo('path')
        self.profile = xbmcvfs.translatePath(self.addon.getAddonInfo('profile'))
        images = os.path.join(self.homeDir, 'resources', 'images')
        self.addonIcon = os.path.join(images, 'icon.png')
        self.addonFanart = os.path.join(images, 'fanart.jpg')
        self.region = region if regions.valid(region) else regions.current(self.addon)
        self.regionName = self.localLang(regions.REGIONS[self.region]['name'])
        self.router = routing.MediaRouter(self.addon, prefix=self.region)
        self._data = None

    # ------------------------------------------------------------ helpers

    @property
    def data(self):
        if self._data is None:
            self._data = Region(self.profile, self.region)
        return self._data

    def localLang(self, stringId):
        return self.addon.getLocalizedString(stringId) or fallbackString(stringId)

    def note(self, txt, level=None):
        xbmc.log(msg=''.join([ADDON_ID, ' : ', str(txt)]),
                 level=xbmc.LOGINFO if level is None else level)

    def debug(self, txt):
        xbmc.log(msg=''.join([ADDON_ID, ' : ', str(txt)]), level=xbmc.LOGDEBUG)

    def mediaUrl(self, url):
        """Route a stream URL through the region's relay when chosen."""
        return self.router.route(url)

    def url(self, mode, **query):
        query = dict((key, value) for key, value in query.items() if value not in (None, ''))
        query.update({'mode': mode, 'region': self.region})
        return ROOT + '?' + urllib.parse.urlencode(sorted(query.items()))

    def groupName(self, group):
        """LG's category name; its unsorted one is called just "ETC" or "ECC"."""
        return self.localLang(30412) if group == self.data.other else group

    # --------------------------------------------------------- favourites

    def _favouritesPath(self):
        return os.path.join(self.profile, 'favourites.json')

    def favourites(self):
        try:
            with open(self._favouritesPath(), 'r') as handle:
                ids = json.load(handle)
            return [channelId for channelId in ids if isinstance(channelId, str)]
        except (IOError, OSError, ValueError):
            return []

    def toggleFavourite(self, channelId):
        ids = self.favourites()
        added = channelId not in ids
        ids = ids + [channelId] if added else [i for i in ids if i != channelId]
        if not os.path.isdir(self.profile):
            os.makedirs(self.profile)
        with open(self._favouritesPath() + '.tmp', 'w') as handle:
            json.dump(ids, handle)
        os.replace(self._favouritesPath() + '.tmp', self._favouritesPath())
        return added

    # -------------------------------------------------------------- items

    def channelItem(self, channel, now=None):
        """(url, ListItem, isFolder) for a channel with what is on now and next."""
        current, following = self.data.nowNext(channel['id'], now)
        item = xbmcgui.ListItem(channel['name'], offscreen=True)
        still = (current[2].get('icon') if current else '') or ''
        art = {'icon': channel['logo'], 'thumb': channel['logo'], 'clearlogo': channel['logo'],
               'landscape': still, 'fanart': still}
        item.setArt(art)
        # The channel's logo fills the tile until a still covers it; then it
        # moves to the corner.
        item.setProperty('lgc.still', '1' if still else '')
        tag = item.getVideoInfoTag()
        tag.setTitle(channel['name'])
        tag.setGenres([self.groupName(channel['group'])] if channel['group'] else [])
        plot = []
        if current:
            start, stop, programme = current
            item.setLabel2(programme['title'])
            item.setProperty('lgc.now', programme['title'])
            item.setProperty('lgc.when', '%s – %s' % (clock(start), clock(stop)))
            item.setProperty('lgc.progress', str(int(100 * (time.time() - start) / max(1, stop - start))))
            plot.append('[B]%s – %s  %s[/B]' % (clock(start), clock(stop), programme['title']))
            if programme.get('description'):
                plot.append(programme['description'])
        if following:
            start, _, programme = following
            item.setProperty('lgc.next', '%s  %s' % (clock(start), programme['title']))
            plot.append('%s %s  %s' % (self.localLang(30411), clock(start), programme['title']))
        if not plot and channel['description']:
            plot.append(channel['description'])
        tag.setPlot('\n'.join(plot))
        item.setProperty('lgc.group', self.groupName(channel['group']))
        item.setProperty(PROPERTY, json.dumps({'id': channel['id'], 'name': channel['name']}))
        item.setProperty('IsPlayable', 'true')
        return self.url('play', id=channel['id']), item, False
