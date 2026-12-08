#!/usr/bin/env python3
"""Build firmware/BoopBox_devkit.yaml from upstream BoopBox_v0.3.3.yaml.

Hardware variant for the Colombo build:
- Adafruit ESP32-S3-DevKitC-1 (WROOM-2, 32MB flash / 16MB octal PSRAM)
  instead of the Feather ESP32-S3 (4MB / quad PSRAM).
- PN532 on I2C GPIO11/GPIO12 (upstream: GPIO3/GPIO4), powered from the 5V
  rail directly (no Feather STEMMA-QT power output to switch).
- MAX98357A I2S on GPIO5/GPIO4/GPIO6 (upstream: GPIO38/39/37).
- Physical switches (GPIO -> GND, internal pull-up) instead of capacitive
  touch pads: slap plate GPIO7 = play/pause, vol+ GPIO8, vol- GPIO14.
  The touch hub, its calibration switch and the amp-stop lockout all go.
- No MAX17048 fuel gauge (v1 is mains-powered; battery is a v2 question),
  so the battery sensors go.
- The NeoPixel ring config is kept on GPIO18 as a status-light stub so the
  ring scripts survive; no ring is fitted on this build yet.

Every replacement is anchor-checked; the script aborts if an anchor is
missing or ambiguous.
"""
import pathlib, sys

REPO = pathlib.Path(__file__).resolve().parents[2]
SRC = REPO / "firmware/BoopBox_v0.3.3.yaml"
DST = REPO / "firmware/BoopBox_devkit.yaml"

text = SRC.read_text()

def sub(old, new, count=1):
    global text
    n = text.count(old)
    assert n == count, f"anchor found {n}x (expected {count}): {old[:70]!r}"
    text = text.replace(old, new)

def cut(start_anchor, end_anchor, keep_end=True):
    """Remove text from start_anchor up to end_anchor (end kept by default)."""
    global text
    i = text.index(start_anchor)
    j = text.index(end_anchor)
    assert i < j, f"cut anchors out of order: {start_anchor[:50]!r}"
    text = text[:i] + (text[j:] if keep_end else "")

# 1. Header
sub("""# Hardware: Adafruit Feather ESP32-S3 (4MB/2MB), PN532 in I2C mode,
# MAX98357A I2S amp. Wiring: hardware/boopbox-proto (KiCad).""",
"""# VARIANT (fork: vcolombo) — DevKit hardware build.
# Hardware: Adafruit ESP32-S3-DevKitC-1 WROOM-2 (32MB flash / 16MB PSRAM),
# Waveshare PN532 NFC HAT in I2C mode, MAX98357A I2S amp, Dayton RS75-4
# speaker, physical switches instead of touch pads. Derived from
# BoopBox_v0.3.3.yaml (Feather build); the box<->server MQTT contract is
# unchanged. Override mqtt/server substitutions per deployment; never commit
# real credentials.""")

# 2. Substitutions
sub('  firmware_version: 0.3.3', '  firmware_version: 0.3.3-devkit1')
sub('  device_id: boop-test', '  device_id: boop-devkit')
sub('  mqtt_username: boop-test', '  mqtt_username: boop-devkit')
sub('  i2c_sda_pin: GPIO3', '  i2c_sda_pin: GPIO11')
sub('  i2c_scl_pin: GPIO4', '  i2c_scl_pin: GPIO12')
sub("""  i2s_bclk_pin: GPIO38        # Feather RX
  i2s_lrclk_pin: GPIO39       # Feather TX
  i2s_dout_pin: GPIO37        # Feather MI""",
"""  i2s_bclk_pin: GPIO5
  i2s_lrclk_pin: GPIO4
  i2s_dout_pin: GPIO6""")
sub("""  # Capacitive touch pads (ESP32-S3 native touch; GPIO1-14 are touch-capable).
  touch_vol_up_pin: GPIO5      # Feather D5
  touch_vol_down_pin: GPIO6    # Feather D6
  touch_play_pin: GPIO14       # Feather A4""",
"""  # Physical switches, GPIO -> GND with internal pull-up (inverted below).
  # Slap plate (3-4 keyboard switches in parallel) toggles play/pause.
  btn_vol_up_pin: GPIO8
  btn_vol_down_pin: GPIO14
  btn_play_pin: GPIO7""")

# 3. on_boot: drop the Feather I2C-power step
sub("""  on_boot:
    # GPIO7 powers the Feather's STEMMA QT / I2C port; must be high before the
    # bus scan or the PN532 is unpowered.
    - priority: 800
      then:
        - output.turn_on: i2c_power
    # Default priority""",
"""  on_boot:
    # Default priority""")

# 4. Board + flash + PSRAM. OTA on >16MB flash needs the esp-idf
# experimental-features flag (found by the first `esphome config` run).
sub('  board: adafruit_feather_esp32s3', '  board: esp32-s3-devkitc-1')
sub("""  framework:
    type: esp-idf
  flash_size: 4MB""",
"""  framework:
    type: esp-idf
    advanced:
      enable_idf_experimental_features: true
  flash_size: 32MB""")
sub("""psram:
  mode: quad
  speed: 80MHz""",
"""psram:
  mode: octal
  speed: 80MHz""")

# 5. The i2c_power output goes entirely
sub("""output:
  - platform: gpio
    id: i2c_power
    pin: GPIO7

""", "")

# 6+7. Touch hub and battery gauge (contiguous region: touch comment through
# the end of the max17043 entry, just before text_sensor:)
cut("# Native touch hub.", "text_sensor:")
# the cut leaves the battery comment + sensor: key behind if they sat between
# the touch block and text_sensor: -- they did; remove what remains.
if "max17043" in text:
    cut("# Battery fuel gauge:", "text_sensor:")

# 8. Touch binary sensors -> GPIO switches
start = text.index("  # Capacitive transport controls.")
end = text.index("# Mute is volume 0")
buttons = """  # Physical transport controls: momentary switches to GND (internal
  # pull-up, inverted). They act on boop_player like the web UI buttons do.
  # No amp-stop lockout needed: unlike the Feather's touch pads, a switch
  # can't false-fire when the MAX98357A shuts down. delayed_off debounces
  # the slap plate's parallel switches.
  - platform: gpio
    name: "Button Vol Up"
    id: btn_vol_up
    pin:
      number: ${btn_vol_up_pin}
      mode: INPUT_PULLUP
      inverted: true
    web_server:
      sorting_group_id: grp_controls
      sorting_weight: 10
    icon: mdi:volume-plus
    filters:
      - delayed_off: 150ms
    on_press:
      - logger.log: "button: vol up"
      - media_player.volume_up: boop_player
      - script.execute: show_volume

  - platform: gpio
    name: "Button Vol Down"
    id: btn_vol_down
    pin:
      number: ${btn_vol_down_pin}
      mode: INPUT_PULLUP
      inverted: true
    web_server:
      sorting_group_id: grp_controls
      sorting_weight: 20
    icon: mdi:volume-minus
    filters:
      - delayed_off: 150ms
    on_press:
      - logger.log: "button: vol down"
      - media_player.volume_down: boop_player
      - script.execute: show_volume

  - platform: gpio
    name: "Button Play Pause"
    id: btn_play
    pin:
      number: ${btn_play_pin}
      mode: INPUT_PULLUP
      inverted: true
    web_server:
      sorting_group_id: grp_controls
      sorting_weight: 30
    icon: mdi:play-pause
    filters:
      - delayed_off: 150ms
    on_press:
      - logger.log: "button: play/pause"
      # Toggle play<->pause; ignored when nothing is playing or paused
      # (idle/announcing), so a stray slap can't start playback from idle.
      - if:
          condition:
            media_player.is_playing:
          then:
            - media_player.pause:
                id: boop_player
          else:
            - if:
                condition:
                  media_player.is_paused:
                then:
                  - media_player.play:
                      id: boop_player

"""
text = text[:start] + buttons + text[end:]

# 9. Touch Setup Mode switch (last entry of switch:, before the text: section
# comment "# Write staged payload")
cut("  # Calibration: logs value/benchmark/difference for every touch pad",
    "# Write staged payload")

# 10. Lockout global
sub("""  # millis() deadline before which touch presses are ignored. Set on pause and
  # idle: the I2S speaker stops ~1 s later and the MAX98357A shutting down
  # steps every pad up together, which false-fired all three pads on battery
  # (2026-11-28). Compare with signed wrap-safe math.
  - id: touch_lockout_until
    type: uint32_t
    initial_value: '0'
""", "")

# 11. Lockout lambdas in media_player on_idle / on_pause
sub("      - lambda: 'id(touch_lockout_until) = millis() + 2000;'\n", "", count=2)

# Sanity: no dangling references to removed things
for bad in ("touch_hub", "touch_lockout_until", "i2c_power", "battery_level",
            "battery_voltage", "max17043", "esp32_touch", "touch_vol_up",
            "touch_vol_down", "touch_play", "touch_setup_mode"):
    assert bad not in text, f"dangling reference left: {bad}"

DST.write_text(text)
print(f"wrote {DST} ({len(text)} bytes, {text.count(chr(10))} lines)")
