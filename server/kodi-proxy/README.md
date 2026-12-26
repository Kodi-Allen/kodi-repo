# A VPN proxy for Kodi

Runs [gluetun](https://github.com/qdm12/gluetun) with its built-in HTTP proxy on port 8888. Use it
with the [VPN Proxy](../../addons/service.vpnproxy.kodiallen) add-on to send single add-ons through
the VPN, or enter it in Kodi for everything.

## Set-up

**Mullvad (WireGuard):** create a configuration in the
[Mullvad generator](https://mullvad.net/en/account/wireguard-config). `PrivateKey` and the first,
IPv4 `Address` from its `[Interface]` part go into `.env`.

```bash
cp mullvad.env.example .env
docker compose -f compose.mullvad.yml up -d
```

**PrivadoVPN (OpenVPN):** use the user name and password for manual VPN connections, not your
e-mail address.

```bash
cp privado.env.example .env
docker compose -f compose.privado.yml up -d
```

If Kodi runs on another device, set `GLUETUN_BIND_ADDRESS` to the LAN address of the Docker host
and choose a proxy password. Both examples use the USA; change the country or the cities in `.env`.

Check the exit:

```bash
curl --proxy http://127.0.0.1:8888 https://ipinfo.io/json
```

## In Kodi

- **Single add-ons:** open VPN Proxy, add an HTTP proxy with this address and port, and assign it.
- **Everything:** *Settings → System → Internet access → Use proxy server*, type HTTP, then restart
  Kodi.
