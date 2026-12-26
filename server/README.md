# Server set-ups

Optional Docker Compose examples. None of the add-ons needs them as long as a service plays on
your own connection. All of them stay inside the home network: never forward their ports on the
router, and keep the passwords and keys in `.env`, which git ignores.

| Folder | What it does | Used by |
|---|---|---|
| [`media-relay/`](media-relay) | Fetches the streams of one region through another connection | Joyn, Samsung TV Plus, LG Channels |
| [`tubi-us/`](tubi-us) | US exit with proxy and media relay, for Tubi only | TubiTV |
| [`kodi-proxy/`](kodi-proxy) | A plain HTTP proxy through a VPN | [VPN Proxy](../addons/service.vpnproxy.kodiallen), or all of Kodi |

Streaming services may recognise and refuse VPN addresses. The add-ons report that; they do not
work around it.
