# VPN Proxy for Kodi

**Send single video add-ons through a VPN, and leave everything else alone.**

Enter one or more proxies, for example the HTTP proxy of a
[gluetun](https://github.com/qdm12/gluetun) container, and choose which video
add-on uses which one. Live TV, the library, all other add-ons and your home
network keep the normal connection.

[Installation](#installation) · [Set up](#set-up) · [gluetun example](#gluetun-example)
· [How it works](#how-it-works) · [Limits](#limits) · [Troubleshooting](#troubleshooting)
· [Kurzanleitung auf Deutsch](#kurzanleitung-auf-deutsch)

| Main menu | Choose a proxy per add-on |
|---|---|
| ![Main menu with proxies, add-ons, status and the on/off switch](resources/screenshots/menu.jpg) | ![List of video add-ons with the proxy each one uses](resources/screenshots/addons.jpg) |

## Features

- **One proxy per add-on**: one add-on through Germany, another through the
  USA, the rest direct
- **HTTP and SOCKS5** proxies, with or without user name and password
- **Connection test** that shows the exit IP, country and network
- **Context menu**: change the proxy directly on a video add-on or its entries
- **No silent fallback**: if the proxy is down, the add-on gets an error instead
  of the normal connection
- **Home network stays direct**: NAS, TV server and other local addresses never
  go through the proxy
- **Status page** with the last connections and errors
- **On/off switch** for all assignments at once
- Kodi's own network settings are not changed
- English and German

## Requirements

- Kodi 21 (Omega). Nothing else needs to be installed.
- A proxy you can reach from the Kodi device. This add-on is **not a VPN client**
  and does not include a VPN service.

Tested with Kodi 21.2 on Linux (including playback through the proxy) and Kodi
21.1 on a Vero 4K+ with OSMC (menus, routing and stream access). Other systems
are untested.

## Installation

From the [Kodi Allen Repository](https://github.com/Kodi-Allen/kodi-repo#installation):
*Add-ons → Install from repository → Kodi Allen Repository → Program add-ons →
VPN Proxy*. Kodi then offers updates as usual.

Or download the ZIP from the
[release page](https://github.com/Kodi-Allen/kodi-repo/releases/tag/service.vpnproxy.kodiallen-0.1.1)
and use *Install from zip file*.

## Set up

1. Open **VPN Proxy** under *Program add-ons*.
2. Choose **Proxies → Add proxy** and enter a name, the address and the port. Add
   a user name and password if your proxy needs them.
3. Run **Test connection**, check the country, then choose **Save**.
4. Go back, open **Add-ons**, pick a video add-on and choose its proxy.

To undo it, set the add-on back to *Normal connection*.

| Your proxies | Proxy for one add-on |
|---|---|
| ![List of proxies with type, address and port](resources/screenshots/proxies.jpg) | ![Selection between the normal connection and three proxies](resources/screenshots/choose.jpg) |

## gluetun example

gluetun has a built-in HTTP proxy that is off by default. Add this to your
existing gluetun service in `compose.yml`:

```yaml
services:
  gluetun:
    # ... your existing VPN settings ...
    ports:
      - "192.168.1.10:8888:8888/tcp"   # LAN address of your Docker host
    environment:
      HTTPPROXY: "on"
      HTTPPROXY_USER: "kodi"
      HTTPPROXY_PASSWORD: "choose-a-password"
```

In VPN Proxy, enter type `HTTP`, address `192.168.1.10`, port `8888` and the
same user name and password. For a second country, run a second gluetun
container on another port and add it as a second proxy.

Keep the proxy inside your home network. Never forward its port on your router.

## How it works

```text
assigned add-on  ──►  router inside Kodi  ──►  your proxy  ──►  internet
other add-ons    ─────────────────────────────────────────►  internet
home network     ─────────────────────────────────────────►  NAS, TV server
```

A small router listens on `127.0.0.1` (port 18765 if free), reachable only from the Kodi device
itself, and picks the way for every connection it receives:

- **Python add-ons** are recognised by the thread that waits for the connection.
- **Kodi's own requests** (player, InputStream Adaptive, pictures) belong to the
  playing item, otherwise to the video add-on used in the last 30 seconds. They
  reach the router only while an assigned add-on is in use.

If Kodi or the system already uses its own proxy, VPN Proxy does nothing.

## Limits

- Routing starts about 10 seconds after Kodi has started the add-on. On a slow
  device such as the Vero 4K+ that is about 50 seconds after Kodi's start.
- Add-ons with their own proxy settings, such as TubiTV and Joyn from this
  repository, should stay on *Normal connection*.
- Add-ons that switch proxies off themselves or use UDP cannot be routed.
- Streaming services may still recognise and block VPN addresses.
- After disabling or removing VPN Proxy, restart Kodi once.

## Privacy

- Proxies and assignments stay on your device in Kodi's `addon_data` folder.
  Passwords are stored there in plain text; on Linux the file is readable by
  Kodi's user only.
- *Test connection* asks `am.i.mullvad.net` for the exit address, through the
  proxy and only when you start the test. This works with any VPN provider.
- The add-on sends no statistics and contacts no other service of its own.

## Troubleshooting

| Problem | What to check |
|---|---|
| Test connection fails | Address, port and password; whether the proxy is running and reachable from the Kodi device |
| The add-on is still blocked | *Status* should list its connections. If it does, the service probably blocks that VPN address: try another server |
| Nothing appears under *Status* | *VPN routing* must be on. After Kodi starts, wait until routing is active |
| An assigned add-on shows network errors | The proxy may be down. *Status* shows the last error |

Still stuck? [Open an issue](https://github.com/Kodi-Allen/kodi-repo/issues) with
your Kodi version, the device and the add-on concerned. Remove passwords and
private addresses from logs first.

## Kurzanleitung auf Deutsch

VPN Proxy leitet einzelne Video-Add-ons über einen eigenen Proxy, zum Beispiel
den HTTP-Proxy eines gluetun-Containers. Alles andere behält die normale
Verbindung. Ein VPN-Zugang ist nicht enthalten.

1. **VPN Proxy** unter *Programm-Add-ons* öffnen.
2. Bei den Proxys einen neuen eintragen: Name, Adresse, Port und bei Bedarf
   Benutzername und Passwort.
3. Die Verbindung testen, das angezeigte Land prüfen und speichern.
4. In der Add-on-Liste ein Video-Add-on wählen und ihm den Proxy zuordnen.

Ist der Proxy nicht erreichbar, bekommt das Add-on einen Fehler. Es wechselt
nicht unbemerkt auf die normale Verbindung.

## Development

The tests run without Kodi, from the add-on folder in the
[source tree](https://github.com/Kodi-Allen/kodi-repo/tree/main/addons/service.vpnproxy.kodiallen):

```bash
python3 -m unittest tests/test_vpnproxy.py
```

## Licence

GPL-3.0-or-later, see [LICENSE.txt](LICENSE.txt). Not affiliated with gluetun or
any VPN provider or streaming service.
