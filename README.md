# Kodi Allen Repository

Streaming, Blu-ray, library and skin add-ons for **Kodi 21 (Omega)**, with automatic updates.

**[⬇ Download the repository installer](https://raw.githubusercontent.com/Kodi-Allen/kodi-repo/main/repository.kodiallen-1.1.0.zip)**

[![TubiTV home screen with featured titles and rows of film posters](addons/plugin.video.tubitv/resources/screenshots/home.jpg)](addons/plugin.video.tubitv/README.md)

## Installation

1. Download **[repository.kodiallen-1.1.0.zip](https://raw.githubusercontent.com/Kodi-Allen/kodi-repo/main/repository.kodiallen-1.1.0.zip)** to a place Kodi can open.
2. In Kodi, turn on **Settings → System → Add-ons → Unknown sources**.
3. Choose **Settings → Add-ons → Install from zip file** and select the ZIP.
4. Choose **Install from repository → Kodi Allen Repository** and pick your add-ons.

Already installed? Kodi updates the repository and the add-ons by itself.
GitHub's *Code → Download ZIP* is the source code and cannot be installed in Kodi.

## Add-ons

### Streaming

| Add-on | What it offers |
|---|---|
| **[TubiTV](addons/plugin.video.tubitv/README.md)** | Free films, series and live channels from Tubi (USA) |
| **[Joyn](addons/plugin.video.joyn.kodiallen/README.md)** | Joyn Austria, Germany and Switzerland: live TV, series, films and channel libraries |
| **[Samsung TV Plus](addons/plugin.video.samsungtvplus.kodiallen/README.md)** | The free Samsung TV Plus channels of Italy |
| **[LG Channels](addons/plugin.video.lgchannels.kodiallen/README.md)** | The free LG Channels of Austria, Germany, Switzerland and Italy |
| **[ParkStream](docs/parkstream/README.md)** | South Park seasons and episodes from the official regional websites |

### Discs and library

| Add-on | What it offers |
|---|---|
| **[MPLS STRM Player](addons/plugin.video.mpls.strm.player)** | Plays Blu-ray and UHD playlists from `.strm` files and creates them with thediscdb.com |
| **[Artwork Beef](addons/script.artwork.beef)** | Downloads and manages extra artwork for films, series and music |
| **[MyMovies Back Artwork Copy](addons/script.mymovies.backcopy/README.md)** | Copies `mymovies-back.jpg` to `back.jpg` in your library folders |

### Network

| Add-on | What it offers |
|---|---|
| **[VPN Proxy](addons/service.vpnproxy.kodiallen/README.md)** | Sends single video add-ons through your own proxy; everything else keeps the normal connection |

### Skins

| Add-on | What it offers |
|---|---|
| **[Aeon Tajo Tweaked](https://github.com/Kodi-Allen/skin.aeon.tajo-tweaked)** | Aeon Tajo with the classic Leia home menu and maintained live TV views |
| **[Aeon Tajo](https://github.com/manfeed/skin.aeon.tajo)** | The original skin by manfeed, adapted for Kodi 21 |

The streaming add-ons are unofficial. Each service decides what plays in your country; encrypted
titles need Widevine. The page of each add-on lists its requirements and limits.

## Screenshots

| Joyn | Samsung TV Plus |
|---|---|
| [![Joyn home screen with featured titles and poster rows](addons/plugin.video.joyn.kodiallen/resources/screenshots/home.jpg)](addons/plugin.video.joyn.kodiallen/README.md) | [![Samsung TV Plus home screen with channels on now](addons/plugin.video.samsungtvplus.kodiallen/resources/screenshots/home.jpg)](addons/plugin.video.samsungtvplus.kodiallen/README.md) |

| LG Channels | Aeon Tajo Tweaked |
|---|---|
| [![LG Channels live TV guide with channel logos and timeline](addons/plugin.video.lgchannels.kodiallen/resources/screenshots/live-tv.jpg)](addons/plugin.video.lgchannels.kodiallen/README.md) | [![Aeon Tajo Tweaked with its horizontal home menu](https://raw.githubusercontent.com/Kodi-Allen/skin.aeon.tajo-tweaked/omega/docs/screenshots/aeon-tajo-tweaked-kodi-21-leia-home-menu-tv-shows.jpg)](https://github.com/Kodi-Allen/skin.aeon.tajo-tweaked) |

## Help

[Open an issue](https://github.com/Kodi-Allen/kodi-repo/issues/new/choose) in English or German and
name the add-on, its version, your Kodi version and your device. Remove passwords, tokens and
private addresses from logs first. ParkStream has its own
[troubleshooting guide](docs/parkstream/README.md#troubleshooting) and
[issue list](https://github.com/Kodi-Allen/plugin.video.parkstream/issues).

## What is where

| Folder | Contents |
|---|---|
| [`addons/`](addons) | Source code, one folder per add-on |
| [`zips/`](zips) | The packages and feeds Kodi downloads; built, never edited by hand |
| [`docs/`](docs) | Guides, and [how a release is made](docs/publishing.md) |
| [`server/`](server) | Optional Docker set-ups: media relay and VPN exits |
| [`tools/`](tools) | Build tool and helpers |

The four `addons*.xml` files in the root serve installations that still have repository version 1.0.

## Credits and licences

- **TubiTV** is based on the add-on by [Lunatixz](https://github.com/Lunatixz), with work by
  Breezyslasher, and uses the t1m library routines by [t1m](https://github.com/learningit).
- **ParkStream** is a fork of
  [plugin.video.southpark_unofficial](https://github.com/wargio/plugin.video.southpark_unofficial)
  by Giovanni Dante Grazioli (wargio).
- **Artwork Beef** is based on [script.artwork.beef](https://github.com/rmrector/script.artwork.beef) by rmrector.
- **Aeon Tajo** is by [manfeed](https://github.com/manfeed/skin.aeon.tajo), CC BY-NC-SA 4.0;
  Aeon Tajo Tweaked is an independent continuation.

Every add-on has its own licence, named in its `addon.xml` or licence file.

This is an independent community repository. It is not affiliated with Kodi, Tubi, Joyn, Samsung,
LG, South Park Studios or Paramount. Names, logos and programmes belong to their owners.
