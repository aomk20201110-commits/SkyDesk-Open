# Verification / 验证

## Historical physical baseline / 原验收机

The accepted device used ESP8266 release-candidate runtime files and the later accepted STM32 UI build. Historical ARMCC report: 0 errors / 0 warnings; Code 25,276 B, RO 29,932 B, RW 304 B, ZI 15,792 B; original programmed HEX ended at 0x0800D7F4, below the journal. The acceptance archive records SWD programming/readback, the ESP runtime on the actual board, Wi-Fi, weather and HTTP 200. These are not public-image results and the original image is not distributed. Summary: [historical evidence](verification.json).

## v1.1.0 local candidate / 本轮升级

See [controlled before/after tests](benchmarks-v1.1.md) and the [candidate’s build information and SHA-256](build-evidence-v1.1.json). ARMCC rebuilt the application with 0 errors and 0 warnings: 50,580 programmed bytes, ending before 0x0800C594 (exclusive upper bound), with 12,908 bytes of address space before the settings journal. RW + ZI is 16,104 B, eight bytes above the previous link; it is not runtime stack or heap measurement. The ten ESP8266 modules were built for MicroPython 1.20.0. No USB-UART target or ST-Link was recognized when the candidate was checked; no new electrical test or flash was attempted.

## v1.0.0 public build baseline / 上轮基准

| Check | Result |
| --- | --- |
| Keil rebuild using replacement assets and pinned vendor inputs | Arm Compiler 5.06 update 7 (build 960); 0 errors, 0 warnings. Code 25,260 B, RO 24,792 B, RW 304 B, ZI 15,792 B. |
| STM32 image inspection | 50,128 bytes in Intel HEX data records; 0x08000000–0x0800C3CF inclusive. Settings start at 0x0800F800. |
| MicroPython application | Ten Xtensa modules compiled with mpy-cross 1.20.0 (mpy v6.1); ESP startup stub, dashboard and resource pair packaged. |
| Host regression | 12 firmware tests: CRC/ACK, retry and error handling, weather bounds, dashboard listener lifecycle, audio truncation, selector recovery, checksum tampering and HEX protection. |
| Release media | 40 graphics blocks and 164 audio slots validated. Host C decoder replay checked 19,318 ADPCM blocks; 13 malformed media cases were rejected. |
| Native C host test | Replayed queue backpressure, duplicate ACK, dual-stream mix and Flash record validation. Rejected 24 interrupted writes and 48 record bit flips in the host harness; these are not electrical power-cut or endurance tests. |
| Product walkthrough | Headless Chromium-family browser tested at 1,100 and 390 CSS pixels; focus, light toggle, keyboard and local-only loading checked. This is not an electrical simulation. |
| Programming | STM32 and ESP dry-run checks passed; no compatible probe or serial target was detected for fresh physical verification. |

[Coded build evidence](build-evidence.json) captures the rebuild and candidate checksums. A clean host build does not verify speaker continuity, GPIO timing or Wi-Fi recovery on the physical hardware. The original hardware proof and the fresh public build are separate evidence.

## Bench checklist / 实物复验清单

Record board revision, firmware checksum, whether each step was a host/simulated/physical check, and outcome. Do not include serial numbers or network credentials in evidence.

1. Save the old ESP filesystem and STM32 settings. Verify the candidate checksum and HEX range before programming.
2. Boot offline: OLED and keypad, RTC, focus timer, alarm, room sensors, then ring.
3. Bring Wi-Fi up, obtain valid current weather and a forecast, open the LAN status page, then remove/restore Wi-Fi. Confirm stale data is not displayed as a fresh reading and time/local controls remain available.
4. Run audio and the light ring together; check prompt priority, volume changes and absence of obvious underruns during a full track/alert transition.
5. Power cycle after saving settings. For integrity stress, interrupt a write only on a disposable/test setup with a saved settings backup; verify the prior committed record is selected.
6. Verify firmware rollback from a backed-up, matching image. Do not erase the journal by default.

Do not treat the browser walkthrough as a simulator or any part of this checklist.

