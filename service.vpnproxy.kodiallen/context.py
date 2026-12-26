# -*- coding: utf-8 -*-
import sys

import xbmc
import xbmcaddon

from resources.lib import menu

if __name__ == '__main__':
    path = sys.listitem.getPath()
    if not path.startswith('plugin://'):
        path = xbmc.getInfoLabel('Container.FolderPath')
    addon_id = path[9:].partition('/')[0]
    if addon_id:
        menu.assign(addon_id, xbmcaddon.Addon(addon_id).getAddonInfo('name'))
