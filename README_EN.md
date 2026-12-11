[简体中文](README.md) · [User guide](docs/user-guide.en.md) · [Engineering](docs/architecture.md)

# SkyDesk
**Embedded Smart Desktop Companion · Time, weather and focus, within reach.**

A 128×64 OLED, a light ring and a physical keypad. Check the weather or start a focus session without reaching for your phone. Local controls, timekeeping and alarms keep working when Wi-Fi drops.

![Six OLED framebuffers from the firmware: clock, weather, indoor readings, focus, alarm and audio](docs/media/oled-gallery.png)

These six frames were drawn by the STM32 display code on a host computer. Clock and sensor values are fixtures, not measurements or photographs.

**[Product tour](docs/demo-showcase.html) · [Interactive walkthrough](docs/demo.html) · [Hear the original soundtrack sample](docs/media/track-preview.wav)**  
Download and open the Chinese-language HTML pages locally; no account or server is needed. GitHub's file viewer displays their source, not a deployed website.

| At your desk | Try it |
| --- | --- |
| Starting the day | From home, press 2 for weather or 4 for indoor readings. Weather updates and local controls run independently. |
| Settling into work | Press 5 and then # to start a focus session. Pause, resume and check the light ring. |
| Taking a break | Play an original track or explore the [four pixel scenes](docs/media/scene-preview.gif). The animation uses the release C renderer on a host, not a camera. |

## Two controllers, separate timing responsibilities

The STM32F103C8 handles local input, OLED rendering, audio decoding and peripheral timing. The ESP8266 manages connectivity, validated weather data and on-demand audio reads. Bidirectional SPI frames carry commands, telemetry and batches of ADPCM; CRC, acknowledgements and queue headroom keep the two ends coordinated. Differential OLED updates, on-demand atlas decoding and a dedicated two-page Flash settings journal make the most of limited memory.

[Architecture and data paths](docs/architecture.md) · [Engineering trade-offs](docs/engineering-interview.md) · [Benchmarks and evidence scope](docs/benchmarks-v1.1.md)

## Build your own

1. Check the [wiring and voltage levels](docs/hardware.md).
2. Follow the [build and deployment guide](docs/build.md) to prepare tools and generate assets. Back up existing firmware, explicitly select your device and keep credentials local.
3. Run the [verification checklist](docs/validation.md). Original prototype acceptance, public firmware host tests and fresh board validation are tracked separately.

[Release artifacts and checksums](releases/README.md) · [Changelog](CHANGELOG.md) · [Resource licenses](docs/licensing.md)

Building a weather clock for a lab or course project? See the [Chinese step-by-step replication guide](docs/weather-clock-lab.md).

First-party source, documentation and original assets are available under [MIT](LICENSE). [Third-party notices](docs/licensing.md) remain applicable. No prebuilt firmware is distributed.
