# -*- coding: utf-8 -*-
"""Playback and the context key for the custom windows."""
import json

from resources.lib import catalog
from resources.lib import player

CONTEXT_MENU = 117


def play(addon, item):
    """Play the channel a tile stands for."""
    return player.start(addon, json.loads(item.getProperty(catalog.PROPERTY))['id'])
