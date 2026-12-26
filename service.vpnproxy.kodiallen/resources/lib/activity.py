# -*- coding: utf-8 -*-
"""Which add-on do Kodi's own requests (player, pictures) belong to?

Requests from Kodi itself carry no add-on. While something plays, they belong
to the playing item. Otherwise they belong to the plug-in used last, for a
short time, so the player's first request already takes the right way.
"""

import threading
import time

RECENT = 30


class Activity(object):
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._recent = (None, 0)
        self._playing = None     # key of the playing item, None if nothing plays
        self._play_addon = None

    def used(self, addon):
        with self._lock:
            self._recent = (addon, self._clock())

    def left(self):
        """The user is in a part of Kodi that belongs to no plug-in."""
        with self._lock:
            self._recent = (None, 0)

    def recent(self):
        addon, when = self._recent
        return addon if addon and self._clock() - when < RECENT else None

    def playing(self, key):
        """key: path of the playing item or None."""
        with self._lock:
            if key == self._playing:
                return
            self._playing = key
            if key is None:
                self._play_addon = None
            elif key.startswith('plugin://'):
                self._play_addon = key[9:].partition('/')[0]
            elif key.startswith(('http://', 'https://')):
                self._play_addon = self.recent()   # path already resolved by the plug-in
            else:
                self._play_addon = None

    def current(self):
        with self._lock:
            return self._play_addon if self._playing is not None else self.recent()
