# -*- coding: utf-8 -*-
"""LG Channels start page: two featured cards over channel rows, all live now."""
import os
import threading
import time

import xbmc
import xbmcgui

from resources.lib import catalog
from resources.lib import context
from resources.lib import live
from resources.lib import nav
from resources.lib import regions
from resources.lib import search

CAROUSEL_INTERVAL = 15.0
FEATURED_INTERVAL = 10.0
ROOT = catalog.ROOT
# The rows below the first: all of LG's groups, in LG's order.
MORE_ROWS = tuple(range(110, 420, 10))
ROWS = (100,) + MORE_ROWS
FEATURED = 10
RETURN_HOME = 'lgc.return.home'


class LgcHome(xbmcgui.WindowXML):
    def __init__(self, *args, **kwargs):
        super(LgcHome, self).__init__(*args, **kwargs)
        self.addon = None
        self.items = []
        self.rowItems = {}
        # Tile images: slot -> their addresses, and the slots that show them.
        self.stills = {}
        self.lit = set(ROWS[:3])
        self.leave = False
        # The navbar page the home loop opens next.
        self.pageRequested = None
        self.switchTo = None
        self.started = False
        self.closed = False
        self.lock = threading.RLock()
        self.windowId = None
        self.nextAdvance = time.monotonic() + CAROUSEL_INTERVAL
        # Featured pair: cards 201/202 show items [index] and [index + 1].
        self.featured = []
        self.featuredIndex = 0
        self.featuredDirection = 1
        self.featuredHeld = False
        self.nextFeatured = time.monotonic() + FEATURED_INTERVAL
        self.focusMoved = False

    def onInit(self):
        with self.lock:
            self.windowId = xbmcgui.getCurrentWindowId()
            self.focusMoved = False
            self.nextAdvance = time.monotonic() + CAROUSEL_INTERVAL
        if self.started:
            return
        # A regular Home start also discards an abandoned navbar return.
        xbmcgui.Window(10000).clearProperty(RETURN_HOME)
        self.started = True
        self.setProperty('lgc.row', '')
        self.setProperty('lgc.region', self.addon.regionName)
        self.setProperty('lgc.fallback', self.addon.addonIcon)
        self.setProperty('lgc.logo', os.path.join(self.addon.homeDir, 'resources', 'images', 'logo.png'))
        self.setProperty('lgc.status', self.addon.localLang(30072) or 'Loading…')
        self.addon.note('LGC-UI window opened (%s)' % self.addon.region)
        # A single load, not a refresh loop; Back remains usable during I/O.
        threading.Thread(target=self.loadRow, daemon=True).start()

    def loadRow(self):
        rows, featured, groups = [], [], []
        try:
            data = self.addon.data
            favourites = [c for c in self.addon.favourites() if c in data.channels]
            groups = [(self.addon.localLang(30402), favourites)] if favourites else []
            groups += [(self.addon.groupName(group), [c for c, ch in data.channels.items() if ch['group'] == group])
                       for group in data.groups()]
            for title, ids in groups[:1]:
                rows.append((title, [self.addon.channelItem(data.channels[c]) for c in ids]))
            # Featured: what the favourites show now, then each group's first
            # channel the guide knows with a picture.
            def pictured(channelId):
                current, _ = data.nowNext(channelId)
                return bool(current and current[2].get('icon'))

            picks = [c for c in favourites if pictured(c)]
            for _, ids in groups:
                picks += [c for c in ids if c not in picks and pictured(c)][:1]
            for channelId in picks[:FEATURED]:
                current, _ = data.nowNext(channelId)
                channel = data.channels[channelId]
                url, item, isFolder = self.addon.channelItem(channel)
                item.setLabel(current[2]['title'])
                featured.append((url, item, isFolder, current[2]['icon'], channel['name'], channel['logo']))
            status = '' if rows else (self.addon.localLang(30073) or 'No channels available.')
        except Exception as err:
            # Data exception messages may contain URLs; log only the type.
            self.addon.note('LGC-UI load failed: ' + type(err).__name__, xbmc.LOGERROR)
            rows = []
            status = self.addon.localLang(30074) or 'Could not load channels.'
        title, items = rows[0] if rows else ('', [])
        with self.lock:
            if self.closed:
                return
            self.items = items
            self.dimRow(100, items)
            self.getControl(100).addItems([item for _, item, _ in items])
            self.setProperty('lgc.row', title)
            if items:
                self.setFocusId(100)
            self.nextAdvance = time.monotonic() + CAROUSEL_INTERVAL
            self.setProperty('lgc.status', status)
            self.addon.note('LGC-UI loaded %d channels' % len(items))
            self.featured = featured
            self.nextFeatured = time.monotonic() + FEATURED_INTERVAL
            self.addon.note('LGC-UI featured loaded: %d items' % len(featured))
            self.showFeatured()
        if not rows:
            return
        # Channels and guide are in memory by now; the other rows only take
        # the time their list items need, one row after the other.
        for slot, (rowTitle, ids) in zip(MORE_ROWS, groups[1:]):
            rowItems = [self.addon.channelItem(data.channels[c]) for c in ids]
            with self.lock:
                if self.closed:
                    return
                self.rowItems[slot] = rowItems
                self.dimRow(slot, rowItems)
                self.getControl(slot).addItems([item for _, item, _ in rowItems])
                self.setProperty('lgc.row%d' % slot, rowTitle)
        self.addon.note('LGC-UI %d more rows' % len(self.rowItems))

    def dimRow(self, slot, items):
        """Remember a row's tile images; take them away unless it is on screen."""
        self.stills[slot] = [item.getArt('landscape') for _, item, _ in items]
        if slot not in self.lit:
            for _, item, _ in items:
                item.setArt({'landscape': ''})

    def lightRows(self, controlId):
        """Tile images for the rows on screen only.

        The guide's stills are up to full HD, 8 MB each once loaded, and Kodi loads
        them for every row of the page, seen or not. All rows together take
        more memory than a small device has.
        """
        at = ROWS.index(controlId) if controlId in ROWS else 0
        with self.lock:
            lit = set(ROWS[max(0, at - 2):at + 3])
            changed, self.lit = lit ^ self.lit, lit
            for slot in sorted(changed):
                items = self.items if slot == 100 else self.rowItems.get(slot) or []
                for (_, item, _), still in zip(items, self.stills.get(slot) or []):
                    item.setArt({'landscape': still if slot in lit else ''})

    def showFeatured(self):
        titles = []
        for card in (0, 1):
            position = self.featuredIndex + card
            _, item, _, art, year, titleArt = (self.featured[position] if position < len(self.featured)
                                               else (None, None, None, '', '', ''))
            titles.append(item.getLabel() if item else '')
            self.setProperty('lgc.featured%d.title' % card, titles[-1])
            self.setProperty('lgc.featured%d.year' % card, year)
            self.setProperty('lgc.featured%d.art' % card, art)
            self.setProperty('lgc.featured%d.titleart' % card, titleArt)
        # Let Kodi cache the one hero the next step brings in (index + 2
        # forward, index - 1 backward), with the same turn as advanceFeatured.
        direction = self.featuredDirection
        if not 0 <= self.featuredIndex + direction <= len(self.featured) - 2:
            direction = -direction
        preload = self.featuredIndex + (2 if direction > 0 else -1)
        if len(self.featured) < 3 or not 0 <= preload < len(self.featured):
            preload = -1
        self.setProperty('lgc.featured.preload', self.featured[preload][3] if preload >= 0 else '')
        if self.featured:
            self.addon.note('LGC-UI featured pair: %d, %s, %s, preload %d' % (
                self.featuredIndex, titles[0], titles[1], preload))

    def onClick(self, controlId):
        with self.lock:
            self.nextAdvance = time.monotonic() + CAROUSEL_INTERVAL
        items = self.items
        if controlId in (201, 202):
            # Featured cards show the current pair; reuse its row action.
            items = self.featured
            position = self.featuredIndex + controlId - 201
            self.addon.note('LGC-UI featured select: card %d / item %d' % (controlId, position))
        elif controlId == 100:
            position = self.getControl(100).getSelectedPosition()
        elif controlId in self.rowItems:
            items = self.rowItems[controlId]
            position = self.getControl(controlId).getSelectedPosition()
        elif controlId == nav.HOME:  # stay here, back to the first row
            self.setFocusId(100)
            return
        elif controlId == nav.REGION:
            self.chooseRegion()
            return
        elif controlId in nav.ALL:
            # The home loop opens it, so this callback returns at once.
            self.pageRequested = controlId
            return
        else:
            return
        if not 0 <= position < len(items):
            return
        url, item, isFolder = items[position][:3]
        self.addon.note('LGC-UI select %d (%s)' % (
            position, 'folder' if isFolder else 'playback'))
        context.play(self.addon, item)

    def chooseRegion(self):
        """Pick a country; Home reopens with its channels."""
        names = [self.addon.localLang(regions.REGIONS[region]['name']) for region in regions.ORDER]
        choice = xbmcgui.Dialog().select(self.addon.localLang(30217), names,
                                         preselect=regions.ORDER.index(self.addon.region))
        if choice < 0 or regions.ORDER[choice] == self.addon.region:
            return
        region = regions.ORDER[choice]
        self.addon.addon.setSetting(regions.CURRENT, region)
        self.addon.note('LGC-UI region %s -> %s' % (self.addon.region, region))
        with self.lock:
            self.switchTo = region
            self.closed = True
            self.close()

    def onAction(self, action):
        with self.lock:
            self.nextAdvance = time.monotonic() + CAROUSEL_INTERVAL
            if action.getId() in (10, 92):  # Parent directory / previous menu
                # The technical root revealed by this BACK is an intentional
                # exit, not another entry for the universal service owner.
                xbmcgui.Window(10000).setProperty(RETURN_HOME, 'exit')
                self.leave = True
                self.closed = True
                self.close()
            # Kodi moves focus between the cards itself and reports it through
            # onFocus first; a LEFT on 201 or RIGHT on 202 that moved nothing
            # pages the pair by one instead.
            elif action.getId() in (1, 2) and not self.focusMoved:  # Left / right
                try:
                    focus = self.getFocusId()
                except RuntimeError:
                    focus = 0
                if (focus, action.getId()) in ((201, 1), (202, 2)):
                    self.manualFeatured(-1 if focus == 201 else 1)
            self.focusMoved = False

    def onFocus(self, controlId):
        self.focusMoved = True
        self.lightRows(controlId)

    def manualFeatured(self, direction):
        # One item per press, no wrap; automatic steps continue this way.
        index = self.featuredIndex + direction
        if not 0 <= index <= len(self.featured) - 2:
            return
        self.featuredIndex = index
        self.featuredDirection = direction
        self.addon.note('LGC-UI featured manual: direction=%+d index=%d' % (direction, index))
        self.showFeatured()

    def advanceIfIdle(self):
        with self.lock:
            if self.closed:
                return
            now = time.monotonic()
            self.advanceFeatured(now)
            # Suspend during loading, dialogs, playback and other windows.
            # Returning always starts a fresh interval; never catch up steps.
            if (len(self.items) < 2 or
                    xbmcgui.getCurrentWindowId() != self.windowId or
                    xbmcgui.getCurrentWindowDialogId() not in (0, 9999) or
                    xbmc.Player().isPlaying() or self.getFocusId() != 100):
                self.nextAdvance = now + CAROUSEL_INTERVAL
                return
            if not self.closed and now >= self.nextAdvance:
                row = self.getControl(100)
                row.selectItem((row.getSelectedPosition() + 1) % len(self.items))
                self.nextAdvance = time.monotonic() + CAROUSEL_INTERVAL

    def advanceFeatured(self, now):
        # Two items are a single pair; there is nothing to move. Pushing the
        # deadline keeps the shared wait at its normal pace while idle.
        if len(self.featured) < 3:
            self.nextFeatured = now + FEATURED_INTERVAL
            return
        try:
            focus = self.getFocusId()
        except RuntimeError:
            focus = 0
        # Hold while a card or the navbar has focus or the window is not in front, then
        # start a full interval; never carry over the remaining time.
        onTop = focus in (201, 202) or focus in nav.ALL  # cards or navbar
        if (onTop or
                xbmcgui.getCurrentWindowId() != self.windowId or
                xbmcgui.getCurrentWindowDialogId() not in (0, 9999) or
                xbmc.Player().isPlaying()):
            if not self.featuredHeld:
                self.featuredHeld = True
                self.addon.note('LGC-UI featured paused: ' + ('focus' if onTop else 'away'))
            self.nextFeatured = now + FEATURED_INTERVAL
            return
        if self.featuredHeld:
            self.featuredHeld = False
            self.nextFeatured = now + FEATURED_INTERVAL
            self.addon.note('LGC-UI featured resumed')
            return
        if now < self.nextFeatured:
            return
        # Ping-pong: one item per step, turning only after the end pair stood.
        if not 0 <= self.featuredIndex + self.featuredDirection <= len(self.featured) - 2:
            self.featuredDirection = -self.featuredDirection
            self.addon.note('LGC-UI featured direction: %+d' % self.featuredDirection)
        self.featuredIndex += self.featuredDirection
        self.nextFeatured = now + FEATURED_INTERVAL
        self.showFeatured()


def openPage(addon, target, idle):
    """Open a navbar page over Home; return (navbar target, abandoned)."""
    if target == nav.LIVE:
        navbar, abandoned = live.showLive(addon, idle)
        # False: the guide could not open; stay where the focus was.
        return (navbar if navbar is not False else None), abandoned
    return search.showSearch(addon, idle)


def showHome(addon, idle=None, cover=None):
    """Run Home until it is left; returns the region to reopen it in, if any."""
    window = LgcHome('LgcHome.xml', addon.homeDir, 'Default', '1080i')
    window.addon = addon
    # A modal cover blocks Home activation. During its closing fade Kodi
    # permits Home underneath it, avoiding a visible technical-root frame.
    if cover is not None:
        cover.close()
    try:
        # This replaces doModal's wait, rather than starting timer threads.
        # Kodi dispatches input callbacks while waitForAbort releases Python.
        window.show()
        monitor = xbmc.Monitor()
        while not window.closed:
            if nav.stopping():
                break
            if idle is not None:
                idle()
            # HOME or a switch to another Kodi section abandons the custom
            # window. Playback windows are allowed because Home must survive
            # underneath them for focus restore.
            current = xbmcgui.getCurrentWindowId()
            if window.windowId and current not in (window.windowId, 12005, 12006):
                addon.note('LGC-UI home abandoned for window %d' % current)
                window.closed = True
                break
            if window.pageRequested and window.windowId:
                target, window.pageRequested = window.pageRequested, None
                navbar, abandoned = openPage(addon, target, idle)
                if abandoned:
                    window.closed = True
                    break
                # Another navbar entry chains on; Home itself means Home.
                if navbar:
                    window.onClick(navbar)
                else:
                    window.setFocusId(100)
                continue
            window.advanceIfIdle()
            delay = max(0.1, min(1.0, min(window.nextAdvance, window.nextFeatured) - time.monotonic()))
            if nav.wait(monitor, delay):
                break
    finally:
        with window.lock:
            if not window.closed:
                window.closed = True
                # Kodi stopping the service waits for it on the GUI thread, which
                # close() needs too; the windows go with Kodi then.
                if not nav.stopping():
                    window.close()
        leave, switchTo = window.leave, window.switchTo
        del window
    if nav.stopping():
        return None
    if switchTo:
        return switchTo
    # close() returns once Kodi shows the previous window again. BACK from
    # Home leaves the add-on: the plugin root it reveals is one step behind it.
    # The root reloads after close(); Back during that load cancels it and
    # goes a level too far. Read readiness atomically, as in the return shim.
    if leave:
        there = 'Window.IsActive(videos) + String.IsEqual(Container.FolderPath,%s)' % ROOT
        ready = there + (' + Integer.IsGreater(Container.NumItems,0) + '
                         '!Window.IsVisible(busydialog) + !Window.IsVisible(busydialognocancel)')
        monitor = xbmc.Monitor()
        deadline = time.monotonic() + 15.0
        while True:
            isReady = xbmc.getCondVisibility(ready)
            if nav.stopping():
                return None
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                addon.note('LGC-UI exit: root readiness timeout')
                return None
            if isReady:
                break
            if not xbmc.getCondVisibility(there) or nav.wait(monitor, min(0.1, remaining)):
                return None
        addon.note('LGC-UI leave')
        xbmc.executebuiltin('Action(Back)')
    return None
