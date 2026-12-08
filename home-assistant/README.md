# BoopBox in Home Assistant

How this fork runs a BoopBox in a Home Assistant house with **no extra
server**: HA itself answers boops over MQTT, resolving each card's slug to
an audio file HA serves. The wire contract is upstream's — see
`server/docs/mqtt.md`. Nothing here changes the protocol; HA simply plays
the "server" role.

Status: **draft, proven at the MQTT layer** (Dec 8, 2026). The resolver
automation below was installed in a live HA and answered synthetic boops
correctly — play for a mapped slug, `unknown_tag` for an unmapped one,
`unsupported_version` for a v2 boop. The remaining unproven link is the
physical box, which arrives with the hardware bring-up.

## Pieces

| Piece | What |
|---|---|
| Broker | Any MQTT broker HA already uses (this build: HA's Mosquitto add-on). HA's resolver rides HA's own broker connection — unlike upstream's two-account model, only the **box** needs credentials. |
| Box account | One login for the box, username = device id (`boop-devkit` for the DevKit build). In HA terms: create a dedicated HA user, or a login in the Mosquitto add-on config. Set the password yourself; never commit it. The firmware takes broker host/port/user/pass as substitutions (see the firmware README notes in `firmware/BoopBox_devkit.yaml`). Broker host = HA's LAN address, port 1883. |
| Resolver | `boopbox-resolver.yaml` in this folder — one automation. Trigger `boopbox/+/boop`; publishes exactly one `play` or `error` per boop, per the contract. |
| Slug map | A dict in the automation's `variables` (`slug_map`): slug → `{file, title}`. Add a card = add a line. |
| Media files | Plain audio files in HA's `config/www/boopbox/`, served at `<base>/local/boopbox/<file>`. LAN-visible without auth — kids' content only. **Stereo files only**: mono MP3 silently fails on ESPHome (the decoder idles with no error). Known-good: stereo MP3, WAV, FLAC, Opus. |
| Base URL helper | `input_text.boopbox_media_base_url` — HA's LAN base URL as the box sees it, e.g. `http://192.168.x.x:8123`. The resolver builds play URLs from it, so the serving method can change without touching the map. |
| Debug helpers | `input_text.boopbox_last_boop` and `input_text.boopbox_last_answer` — the resolver writes every boop and its answer there, so during bring-up you can watch taps land in HA before the audio path works. |

## Setup

1. Create the three helpers above (Settings → Devices & services →
   Helpers → Text): `BoopBox media base URL`, `BoopBox last boop`,
   `BoopBox last answer`. Set the base URL helper to HA's LAN address.
2. Import `boopbox-resolver.yaml` as an automation.
3. Create `config/www/boopbox/` and drop audio files in (the fork's
   bring-up file is a 3-beep stereo MP3 mapped to slug `boop/beep-test`).
4. Create the box's broker login; flash the box with matching
   substitutions.
5. Tap a card: `BoopBox last boop` should show the slug, and
   `BoopBox last answer` the play/error that went back.

## Notes and open design points

- **No stop card.** Protocol v1 has no stop message — play/error/cmd only.
  Pause/stop is the box's own button. (An earlier draft of this plan
  assumed a `boop/stop` slug; the contract doesn't have one.)
- **OTA and `write_tag`** are `cmd`-topic messages the resolver doesn't
  send yet. `write_tag` is the card-provisioning path and the natural
  next addition (an HA script that publishes it on demand).
- **URL lifetime**: upstream mints signed, expiring stream URLs. The
  `/local/` URLs here don't expire — acceptable on a home LAN for kids'
  media, worth revisiting if the threat model changes.
- **Music Assistant / Apple Music**: Music Assistant can play streaming
  services (incl. Apple Music) to HA media players, and the box *is* an
  ESPHome media player once adopted — but playing through MA bypasses
  the box's own playback state machine (card pause/resume semantics).
  Unexplored; the file-based resolver stays the v1 plan.
