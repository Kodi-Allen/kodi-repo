# -*- coding: utf-8 -*-
"""Joyn's Series, Movies and Shows pages: their own rows, in their order.

Each page is one of Joyn's landing pages (/serien, /filme, /shows) with
the rows Joyn curates there. Rows load in a worker so the navbar stays
responsive; a row without posters is skipped, not shown empty.
"""
import threading
import time

import xbmc
import xbmcgui

from resources.lib import context
from resources.lib import nav
from resources.lib import series

ROW_CONTROLS = tuple(range(100, 420, 10))


class JoynPage(xbmcgui.WindowXML):
    def __init__(self, *args, **kwargs):
        super(JoynPage, self).__init__(*args, **kwargs)
        self.addon = None
        self.entry = None
        self.landing = None     # (path, title) of a page opened from a tile
        self.rowItems = {}
        self.navbar = None
        self.seriesRequested = None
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
        if self.landing:
            path, heading = self.landing
        else:
            path, heading = nav.PAGES[self.entry]
            heading = self.addon.localLang(heading) or ''
        self.setProperty('joyn.page.entry', str(self.entry))
        self.setProperty('joyn.page.heading', heading.upper())
        self.setProperty('joyn.page.region', self.addon.regionName)
        self.setProperty('joyn.page.fallback', self.addon.addonIcon)
        self.setProperty('joyn.page.status', self.addon.localLang(30072) or 'Loading…')
        # The XML's default focus is Series; Movies and Shows start on their own entry.
        self.setFocusId(self.entry)
        self.addon.note('JOYN-PAGE %s visible' % path)
        threading.Thread(target=self.loadRows, args=(path, heading), daemon=True).start()

    def loadRows(self, path, heading):
        # A page opened from a tile already carries the tile's name on top.
        heroTitle = (self.addon.localLang(30078) or 'Highlights') if self.landing else heading
        used = 0
        try:
            for row in self.addon.eachRow(self.addon.page(path), heroTitle=heroTitle):
                if not self.addRow(used, row, heroTitle):
                    break
                used += 1
            self.addon.note('JOYN-PAGE %s: %d rows in %.2f s' % (path, used, time.monotonic() - self.startedAt))
            if self.landing and not path.startswith('/collections/'):
                # A channel's library follows; the rows above are usable meanwhile.
                count = 0
                for row in self.addon.libraryRows(path, len(ROW_CONTROLS) - used):
                    if not self.addRow(used, row, heroTitle):
                        break
                    used += 1
                    count += len(row[2])
                self.addon.note('JOYN-PAGE %s: library of %d in %.2f s' % (
                    path, count, time.monotonic() - self.startedAt))
        except Exception as err:
            # API exception messages may contain URLs; log only the type.
            self.addon.note('JOYN-PAGE %s failed: %s' % (path, type(err).__name__), xbmc.LOGERROR)
            with self.lock:
                if not self.closed:
                    self.setProperty('joyn.page.status', self.addon.localLang(30074) or 'Could not load titles.')
            return
        with self.lock:
            if self.closed:
                return
            self.setProperty('joyn.page.status', (self.addon.localLang(30076) % used) if used else
                             (self.addon.localLang(30073) or 'No titles available.'))

    def addRow(self, used, row, fallback):
        """Show a row in the next free slot; False once there is none."""
        title, _, items = row
        with self.lock:
            if self.closed or used >= len(ROW_CONTROLS):
                return False
            controlId = ROW_CONTROLS[used]
            self.rowItems[controlId] = items
            self.getControl(controlId).addItems([item for _, item, _ in items])
            self.setProperty('joyn.page.row%d' % controlId, title or fallback)
            if self.landing and not used:
                self.setFocusId(controlId)
            return True

    def onClick(self, controlId):
        if controlId in self.rowItems:
            position = self.getControl(controlId).getSelectedPosition()
            items = self.rowItems[controlId]
            if not 0 <= position < len(items):
                return
            url, item, isFolder = items[position]
            if isFolder:
                # The series opens above this page, which stays as it is.
                self.seriesRequested = (url, item)
            else:
                self.addon.note('JOYN-PAGE play row=%d position=%d' % (controlId, position))
                context.play(self.addon, url, item.getVideoInfoTag().getTitle())
        elif controlId == self.entry and not self.landing:
            if ROW_CONTROLS[0] in self.rowItems:
                self.setFocusId(ROW_CONTROLS[0])
        elif controlId in nav.ALL:
            self.navbar = controlId
            self.leave()

    def onAction(self, action):
        if action.getId() in (10, 92):  # Previous menu / back
            self.leave()

    def leave(self):
        with self.lock:
            if not self.closed:
                self.closed = True
                self.close()


def showPage(addon, entry, idle=None, landing=None):
    """Show a catalogue page over Home; return (navbar target, abandoned).

    A landing (path, title) shows that page instead of the navbar entry's own.
    """
    window = JoynPage('JoynPage.xml', addon.homeDir, 'Default', '1080i')
    window.addon = addon
    window.entry = entry
    window.landing = landing
    abandoned = False
    try:
        window.show()
        monitor = xbmc.Monitor()
        while not window.closed:
            if nav.stopping():
                break
            if idle is not None:
                idle()
            current = xbmcgui.getCurrentWindowId()
            if window.windowId and current not in (window.windowId, 12005, 12006):
                addon.note('JOYN-PAGE abandoned for window %d' % current)
                window.closed = abandoned = True
                break
            if window.seriesRequested:
                url, item = window.seriesRequested
                window.seriesRequested = None
                if series.showSeries(addon, url, item, idle):
                    window.closed = abandoned = True
                    break
                continue
            if nav.wait(monitor, 0.1):
                break
    finally:
        # Kodi stopping the service waits for it on the GUI thread, which
        # close() needs too; the windows go with Kodi then.
        if nav.stopping():
            window.closed = True
        else:
            window.leave()
        navbar = window.navbar
        del window
    return navbar, abandoned
