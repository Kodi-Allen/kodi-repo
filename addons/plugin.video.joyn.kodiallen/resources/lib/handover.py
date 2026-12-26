# -*- coding: utf-8 -*-
"""Hand a prepared stream from the add-on's windows to its plugin route.

Kodi plays a title through the plugin address, which keeps resume points,
watched marks and scrobblers working. That starts a second Python program,
and on a small device its imports, session and lookups take several seconds.
The interface has all of that ready, so it looks the stream up itself while
the plugin program starts; default.py asks here first and only passes it on.
"""
import json
import sys
import threading
import time
import urllib.parse

import xbmc
import xbmcgui
import xbmcplugin

OFFER = 'plugin.video.joyn.kodiallen.handover'
VALID = 60


class _Tag(object):
    def __init__(self, calls):
        self.calls = calls

    def __getattr__(self, name):
        if not name.startswith('set'):
            raise AttributeError(name)
        return lambda *args: self.calls.append(['tag', name, args])


class Stream(object):
    """Records the setter calls for a ListItem, so another process can repeat them."""

    def __init__(self, label='', path=''):
        self.label, self.path, self.calls = label, path, []

    def __getattr__(self, name):
        if not name.startswith('set'):
            raise AttributeError(name)
        return lambda *args: self.calls.append(['item', name, args])

    def getVideoInfoTag(self):
        return _Tag(self.calls)

    def dump(self):
        return {'label': self.label, 'path': self.path, 'calls': self.calls}


def listItem(data):
    item = xbmcgui.ListItem(data['label'], path=data['path'], offscreen=True)
    for target, name, args in data['calls']:
        getattr(item if target == 'item' else item.getVideoInfoTag(), name)(*args)
    return item


def answer(handle, stream):
    """Tell Kodi's plugin route the outcome: a Stream, or None for no playback."""
    if stream is None:
        xbmcplugin.setResolvedUrl(handle, False, xbmcgui.ListItem(offscreen=True))
        return False
    xbmcplugin.setResolvedUrl(handle, True, listItem(stream.dump() if isinstance(stream, Stream) else stream))
    return True


def _same(first, second):
    return [urllib.parse.parse_qs(urllib.parse.urlsplit(url).query) for url in (first, second)]


def _read():
    try:
        return json.loads(xbmcgui.Window(10000).getProperty(OFFER) or '{}')
    except ValueError:
        return {}


def prepare(url, lookUp, note):
    """Look the stream for a plugin address up in the background and offer it.

    lookUp returns a Stream, or None after telling the viewer why it does not
    play. Call right before starting playback of the address.
    """
    window, offer = xbmcgui.Window(10000), {'url': url, 'time': time.time()}
    window.setProperty(OFFER, json.dumps(offer))

    def work():
        try:
            stream = lookUp()
            result = dict(offer, done=True, stream=stream.dump() if stream is not None else None)
        except Exception as err:
            # The plugin route then looks the stream up itself. Exception
            # messages may contain URLs; log only the type.
            note('stream not prepared: %s' % type(err).__name__, xbmc.LOGWARNING)
            result = None
        if _read().get('time') == offer['time']:       # not replaced by a later start
            if result is None:
                window.clearProperty(OFFER)
            else:
                window.setProperty(OFFER, json.dumps(result))

    threading.Thread(target=work, daemon=True).start()


def take():
    """In the plugin program: pass a prepared stream on. True when that answered Kodi."""
    if len(sys.argv) < 3 or not sys.argv[2][1:] or int(sys.argv[1]) < 0:
        return False
    monitor = xbmc.Monitor()
    while True:
        offer = _read()
        wanted, offered = _same(sys.argv[0] + sys.argv[2], offer.get('url') or '')
        if wanted != offered or not 0 <= time.time() - offer['time'] < VALID:
            return False
        if offer.get('done'):
            xbmcgui.Window(10000).clearProperty(OFFER)
            answer(int(sys.argv[1]), offer['stream'])
            return True
        if monitor.waitForAbort(0.05):
            return False
