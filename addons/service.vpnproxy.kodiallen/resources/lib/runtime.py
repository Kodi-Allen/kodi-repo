# -*- coding: utf-8 -*-
"""The service: watches Kodi and gives the router its decisions."""

import json
import os
import threading
import time
from collections import deque

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from . import config, environment, source, upstream
from .activity import Activity
from .router import Router

PORT = 18765
START_DELAY = 10     # services that start with Kodi keep the normal connection for good
POLL = 0.5
STATUS = 'vpnproxy.status'
PLUGIN = 'plugin://'
FOCUSED = 'ListItem.FolderPath'
CONTAINER = 'Container.PluginName'
PLAYING = 'Player.FilenameAndPath'


def info_labels(*names):
    """Read info labels without blocking the Python of all other add-ons.

    xbmc.getInfoLabel() waits for Kodi's graphics lock while it holds the Python
    lock. If Kodi's main thread holds the graphics lock and needs Python, for
    example while stopping add-ons, both wait forever. JSON-RPC releases Python.
    """
    answer = json.loads(xbmc.executeJSONRPC(json.dumps(
        {'jsonrpc': '2.0', 'id': 1, 'method': 'XBMC.GetInfoLabels', 'params': {'labels': names}})))
    result = answer.get('result') or {}
    return [result.get(name) or '' for name in names]


def config_path(addon):
    return os.path.join(xbmcvfs.translatePath(addon.getAddonInfo('profile')), 'config.json')


class Watcher(xbmc.Player):
    def __init__(self, changed):
        super().__init__()
        self._changed = changed

    def onPlayBackStarted(self):
        self._changed()

    onAVStarted = onPlayBackStopped = onPlayBackEnded = onPlayBackError = onPlayBackStarted


class Service(object):
    def __init__(self):
        self.addon = xbmcaddon.Addon()
        self.id = self.addon.getAddonInfo('id')
        self.path = config_path(self.addon)
        self.monitor = xbmc.Monitor()
        self.activity = Activity()
        self.data = config.empty()
        self.stamp = None
        self.native = False
        self.events = deque(maxlen=20)
        self.warned = {}
        self.lock = threading.Lock()
        self.router = None
        self.player = None

    def log(self, text, level=xbmc.LOGINFO):
        xbmc.log('[%s] %s' % (self.id, text), level)

    # --- decisions, called from the router's threads -------------------------

    def choose(self, host, tunnel, native):
        if upstream.is_local(host):
            return None, None
        data = self.data
        routes = data['routes'] if data['enabled'] else {}
        addon = None
        if not native:
            waiting = sorted(source.waiting_addons(tunnel, self.id))
            if waiting:
                routed = [name for name in waiting if name in routes]
                recent = self.activity.recent()
                addon = recent if recent in waiting else (routed or waiting)[0]
                if addon in routes:
                    self.activity.used(addon)
                    self.switch_native()
        addon = addon or self.activity.current()
        if addon not in routes:
            return addon, None
        profile = config.profile(data, routes[addon])
        if profile is None:
            raise upstream.ProxyError('profile is missing')
        return addon, profile

    def report(self, addon, host, profile, error):
        if profile is None and error is None:
            self.log('%s -> %s direct' % (addon, host), xbmc.LOGDEBUG)
            return
        name = profile['name'] if profile else ''
        self.events.append({'time': time.strftime('%H:%M:%S'), 'addon': addon or '', 'host': host,
                            'profile': name, 'error': str(error) if error else ''})
        if error is None:
            self.log('%s -> %s via %s' % (addon, host, name), xbmc.LOGDEBUG)
            return
        self.log('%s -> %s via %s failed: %s' % (addon, host, name or 'direct', error), xbmc.LOGWARNING)
        if isinstance(error, upstream.ProxyError) and time.time() - self.warned.get(name, 0) > 60:
            self.warned[name] = time.time()
            xbmcgui.Dialog().notification(self.addon.getAddonInfo('name'),
                                          self.addon.getLocalizedString(32050) % (name or '?'),
                                          xbmcgui.NOTIFICATION_WARNING, 5000)

    # --- watching Kodi -------------------------------------------------------

    def reload(self):
        try:
            stamp = os.stat(self.path).st_mtime_ns
        except OSError:
            stamp = None
        if stamp == self.stamp:
            return
        try:
            self.data = config.load(self.path) if stamp else config.empty()
            self.stamp = stamp
        except (OSError, ValueError) as error:
            self.log('config not readable: %s' % error, xbmc.LOGERROR)

    def switch_native(self):
        with self.lock:
            wanted = self.data['enabled'] and self.activity.current() in self.data['routes']
            if wanted != self.native:
                environment.set_native(self.address if wanted else None)
                self.native = wanted

    def watch_player(self):
        # While a file opens, Kodi says "playing" but has no path yet. That still
        # counts as not playing: the first requests belong to the plug-in used last.
        key = None
        if self.player.isPlaying():
            key = info_labels(PLAYING)[0]
            if not key:
                try:
                    key = self.player.getPlayingFile()
                except RuntimeError:
                    pass
        self.activity.playing(key or None)
        self.switch_native()

    def watch_window(self):
        focused, container = info_labels(FOCUSED, CONTAINER)
        if focused.startswith(PLUGIN):
            self.activity.used(focused[len(PLUGIN):].partition('/')[0])
        elif container:
            self.activity.used(container)
        elif focused and 10700 <= xbmcgui.getCurrentWindowId() < 10800:
            self.activity.left()   # live TV

    def publish(self):
        xbmcgui.Window(10000).setProperty(STATUS, json.dumps(
            {'port': self.router.port, 'player': self.activity.current() if self.native else None,
             'events': list(self.events)}))

    # --- life cycle ----------------------------------------------------------

    def run(self):
        if environment.foreign_proxy():
            self.log('the system already uses a proxy, doing nothing', xbmc.LOGWARNING)
            return
        if self.monitor.waitForAbort(START_DELAY):
            return
        self.reload()
        self.router = Router(self.choose, self.report, PORT)
        self.address = 'http://127.0.0.1:%d' % self.router.port
        self.router.start()
        self.player = Watcher(self.watch_player)
        # Adding the names once here makes room for them; later switching does not
        # have to move the environment while the player reads it.
        environment.set_native(self.address)
        environment.set_native(None)
        self.log('router on port %d' % self.router.port)
        active = False
        try:
            while True:
                self.reload()
                wanted = bool(self.data['enabled'] and self.data['routes'])
                if wanted != active:
                    environment.set_python(self.address if wanted else None)
                    active = wanted
                if active:
                    self.watch_window()
                    self.watch_player()
                else:
                    self.switch_native()
                self.publish()
                if self.monitor.waitForAbort(POLL):
                    break
        finally:
            environment.set_python(None)
            environment.set_native(None)
            self.router.stop()
            xbmcgui.Window(10000).clearProperty(STATUS)
            self.log('stopped')
