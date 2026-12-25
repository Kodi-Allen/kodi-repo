# Abnahme Phase 1 – 2026-10-04

## Umgebung

- PowerDesk: Debian/CasaOS, LAN `<server-ip>`
- Vero 4K+: OSMC April 2024, LAN `<vero-ip>`
- Kodi `21.1`
- InputStream Adaptive `21.5.18`
- Privado-Profil US-Ostküste (OpenVPN)
- Gluetun `v3.41.3`
- Tubi Relay `1.1.0`
- Tubi-Add-on `2026.10.4+kodiallen.4`

## Ergebnisse

- Normale PowerDesk-Verbindung: Heimatland (ohne VPN)
- `<server-ip>:8883`: USA, Ashburn/Virginia
- Gluetun: healthy
- Tubi Relay `<server-ip>:8893`: healthy
- anonyme Tubi-Authentifizierung: erfolgreich
- Kodi-Tubi-Katalog: 122 Root-Einträge
- Tubi Live TV: 189 Kanäle
- Kodi-Testkanal: NFL Channel
- Kodi-Player: aktiv, Geschwindigkeit `1`, anschließend kontrolliert gestoppt
- Relay: Master-/Child-HLS erfolgreich umgeschrieben
- Relay: echte CDN-Medienbytes erfolgreich an Kodi übertragen
- Artwork-Abrufe liefen ebenfalls über den Relay
- Kodis globaler HTTP-Proxy blieb unverändert

## Regressionstest: HLS-Range und Wiedergabeabbruch

Die erste Relay-Version leitete Kodis Range-Probe eines `.m3u8` an den CDN
weiter. Der CDN antwortete mit `206 Partial Content` und einem `Content-Range`
für 1.824 Bytes; nach dem Umschreiben der Child-URLs war der Antwortkörper aber
2.910 Bytes groß. Kodi meldete nach rund 20 bis 30 Sekunden `stream stalled`
und beendete den Demuxer mit EOF.

Die korrigierte Version lädt Manifeste vollständig, entfernt die ungültigen
Range-/Validator-Header und berechnet die neue Länge. Ein erneuter Range-Test
ergab:

```text
Status:             200
Content-Range:      nicht vorhanden
Content-Length:     entspricht exakt dem umgeschriebenen Körper
Playlist:           gültiges #EXTM3U
```

Zusätzlich verwendet das Add-on InputStream Adaptive nun auch für
unverschlüsseltes HLS. Dieselbe zuvor abbrechende Folge
`200203259|300015509|1` lief anschließend 130 Sekunden:

```text
Player-Speed:       durchgehend 1
Medienzeit:         00:00:09 bis 00:02:09 kontinuierlich
stream stalled:     kein neuer Eintrag
unerwartetes EOF:   kein neuer Eintrag
Relay-Traceback:    kein neuer Eintrag
```

Die Wiedergabe wurde danach ausschließlich durch den automatisierten Test
kontrolliert gestoppt.

## Regressionstest: DRM-Absturz auf Vero 4K+

Der Film `The Mask` (`589292`) wird von Tubi ausschließlich verschlüsselt
angeboten. Sowohl Widevine-HLS als auch die offizielle DASH-Rendition brachten
Kodi beim Öffnen des DRM-Systems mit SIGSEGV und Rückgabecode 139 zum Neustart.
Zu diesem Zeitpunkt hatte der Relay erst das Manifest ausgeliefert; Lizenz-
und Medienanfragen waren noch nicht erfolgt.

Der gleiche Absturz ließ sich ohne Tubi, Proxy und Relay mit Shakas offiziellem
Sintel-Widevine-Teststream reproduzieren. Wurde die CDM für einen kontrollierten
Test kurz ausgeblendet, parste InputStream Adaptive dasselbe Tubi-MPD
vollständig und brach mit `Unable to load widevine shared library` sauber ab;
die Kodi-PID blieb stabil. Danach wurde die CDM unverändert wiederhergestellt.

Damit liegt der Fehler in der nativen Kombination aus OSMC/Kodi,
InputStream Adaptive und der letzten verfügbaren 32-Bit-ARM-CDM
`4.10.2662.3`, nicht im Add-on oder GeoTV-Transport. Add-on `.4` erkennt den
32-Bit-Vero 4K/4K+ daher gezielt und blockiert nur DRM-Titel mit einer
Benachrichtigung. Klare On-Demand-Streams und Live-TV bleiben verwendbar.

Ein Tubi-Konto wurde nicht eingerichtet; alle Tests liefen anonym. Es wurde
keine DRM-Umgehung eingerichtet oder versucht.

## Finale Abnahme Add-on `.4`

- `The Mask` (`589292`) wurde vor InputStream Adaptive abgefangen; Kodi blieb
  auf PID `4764`, das Journal enthielt keinen neuen Absturz und der Relay bekam
  erwartungsgemäß keine Anfrage.
- Der bekannte klare Testtitel `200203259|300015509|1` startete anschließend
  normal. Kodi meldete einen aktiven internen Video-Player, HLS und Medienbytes
  liefen über den Relay, und der automatisierte Stopp ließ PID `4764` bestehen.
- Gluetun und Relay `1.1.0` waren nach der Abnahme weiterhin `healthy`.
