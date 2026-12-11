# Build and deploy / 构建与部署

**This repository builds an application payload, not a MicroPython OS image.** The original project and working boards should be backed up before provisioning. The candidate's replacement media differs from the historical acceptance image.

## Toolchains

- Python 3.10+ for project tools. See [assets](../assets/README.md) for the pre-generated source inputs and optional authoring tools.
- STM32F103C8: Keil µVision with Arm Compiler 5.06 update 7 (build 960), and the authorized, extracted legacy STM32F10x SPL/CMSIS source files listed in [vendor-inputs.json](../firmware/STM32/vendor-inputs.json). The tool imports only the eight hash-pinned inputs; it normalizes CRLF for comparison and resolves their paths by name within the SDK. The [ST package page](https://www.st.com/en/embedded-software/stsw-stm32054.html) is the upstream starting point. Do not copy the vendor SDK into Git.
- ESP8266: MicroPython 1.20.0 **on the device**, `mpy-cross` 1.20.0 for Xtensa, plus `mpremote` for deployment. This build does not alter the device's interpreter. Use the MicroPython image appropriate to the installed hardware and Flash capacity.
- STM32 deployment: install STM32CubeProgrammer CLI and use SWD. Connect only the intended target or select the probe explicitly.

## Build / 双端构建

From the source tree, adapt the arguments to your installations. The examples below are PowerShell; names inside angle brackets are placeholders, not literal file names.

```powershell
python tools/build_firmware.py --uv4 "<UV4.exe>" --vendor "<extracted vendor SDK>" --mpy-cross "<mpy-cross 1.20.0 executable>"
python tools/verify_release.py --payload build/v1.1.0
```

Build one target with `--only stm32` or `--only esp8266`. Outputs are `build/v1.1.0/stm32` and `build/v1.1.0/esp8266`, each with `SHA256SUMS` and sanitized build information. Use `--out` to select a fresh path. The build verifies the HEX checksum, reset vector and programmed address range before producing the STM32 payload. ESP modules are compiled for Xtensa with the ABI from MicroPython 1.20.0.

**Network boundary:** the retained MicroPython 1.20 ESP8266 direct-weather client does not validate server certificates. Do not supply real credentials over an untrusted network. Keep the API key empty for offline mode, or deploy an independently trusted, configured local relay. Do not expose the read-only status endpoint to the Internet.

## Deploy / 烧录与热点

Generate private network configuration outside the repository. Use your own Wi‑Fi network or hotspot, and a weather provider key only if needed. Never copy your real configuration to README, screenshots or Git.

```powershell
python tools/configure_network.py --out "<private folder>/config.py"
python tools/flash_firmware.py stm32 --probe "<selected SWD probe>" --programmer "<STM32CubeProgrammer CLI>"
python tools/flash_firmware.py esp8266 --port "<selected serial port>" --config "<private folder>/config.py"
```

The commands above are **dry runs**; verify target and backup before adding `--apply`. The STM32 deployment writes only touched pages and verifies, without requesting mass erase. ESP deployment writes and verifies an inactive resource slot before switching; use the explicit `--rollback` command with the same serial target and `--apply` to return to a prior verified slot if one exists. Before the first provision, back up your original full ESP filesystem independently. The tool preserves any existing unmanaged main.py and refuses to overwrite it; prepare a fresh filesystem or a spare board for a first candidate flash. A factory-wiped board must already have the matching MicroPython interpreter and enough free space for the payload. Do not install a test-on-boot marker.

If dry run fails, check checksums or required files rather than bypassing verification. After upload, work through the [hardware checklist](validation.md). Keep device backups and credentials outside the public tree.


For the independent browser quick check, install Node 22 or newer and run `node tools/test_demo.mjs "<Chromium-compatible browser>"` from the project root. It serves only the demo and its two assets on an ephemeral loopback port, opens a temporary browser profile, and asserts desktop/mobile layouts plus the focus and ring interactions.
