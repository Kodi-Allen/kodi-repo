# LG Channels for Kodi

An unofficial Kodi video add-on for the free **LG Channels** live channels of
**Austria, Germany, Switzerland and Italy**, with its own full-screen
interface: Home, Live TV guide and Search, favourites, and optional
integration into Kodi's TV section. No LG television is needed.

Not affiliated with or endorsed by LG. LG and the channel providers decide
which channels exist and where they play; the add-on shows what they serve.

## Features

- **Home** with two featured cards showing what is on now, and a row for every
  LG category
- **Live TV guide**: channel logos, a half-hour timeline, the current time and
  programme progress; categories are All channels, your Favourites and LG's own
- **Region** button in the top right corner: AT, DE, CH, IT
- **Favourites**: press the context-menu key on a channel in the guide, or use
  *Add to favourites* in the classic folders
- **Search** by channel name, category or the programme on now
- **Playback** through InputStream Adaptive
- **Kodi TV (optional)**: channels for IPTV Manager, off by default

## Requirements

- Kodi 21 (Omega)
- `inputstream.adaptive`
- `script.module.requests`
- For Kodi TV: `service.iptv.manager` with IPTV Simple Client

## Programme guide

LG hands out its European programme guide to its televisions only, and this
add-on does not pretend to be one. It uses public guides instead:

- Pluto TV channels carry the same ids in Pluto's own guide.
- Other channels are looked up by name in the Samsung TV Plus guide of the
  same country, where the same channel usually runs the same schedule. Now and
  then a provider schedules the two differently, so an entry can be wrong.

About half of the channels have programme information this way. The others show
their logo and *No programme information*; they play all the same.

## Region and network

All Austrian channels played from Austria on 26 December 2026. Some German, Swiss and
Italian channels play only from their own country; the add-on says so when a
provider refuses. *Settings → Network* can send a region's streams through a
[Kodi Allen media relay](https://github.com/Kodi-Allen/kodi-repo/tree/main/server/media-relay) in that country (run
it with `RELAY_ALLOWED_HOSTS` empty, as the streams come from many CDNs).

## Kodi TV

*Settings → Kodi TV → Add LG Channels to Kodi Live TV* exports the channels of
the chosen region to IPTV Manager as group *LG Channels*, with fixed numbers
from 9001 that never change. If Kodi already has channels in that range from
another source, nothing is exported.

## Data sources

- Channels, numbers and categories: LG's channel line-up service
- Logos and stream addresses: the playlists published at `apsattv.com`
- Programmes: the Pluto TV and Samsung TV Plus guides that Matt Huisman
  publishes at `i.mjh.nz`

Placeholders for advertising data in the stream addresses stay empty.

## Licence

GPL-3.0-or-later, see [LICENSE.txt](LICENSE.txt). The interface is derived from
the Kodi Allen Samsung TV Plus, Tubi and Joyn add-ons.
