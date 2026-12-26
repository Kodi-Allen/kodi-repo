# Tubi through a US connection

Sends only the TubiTV add-on through a US address. Kodi's global proxy and every other add-on
keep the normal connection.

```text
TubiTV add-on
├── catalogue, sign-in ───────────── HTTP proxy  :8883 ─┐
└── video, pictures, subtitles,                         ├─ gluetun ── VPN, USA
    Widevine licence requests ────── media relay :8893 ─┘
```

InputStream Adaptive has no proxy setting per stream, so the add-on hands it signed, expiring
relay addresses instead. The relay rewrites HLS and DASH manifests, which keeps every part of a
stream on the same exit. It accepts signed addresses only and refuses local and private targets.

## Set-up

```bash
cp .env.example .env
chmod 600 .env
openssl rand -hex 24      # for HTTPPROXY_PASSWORD
openssl rand -hex 32      # for RELAY_SIGNING_KEY
docker compose up -d --build
docker compose ps         # both services become healthy
```

Fill `.env` with your VPN user name and password, the two random values and the LAN address of
the Docker host. The example uses PrivadoVPN; for another provider change `VPN_SERVICE_PROVIDER`
as described in the [gluetun wiki](https://github.com/qdm12/gluetun-wiki).

Check the exit; the answer must say `"country": "US"`:

```bash
set -a; source .env; set +a
curl --proxy "http://${BIND_ADDRESS}:8883" \
  --proxy-user "${HTTPPROXY_USER}:${HTTPPROXY_PASSWORD}" https://ipinfo.io/json
curl "http://${BIND_ADDRESS}:8893/healthz"
```

## Settings in TubiTV

*Settings → Network route → Custom*, then:

| Setting | Value |
|---|---|
| Proxy host, port | LAN address of the Docker host, `8883` |
| Proxy user name, password | `HTTPPROXY_USER`, `HTTPPROXY_PASSWORD` |
| Media relay host, port | LAN address of the Docker host, `8893` |
| Relay signing key | `RELAY_SIGNING_KEY` |

With a value missing the add-on stops instead of using the normal connection.

## When something does not work

| Sign | Cause |
|---|---|
| Proxy answers `407` | User name or password differ between Kodi and `.env` |
| Relay answers `401` | The signing key differs, or the address has expired |
| Relay answers `403` | The target is a private or local address |
| Catalogue works, video does not | Look for `rewritten HLS` or `rewritten DASH` in `docker compose logs tubi-relay` |

After a change to the VPN settings recreate both services, because the relay shares gluetun's
network: `docker compose up -d --force-recreate`.
