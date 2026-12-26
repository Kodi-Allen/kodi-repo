# -*- coding: utf-8 -*-
"""Playback and the context key for the custom windows.

Joyn keeps no watch history for anonymous sessions, so resuming is left to
Kodi, which remembers it for the title's plugin address.
"""
import urllib.parse

import xbmc

from resources.lib import handover, player
from resources.lib.joyn_api import LIVE, VOD

CONTEXT_MENU = 117


def play(addon, url, title=None):
    """Play the title or channel a plugin address stands for."""
    query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    kind = LIVE if query.get('mode') == 'live' else VOD
    handover.prepare(url, lambda: player.stream(addon, query.get('id'), kind, videoId=query.get('video'),
                                                title=title), addon.note)
    xbmc.executebuiltin('PlayMedia("%s")' % url)
