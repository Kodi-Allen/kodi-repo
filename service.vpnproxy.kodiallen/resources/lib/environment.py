# -*- coding: utf-8 -*-
"""Point the Kodi process at the local router through environment variables.

Nothing is stored, so a crash cannot leave a dead proxy behind in Kodi.

* Python ignores the case of these names, curl and FFmpeg do not. The mixed-case
  pair is therefore seen by Python add-ons only.
* The lower-case pair is read by curl and FFmpeg for every new connection, so it
  can be switched while Kodi runs. It has to be removed for "off": an empty
  lower-case value would switch off the Python pair as well.
"""

import os

PYTHON = ('Http_Proxy', 'Https_Proxy')
NATIVE = ('http_proxy', 'https_proxy')
LOCALHOST = 'localhost,127.0.0.1,::1'


def foreign_proxy():
    """True if the system already uses its own proxy; it must win."""
    names = [name for name in os.environ if name.lower() in NATIVE and name not in PYTHON]
    return any(os.environ[name] for name in names)


def set_python(address):
    for name in PYTHON:
        os.environ[name] = address or ''
    if address and not os.environ.get('no_proxy'):
        os.environ['no_proxy'] = LOCALHOST


def set_native(address):
    for name in NATIVE:
        if address:
            os.environ[name] = address
        else:
            os.environ.pop(name, None)
