# -*- coding: utf-8 -*-
"""Resolve an LG channel into an HLS list item.

inputstream.adaptive plays the stream address of the channel. In relay mode
the address goes to the region's relay, which fetches every playlist and
segment through its own network exit.
"""
import threading
import urllib.parse

import requests
import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin

from resources.lib.data import DataError

MANIFEST_TYPE_DETECTED_SINCE = 21


def inputstreamMajor():
    try:
        return int(xbmcaddon.Addon('inputstream.adaptive').getAddonInfo('version').split('.')[0])
    except Exception:
        return 0


def refused(url, headers):
    """Whether the provider turns this connection away, most often because of its country."""
    try:
        with requests.get(url, headers=headers, timeout=6, stream=True) as response:
            return response.status_code in (401, 403, 451)
    except requests.RequestException:
        return False              # let the player try and report


def streamItem(addon, channelId):
    """The channel as a playable list item; None after telling the viewer why not."""
    try:
        channel = addon.data.channels.get(channelId)
    except DataError as err:
        channel = None
        addon.note('channel data unavailable: %s' % err, xbmc.LOGWARNING)
    if channel is None:
        xbmcgui.Dialog().notification(addon.addonName, addon.localLang(30301), xbmcgui.NOTIFICATION_WARNING)
        return None
    source = addon.data.playUrl(channelId)
    stream = addon.mediaUrl(source)
    if stream == source and refused(source, addon.data.headers):
        addon.note('refused here: %s (%s)' % (channelId, channel['name']), xbmc.LOGWARNING)
        xbmcgui.Dialog().notification(channel['name'], addon.localLang(30302),
                                      xbmcgui.NOTIFICATION_WARNING, 6000)
        return None
    item = xbmcgui.ListItem(channel['name'], path=stream, offscreen=True)
    item.getVideoInfoTag().setTitle(channel['name'])
    item.setArt({'icon': channel['logo'], 'thumb': channel['logo']})
    item.setMimeType('application/vnd.apple.mpegurl')
    item.setContentLookup(False)
    item.setProperty('inputstream', 'inputstream.adaptive')
    headers = urllib.parse.urlencode(addon.data.headers)
    if headers:
        item.setProperty('inputstream.adaptive.manifest_headers', headers)
        item.setProperty('inputstream.adaptive.stream_headers', headers)
    if inputstreamMajor() < MANIFEST_TYPE_DETECTED_SINCE:
        item.setProperty('inputstream.adaptive.manifest_type', 'hls')
    addon.note('playing %s (%s, %s)' % (channelId, channel['name'], 'relay' if stream != source else 'direct'))
    return item


def resolve(addon, handle, channelId):
    """Answer Kodi's plugin route: classic folders, favourites, Kodi TV."""
    item = streamItem(addon, channelId)
    xbmcplugin.setResolvedUrl(handle, item is not None, item or xbmcgui.ListItem(offscreen=True))
    return item is not None


_starting = threading.Lock()


def start(addon, channelId):
    """Play from the add-on's own windows.

    The interface already runs and has the channels in memory. Going through
    the plugin route instead would make Kodi start a second Python program
    first, which takes about ten seconds on a small device. One start at a
    time: a second press while a channel opens is ignored.
    """
    if not _starting.acquire(False):
        return False

    def work():
        try:
            item = streamItem(addon, channelId)
            if item is not None:
                xbmc.Player().play(item.getPath(), item)
        except Exception as err:
            # Exception messages may contain URLs; log only the type.
            addon.note('start failed: %s' % type(err).__name__, xbmc.LOGERROR)
        finally:
            _starting.release()

    threading.Thread(target=work, daemon=True).start()
    return True
