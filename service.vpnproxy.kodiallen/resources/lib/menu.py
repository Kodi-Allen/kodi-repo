# -*- coding: utf-8 -*-
"""The menu: proxies, add-on assignments, status."""

import json

import xbmc
import xbmcaddon
import xbmcgui

from . import config, upstream
from .runtime import STATUS, config_path

ADDON = xbmcaddon.Addon()
NAME = ADDON.getAddonInfo('name')
DIALOG = xbmcgui.Dialog()
TYPES = ((config.HTTP, 'HTTP'), (config.SOCKS5, 'SOCKS5'))


def text(number):
    return ADDON.getLocalizedString(number)


def item(label, label2='', icon=''):
    entry = xbmcgui.ListItem(label, label2)
    if icon:
        entry.setArt({'icon': icon, 'thumb': icon})
    return entry


def read():
    return config.load(config_path(ADDON))


def write(data):
    config.save(config_path(ADDON), data)


def video_addons():
    request = {'jsonrpc': '2.0', 'id': 1, 'method': 'Addons.GetAddons',
               'params': {'type': 'xbmc.addon.video', 'enabled': True,
                          'properties': ['name', 'thumbnail']}}
    answer = json.loads(xbmc.executeJSONRPC(json.dumps(request)))
    addons = answer.get('result', {}).get('addons') or []
    return sorted((a for a in addons if a['addonid'].startswith('plugin.')),
                  key=lambda a: a['name'].lower())


def main():
    choice = 0
    while True:
        data = read()
        names = {p['id']: p['name'] for p in data['profiles']}
        state = text(32011) if data['enabled'] else text(32012)
        choice = DIALOG.select(NAME, [
            item(text(32001), ', '.join(names.values()) or text(32013)),
            item(text(32002), text(32014) % len(data['routes'])),
            item(text(32003), text(32015)),
            item(text(32004), state)], useDetails=True, preselect=max(choice, 0))
        if choice == 0:
            profiles()
        elif choice == 1:
            assignments()
        elif choice == 2:
            status()
        elif choice == 3:
            data['enabled'] = not data['enabled']
            write(data)
        else:
            return


# --- proxies -----------------------------------------------------------------

def profiles():
    while True:
        data = read()
        entries = [item(text(32020), text(32021))]
        for entry in data['profiles']:
            entries.append(item(entry['name'], '%s  %s' % (
                dict(TYPES)[entry['type']], upstream.join_hostport(entry['host'], entry['port']))))
        choice = DIALOG.select(text(32001), entries, useDetails=True)
        if choice < 0:
            return
        edit(config.new_profile() if choice == 0 else data['profiles'][choice - 1], choice == 0)


def edit(profile, new):
    """All fields in one list. Leaving with changes asks before they are lost."""
    before = None if new else dict(profile)
    if new and not (ask(profile, 'name') and ask(profile, 'host') and ask(profile, 'port')):
        return
    choice = 0
    while True:
        rows = [
            item(text(32022), profile['name']),
            item(text(32023), dict(TYPES)[profile['type']]),
            item(text(32024), profile['host']),
            item(text(32025), str(profile['port'])),
            item(text(32026), profile['user'] or text(32028)),
            item(text(32027), '•' * 8 if profile['password'] else text(32028)),
            item(text(32030), text(32031)),
            item(text(32032))]
        if not new:
            rows.append(item(text(32033)))
        choice = DIALOG.select(profile['name'], rows, useDetails=True, preselect=max(choice, 0))
        if choice < 0:
            if profile != before and DIALOG.yesno(profile['name'], text(32038)):
                store(profile)
            return
        if choice == 1:
            picked = DIALOG.select(text(32023), [label for _, label in TYPES])
            if picked >= 0:
                profile['type'] = TYPES[picked][0]
        elif choice < 6:
            ask(profile, ('name', '', 'host', 'port', 'user', 'password')[choice])
        elif choice == 6:
            test(profile)
        elif choice == 7:
            store(profile)
            return
        elif DIALOG.yesno(profile['name'], text(32034)):
            data = read()
            config.delete_profile(data, profile['id'])
            write(data)
            return


def store(profile):
    data = read()
    ids = [p['id'] for p in data['profiles']]
    if profile['id'] in ids:
        data['profiles'][ids.index(profile['id'])] = profile
    else:
        data['profiles'].append(profile)
    write(data)


def ask(profile, field):
    """Returns False if the user cancelled or left a required field empty."""
    labels = {'name': 32022, 'host': 32024, 'port': 32025, 'user': 32026, 'password': 32027}
    title = text(labels[field])
    if field == 'port':
        while True:
            value = DIALOG.input(title, str(profile['port']), xbmcgui.INPUT_NUMERIC)
            if not value:
                return False
            if 1 <= int(value) <= 65535:
                profile['port'] = int(value)
                return True
            DIALOG.ok(title, text(32039))
    keyboard = xbmc.Keyboard(profile[field], title, field == 'password')
    keyboard.doModal()
    if not keyboard.isConfirmed():
        return False
    value = keyboard.getText()
    if field != 'password':
        value = value.strip()
    if field in ('name', 'host') and not value:
        return False
    if field == 'host':
        value = value.partition('://')[2].strip('/') if '://' in value else value
        host, port = upstream.split_hostport(value, 0) if value.count(':') == 1 else (value, 0)
        value = host
        profile['port'] = port or profile['port']
    profile[field] = value
    return True


def test(profile):
    progress = xbmcgui.DialogProgress()
    progress.create(NAME, text(32035) % profile['name'])
    try:
        info = upstream.exit_info(profile)
        result = text(32036) % (info.get('ip', '?'), info.get('country', '?'),
                                info.get('city', '?'), info.get('organization', '?'))
    except (upstream.ProxyError, upstream.TargetError) as error:
        result = text(32037) % error
    finally:
        progress.close()
    DIALOG.ok(profile['name'], result)


# --- add-ons -----------------------------------------------------------------

def assignments():
    choice = 0
    while True:
        data = read()
        names = {p['id']: p['name'] for p in data['profiles']}
        addons = video_addons()
        choice = DIALOG.select(text(32002), [
            item(a['name'], names.get(data['routes'].get(a['addonid']), text(32040)), a.get('thumbnail', ''))
            for a in addons], useDetails=True, preselect=max(choice, 0))
        if choice < 0:
            return
        assign(addons[choice]['addonid'], addons[choice]['name'])


def assign(addon_id, name):
    data = read()
    if not data['profiles']:
        if DIALOG.yesno(NAME, text(32041)):
            edit(config.new_profile(), True)
            data = read()
        if not data['profiles']:
            return
    ids = [None] + [p['id'] for p in data['profiles']]
    current = data['routes'].get(addon_id)
    choice = DIALOG.select(name, [text(32040)] + [p['name'] for p in data['profiles']],
                           preselect=ids.index(current) if current in ids else 0)
    if choice < 0:
        return
    data['routes'].pop(addon_id, None)
    if ids[choice]:
        data['routes'][addon_id] = ids[choice]
    write(data)


# --- status ------------------------------------------------------------------

def status():
    raw = xbmcgui.Window(10000).getProperty(STATUS)
    if not raw:
        DIALOG.ok(text(32003), text(32051))
        return
    state = json.loads(raw)
    lines = [text(32052) % state['port'], text(32053) % (state['player'] or text(32040)), '']
    for event in reversed(state['events']):
        lines.append('%(time)s  %(addon)s  %(host)s  [%(profile)s]' % event)
        if event['error']:
            lines.append('    ' + event['error'])
    if not state['events']:
        lines.append(text(32054))
    DIALOG.textviewer(text(32003), '\n'.join(lines))
