# -*- coding: utf-8 -*-
"""Poster rows that open at once and fetch the rest near the focus.

Tubi's home answer already carries the first ten titles of every row, so a
whole page stands after two requests. The rest of a category is fetched when
the focus reaches the row or the one above it. That is one request for the
200 titles most categories stop at; the few longer ones go on when the
selection gets near the end of what the row shows.
"""
import threading
import time

import xbmc

from resources.lib import context
from resources.lib.tubi_api import HOME_GROUP_ALL, ROW_TITLES

TITLES = ('v', 's')
# Titles left to the right of the selection when the next page is fetched.
MARGIN = 50


class Rows(object):
    """Fills a window's row lists; the window keeps lock, closed and rowItems."""

    def __init__(self, window, tag, prefix, slots, contentMode=None, types=TITLES):
        self.window = window
        self.tag = tag
        self.prefix = prefix
        self.slots = slots
        self.contentMode = contentMode
        self.types = types
        self.rowIds = {}      # slot -> category id
        self.known = {}       # slot -> ids of the titles it shows
        self.pending = {}     # slots that may hold more titles -> cursor to go on from
        self.near = []        # slots to fetch for, the one under the focus first
        self.busy = False
        # Filling a row while the page is built would only hold up the others.
        self.loading = True

    def note(self, text, *level):
        self.window.addon.note('%s %s' % (self.tag, text), *level)

    def build(self, contents, known):
        """List items for the playable titles that are not in known yet."""
        items = []
        for content in contents:
            if self.window.closed:
                break
            contentId = str(content.get('id'))
            # Anything without a poster or of another type would not open.
            if (content.get('type') not in self.types or not content.get('posterarts') or
                    contentId in known):
                continue
            known.add(contentId)
            context.addContent(self.window.addon, content, items)
            if self.contentMode == 'tv':
                # Every title here is a series; show it without the suffix.
                items[-1][1].setLabel(content.get('title') or '')
        return items

    def register(self, slot, rowId, items, known, more=True):
        self.rowIds[slot] = rowId
        self.known[slot] = known
        self.window.rowItems[slot] = items
        if more:
            self.pending[slot] = 0

    def load(self, skip=()):
        """Show every row of the page; False when only the first ones came."""
        try:
            return self.loadAll(skip)
        finally:
            self.loading = False

    def loadAll(self, skip):
        rows, cursor = self.window.addon.api.homescreen(contentMode=self.contentMode)
        self.show(rows, skip)
        if cursor and not self.window.closed:
            try:
                more, _ = self.window.addon.api.homescreen(cursor, HOME_GROUP_ALL, self.contentMode)
            except Exception as err:
                # API exception messages may contain URLs; log only the type.
                self.note('remaining rows failed: ' + type(err).__name__, xbmc.LOGERROR)
                return False
            self.show(more, skip)
        return True

    def show(self, rows, skip=()):
        for row in rows:
            rowId = row.get('id') or row.get('slug')
            # A row the server lists twice is shown once.
            if rowId in skip or rowId in self.rowIds.values():
                continue
            slot = next((s for s in self.slots if s not in self.rowIds), None)
            if slot is None:
                self.note('no slot left for row %s' % rowId)
                return
            known = set()
            items = self.build(row.get('titles') or [], known)
            if not items:
                continue
            with self.window.lock:
                if self.window.closed:
                    return
                self.register(slot, rowId, items, known)
                self.window.getControl(slot).addItems([item for _, item, _ in items])
                self.window.setProperty('%s%d' % (self.prefix, slot), row.get('title') or '')

    def due(self, slot):
        """Whether a row should have more titles than it shows by now."""
        if slot not in self.pending:
            return False
        return (self.pending[slot] == 0 or
                self.window.getControl(slot).getSelectedPosition() >= len(self.window.rowItems[slot]) - MARGIN)

    def focus(self, controlId):
        """Fill the row under the focus and the one below it."""
        if self.loading or controlId not in self.rowIds:
            return
        with self.window.lock:
            if self.window.closed:
                return
            order = sorted(self.rowIds)
            at = order.index(controlId)
            # Only the latest position counts; rows scrolled past are left.
            self.near = [slot for slot in order[at:at + 2] if self.due(slot)]
            if not self.near or self.busy:
                return
            self.busy = True
        threading.Thread(target=self.fill, daemon=True).start()

    def moved(self, controlId):
        """The selection moved within a row; long ones may have to go on."""
        if self.pending.get(controlId):
            self.focus(controlId)

    def fill(self):
        while True:
            with self.window.lock:
                if self.window.closed or not self.near:
                    self.busy = False
                    return
                slot = self.near.pop(0)
            if not self.due(slot):  # filled since the focus asked for it
                continue
            try:
                self.fetch(slot)
            except Exception as err:
                # The row keeps what it shows and is asked for again next time.
                self.note('row %s failed: %s' % (self.rowIds[slot], type(err).__name__), xbmc.LOGERROR)

    def fetch(self, slot):
        """Add the next page of a category to its row."""
        started = time.monotonic()
        contents, cursor = self.window.addon.api.container(
            self.rowIds[slot], cursor=self.pending[slot], contentMode=self.contentMode, size=ROW_TITLES)
        fetched = time.monotonic()
        items = self.build(contents, self.known[slot])
        with self.window.lock:
            if self.window.closed:
                return
            if cursor is None:
                del self.pending[slot]
            else:
                self.pending[slot] = cursor
            if items:
                self.window.rowItems[slot].extend(items)
                control = self.window.getControl(slot)
                # Kodi binds the longer list from its start; stay on the title.
                position = control.getSelectedPosition()
                control.addItems([item for _, item, _ in items])
                if position > 0:
                    control.selectItem(position)
        self.note('row %d: %s, %d titles, fetched in %.2f s, shown in %.2f s' % (
            slot, self.rowIds[slot], len(self.window.rowItems[slot]),
            fetched - started, time.monotonic() - fetched))
