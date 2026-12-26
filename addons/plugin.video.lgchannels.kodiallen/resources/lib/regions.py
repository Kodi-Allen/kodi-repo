# -*- coding: utf-8 -*-
"""The countries this add-on covers and what each one reads.

LG publishes a line-up per country. The programme guide is not public for
Europe, so it is put together from the public Pluto TV and Samsung TV Plus
guides, which carry many of the same channels.
"""
AT, DE, CH, IT = 'at', 'de', 'ch', 'it'
ORDER = (AT, DE, CH, IT)

# name: string id; guides: Samsung TV Plus guides by priority; pluto: Pluto TV's guide.
REGIONS = {
    AT: {'name': 30201, 'language': 'de', 'guides': ('at', 'de'), 'pluto': 'de'},
    DE: {'name': 30202, 'language': 'de', 'guides': ('de',), 'pluto': 'de'},
    CH: {'name': 30204, 'language': 'de', 'guides': ('ch', 'de'), 'pluto': 'de'},
    IT: {'name': 30205, 'language': 'it', 'guides': ('it',), 'pluto': 'it'},
}

# The setting the region selector writes; the add-on opens in this region.
CURRENT = 'region'


def valid(region):
    return region in REGIONS


def current(addon):
    region = addon.getSetting(CURRENT)
    return region if valid(region) else AT
