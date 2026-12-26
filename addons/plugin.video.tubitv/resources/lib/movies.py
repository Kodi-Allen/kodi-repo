# -*- coding: utf-8 -*-
"""Tubi Movies window with progressively loaded server-curated rows."""
import threading
import time

import xbmc
import xbmcgui

from resources.lib import context
from resources.lib import rows
from resources.lib import search

ROW_CONTROLS = tuple(range(100, 600, 10))
MOVIE = 'v'


class TubiMovies(xbmcgui.WindowXML):
    def __init__(self, *args, **kwargs):
        super(TubiMovies, self).__init__(*args, **kwargs)
        self.addon = None
        self.rowItems = {}
        self.rows = rows.Rows(self, 'TUBI-MOVIES', 'tubi.movies.row', ROW_CONTROLS, 'movie', (MOVIE,))
        self.navbar = None
        self.relatedRequested = None
        self.closed = False
        self.started = False
        self.windowId = None
        self.startedAt = None
        self.lock = threading.RLock()

    def onInit(self):
        self.windowId = xbmcgui.getCurrentWindowId()
        if self.started:
            return
        self.started = True
        self.startedAt = time.monotonic()
        self.setProperty('tubi.movies.fallback', self.addon.addonIcon)
        self.setProperty('tubi.movies.status', self.addon.localLang(30072) or 'Loading…')
        self.addon.note('TUBI-MOVIES window visible')
        # Keep the navbar responsive while one worker loads the rows. No
        # fan-out: the API route is already the slow part.
        threading.Thread(target=self.loadRows, daemon=True).start()

    def loadRows(self):
        try:
            complete = self.rows.load()
        except Exception as err:
            self.failed('homescreen', err)
            return
        with self.lock:
            if self.closed:
                return
            self.setProperty('tubi.movies.status', '%d movie categories' % len(self.rowItems) if complete else
                             'Some categories could not be loaded.')
        self.addon.note('TUBI-MOVIES %d rows in %.2f s' % (
            len(self.rowItems), time.monotonic() - self.startedAt))
        # The first row in full before the focus gets there from the navbar.
        self.rows.focus(ROW_CONTROLS[0])

    def failed(self, stage, err):
        self.addon.note('TUBI-MOVIES %s failed: %s' % (
            stage, type(err).__name__), xbmc.LOGERROR)
        with self.lock:
            if not self.closed:
                self.setProperty('tubi.movies.status',
                                 self.addon.localLang(30074) or 'Could not load titles.')

    def onClick(self, controlId):
        if controlId in self.rowItems:
            position = self.getControl(controlId).getSelectedPosition()
            items = self.rowItems[controlId]
            if not 0 <= position < len(items):
                return
            url, item, isFolder = items[position][:3]
            if not isFolder:
                self.addon.note('TUBI-MOVIES play row=%d position=%d' % (
                    controlId, position))
                context.play(self.addon, url, item)
        elif controlId == 302:
            if ROW_CONTROLS[0] in self.rowItems:
                self.setFocusId(ROW_CONTROLS[0])
        elif controlId in (301, 303, 304, 305):
            self.navbar = controlId
            self.leave()

    def onFocus(self, controlId):
        self.rows.focus(controlId)

    def onAction(self, action):
        if action.getId() in (10, 92):  # Previous menu / back
            self.leave()
        elif action.getId() in (1, 2) and self.rows.pending:  # Left / right
            try:
                self.rows.moved(self.getFocusId())
            except RuntimeError:
                pass
        elif action.getId() == context.CONTEXT_MENU:
            try:
                focus = self.getFocusId()
            except RuntimeError:
                return
            items = self.rowItems.get(focus) or []
            position = self.getControl(focus).getSelectedPosition() if items else -1
            if 0 <= position < len(items):
                self.relatedRequested = context.show(self.addon, items[position][1])

    def leave(self):
        with self.lock:
            if not self.closed:
                self.closed = True
                self.close()


def showMovies(addon, idle=None):
    """Show Movies over Home; return (navbar target, abandoned)."""
    window = TubiMovies('TubiMovies.xml', addon.homeDir, 'Default', '1080i')
    window.addon = addon
    abandoned = False
    try:
        window.show()
        monitor = xbmc.Monitor()
        while not window.closed:
            if idle is not None:
                idle()
            current = xbmcgui.getCurrentWindowId()
            if window.windowId and current not in (window.windowId, 12005, 12006):
                addon.note('TUBI-MOVIES abandoned for window %d' % current)
                window.closed = abandoned = True
                break
            if window.relatedRequested:
                related, window.relatedRequested = window.relatedRequested, None
                navbar, abandoned = search.showSearch(addon, idle, related=related)
                if abandoned:
                    window.closed = True
                    break
                # Another navbar page closes this one; its own entry stays here.
                if navbar and navbar != 302:
                    window.navbar = navbar
                    window.leave()
                continue
            if monitor.waitForAbort(0.1):
                break
    finally:
        window.leave()
        navbar = window.navbar
        del window
    return navbar, abandoned
