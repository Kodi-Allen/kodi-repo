"""The poster rows of Home, Movies and TV Shows: every row at once, the rest
of a category near the focus."""
import os
import sys
import threading
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_rc  # noqa: E402  (its Kodi stand-ins)
from resources.lib import tubi_api  # noqa: E402  (no Kodi imports)


def film(number, kind='v', poster=True):
    return {'id': str(number), 'type': kind, 'title': 'T%s' % number,
            'posterarts': ['https://img/%s' % number] if poster else []}


def row(rowId, titles, title=None):
    return {'id': rowId, 'title': title or rowId.title(), 'titles': titles, 'children': [t['id'] for t in titles]}


class Control(object):
    def __init__(self):
        self.items, self.position, self.selected = [], 0, []

    def addItems(self, items):
        # Kodi binds the whole list again and starts at the first item.
        self.items.extend(items)
        self.position = 0

    def getSelectedPosition(self):
        return self.position

    def selectItem(self, position):
        self.position = position
        self.selected.append(position)


class Api(object):
    def __init__(self, groups, categories):
        self.groups, self.categories, self.asked = groups, categories, []

    def homescreen(self, cursor=0, size=7, contentMode=None):
        answer = self.groups[1 if cursor else 0]
        if isinstance(answer, Exception):
            raise answer
        return answer, (7 if not cursor and len(self.groups) > 1 else None)

    def container(self, containerId, cursor=0, contentMode=None, size=50):
        self.asked.append(containerId)
        answer = self.categories[containerId]
        if isinstance(answer, Exception):
            raise answer
        end = cursor + size
        return answer[cursor:end], (end if len(answer) > end else None)


class Window(object):
    def __init__(self, api):
        self.addon = types.SimpleNamespace(api=api, note=lambda *a: None)
        self.lock, self.closed, self.rowItems = threading.RLock(), False, {}
        self.controls, self.properties = {}, {}

    def getControl(self, controlId):
        return self.controls.setdefault(controlId, Control())

    def setProperty(self, key, value):
        self.properties[key] = value


class Now(object):
    """Runs the worker where it is started, so the tests need no waiting."""

    def __init__(self, target, daemon=None):
        self.target = target

    def start(self):
        self.target()


class RowsTest(unittest.TestCase):
    def setUp(self):
        stubs = test_rc.kodiStubs(test_rc.Settings())
        context, = test_rc.isolated(stubs, 'context')
        self.ListItem = stubs['xbmcgui'].ListItem
        with mock.patch.dict(sys.modules, dict(stubs, **{'resources.lib.context': context})):
            sys.modules.pop('resources.lib.rows', None)
            from resources.lib import rows
        self.addCleanup(sys.modules.pop, 'resources.lib.rows', None)
        for patch in (mock.patch.object(rows.context, 'addContent', self.addContent),
                      mock.patch.object(rows.threading, 'Thread', Now)):
            patch.start()
            self.addCleanup(patch.stop)
        self.rows = rows

    def addContent(self, addon, content, items):
        suffix = ' (Series)' if content['type'] == 's' else ''
        items.append((content['id'], self.ListItem(content['title'] + suffix), content['type'] == 's'))
        return items

    def make(self, groups, categories=None, slots=(110, 120, 130), **kwargs):
        window = Window(Api(groups, categories or {}))
        return window, self.rows.Rows(window, 'TEST', 'test.row', slots, **kwargs)

    @staticmethod
    def ids(window, slot):
        return [url for url, _, _ in window.rowItems[slot]]

    def test_all_rows_stand_without_asking_for_a_category(self):
        window, rows = self.make([[row('featured', [film(1)]), row('drama', [film(1), film(2)])],
                                  [row('drama', [film(1)]), row('live', [film(9, 'l')]), row('horror', [film(3, 's')])]])
        self.assertTrue(rows.load(skip=('featured',)))
        self.assertEqual({'test.row110': 'Drama', 'test.row120': 'Horror'}, window.properties)
        self.assertEqual(['1', '2'], self.ids(window, 110))
        self.assertEqual([], window.addon.api.asked)

    def test_the_first_rows_stay_when_the_others_fail(self):
        window, rows = self.make([[row('drama', [film(1)])], tubi_api.TubiApiError('down')])
        self.assertFalse(rows.load())
        self.assertEqual([110], list(window.rowItems))

    def test_more_rows_than_lists_is_no_error(self):
        window, rows = self.make([[row('r%d' % n, [film(n)]) for n in range(5)]])
        self.assertTrue(rows.load())
        self.assertEqual([110, 120, 130], list(window.rowItems))

    def test_the_focus_fills_its_row_and_the_next_one_only(self):
        full = [film(n) for n in range(1, 201)]
        window, rows = self.make([[row(name, full[:10]) for name in ('a', 'b', 'c')]],
                                 {'a': full, 'b': full[:30], 'c': full})
        rows.load()
        rows.focus(110)
        self.assertEqual(['a', 'b'], window.addon.api.asked)
        self.assertEqual([str(n) for n in range(1, 201)], self.ids(window, 110))
        self.assertEqual(30, len(window.getControl(120).items))
        self.assertEqual(10, len(self.ids(window, 130)))
        rows.focus(110)
        self.assertEqual(2, len(window.addon.api.asked))

    def test_a_long_category_goes_on_near_its_end(self):
        full = [film(n) for n in range(1, 451)]
        window, rows = self.make([[row('a', full[:10])]], {'a': full})
        rows.load()
        rows.focus(110)
        window.getControl(110).position = 100
        rows.moved(110)
        self.assertEqual(200, len(self.ids(window, 110)))
        for position, length in ((150, 400), (399, 450), (449, 450)):
            window.getControl(110).position = position
            rows.moved(110)
            self.assertEqual(length, len(self.ids(window, 110)))
            self.assertEqual(position, window.getControl(110).position)
        self.assertEqual([str(n) for n in range(1, 451)], self.ids(window, 110))
        self.assertEqual(3, len(window.addon.api.asked))

    def test_no_row_is_filled_while_the_page_is_built(self):
        window, rows = self.make([[row('a', [film(1)])], [row('b', [film(2)])]], {'a': [film(1), film(3)]})
        original = window.addon.api.homescreen

        def homescreen(*args, **kwargs):
            rows.focus(110)
            return original(*args, **kwargs)
        window.addon.api.homescreen = homescreen
        rows.load()
        self.assertEqual([], window.addon.api.asked)
        rows.focus(110)
        self.assertEqual('a', window.addon.api.asked[0])

    def test_the_selected_title_stays_selected(self):
        full = [film(n) for n in range(1, 60)]
        window, rows = self.make([[row('a', full[:10])]], {'a': list(reversed(full))})
        rows.load()
        window.getControl(110).position = 4
        rows.focus(110)
        self.assertEqual([4], window.getControl(110).selected)
        self.assertEqual('5', self.ids(window, 110)[4])
        self.assertEqual(59, len(set(self.ids(window, 110))))
        self.assertEqual(len(window.rowItems[110]), len(window.getControl(110).items))

    def test_a_row_focused_again_while_it_loads_is_fetched_once(self):
        window, rows = self.make([[row('a', [film(1)])]], {'a': [film(1), film(2)]})
        notes = []
        window.addon.note = lambda text, *level: notes.append(text)
        rows.load()
        original = window.addon.api.container

        def again(*args, **kwargs):
            rows.focus(110)
            return original(*args, **kwargs)
        window.addon.api.container = again
        rows.focus(110)
        self.assertEqual(['a'], window.addon.api.asked)
        self.assertFalse([text for text in notes if 'failed' in text])

    def test_a_failed_category_is_asked_for_again(self):
        window, rows = self.make([[row('a', [film(1)])]], {'a': tubi_api.TubiApiError('down')})
        rows.load()
        rows.focus(110)
        self.assertEqual(['1'], self.ids(window, 110))
        window.addon.api.categories['a'] = [film(1), film(2)]
        rows.focus(110)
        self.assertEqual(['1', '2'], self.ids(window, 110))

    def test_only_titles_that_open_are_listed(self):
        window, rows = self.make([[row('a', [film(1), film(2, poster=False), film(3, 's'), film(4, 'l')])]],
                                 contentMode='tv', types=('s',))
        rows.load()
        self.assertEqual(['3'], self.ids(window, 110))
        self.assertEqual('T3', window.rowItems[110][0][1].getLabel())

    def test_a_closed_window_is_left_alone(self):
        window, rows = self.make([[row('a', [film(1)])]], {'a': [film(1), film(2)]})
        rows.load()
        window.closed = True
        rows.focus(110)
        self.assertEqual([], window.addon.api.asked)


class SkinTest(unittest.TestCase):
    def test_the_skins_have_a_list_for_every_row(self):
        for name, slots in (('TubiHome', range(100, 610, 10)), ('TubiMovies', range(100, 600, 10)),
                            ('TubiTVShows', range(100, 600, 10))):
            path = os.path.join(test_rc.ADDON_ROOT, 'resources/skins/Default/1080i', name + '.xml')
            with open(path) as handle:
                skin = handle.read()
            for slot in slots:
                self.assertEqual(1, skin.count('<control type="list" id="%d">' % slot), (name, slot))


class HomeAnswerTest(unittest.TestCase):
    def test_every_row_carries_its_first_titles(self):
        api = tubi_api.TubiApi({}, 'device')
        api.get = lambda url, params, attempts=1: {
            'containers': [{'id': 'a', 'children': ['2', 'gone', '1']}, {'id': 'empty', 'children': []}],
            'contents': {'1': film(1), '2': film(2)}, 'group_cursor': 7}
        rows, cursor = api.homescreen()
        self.assertEqual(7, cursor)
        self.assertEqual([['2', '1']], [[t['id'] for t in r['titles']] for r in rows])


if __name__ == '__main__':
    unittest.main()
