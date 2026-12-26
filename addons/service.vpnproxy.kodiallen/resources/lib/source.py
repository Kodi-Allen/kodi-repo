# -*- coding: utf-8 -*-
"""Find out which add-on is behind a connection.

All Python add-ons run inside the Kodi process, so the stacks of their threads
are visible here. The add-on that is waiting for the proxy's answer sits in
http.client or urllib3 at that moment. Only file and function names are read.

A helper thread may run code of shared modules only. Every add-on has its own
interpreter with its own builtins, so such a thread gets the add-on that another
thread of the same interpreter belongs to.
"""

import re
import sys

_ADDON = re.compile(r'[/\\]addons[/\\]([^/\\]+)[/\\]')
_CLIENTS = ('http/client.py', 'urllib3/connection.py')   # urllib3 2.x has its own _tunnel
_TUNNEL = {'_tunnel'}
_PLAIN = {'send', 'getresponse', 'begin', '_read_status', '_send_output', 'endheaders'}


def addon_of(filenames):
    """The outermost add-on in a stack; shared modules never own a request."""
    for name in filenames:
        match = _ADDON.search(name)
        if match and not match.group(1).startswith('script.module.'):
            return match.group(1)
    return None


def waiting_addons(tunnel, own='', frames=None):
    wanted = _TUNNEL if tunnel else _PLAIN
    owners, found, unknown = {}, set(), set()
    for frame in list(sys._current_frames().values()) if frames is None else frames:
        interpreter = id(frame.f_builtins)
        files, waiting = [], False
        while frame is not None:
            code = frame.f_code
            files.append(code.co_filename)
            if code.co_name in wanted and code.co_filename.replace('\\', '/').endswith(_CLIENTS):
                waiting = True
            frame = frame.f_back
        addon = addon_of(reversed(files))
        if addon:
            owners.setdefault(interpreter, addon)
        if waiting:
            (found.add(addon) if addon else unknown.add(interpreter))
    found.update(owners[key] for key in unknown if key in owners)
    return found - {own}
