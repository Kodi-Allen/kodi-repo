# -*- coding: utf-8 -*-
"""Profiles and add-on assignments, stored as one JSON file in addon_data."""

import json
import os
import uuid

HTTP = 'http'
SOCKS5 = 'socks5'


def empty():
    return {'enabled': True, 'profiles': [], 'routes': {}}


def load(path):
    try:
        with open(path, encoding='utf-8') as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return empty()
    result = empty()
    result.update({key: data[key] for key in result if key in data})
    return result


def save(path, data):
    """Atomic, readable by the owner only: the file holds proxy passwords."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp = path + '.tmp'
    if os.path.exists(temp):
        os.remove(temp)
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as handle:
        json.dump(data, handle, indent=1, ensure_ascii=False)
    os.replace(temp, path)


def new_profile():
    return {'id': uuid.uuid4().hex[:8], 'name': '', 'type': HTTP, 'host': '',
            'port': 8888, 'user': '', 'password': ''}


def profile(data, profile_id):
    for item in data['profiles']:
        if item['id'] == profile_id:
            return item
    return None


def delete_profile(data, profile_id):
    data['profiles'] = [p for p in data['profiles'] if p['id'] != profile_id]
    data['routes'] = {a: p for a, p in data['routes'].items() if p != profile_id}
