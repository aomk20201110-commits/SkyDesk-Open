# v1.1.0 evidence · 优化前后对照

Baseline: the preserved v1.0.0 source candidate. Both sides use the same input and host harness where a comparison is shown. These figures are not physical performance measurements.

| Check | v1.0.0 | v1.1.0 candidate | Meaning |
| --- | ---: | ---: | --- |
| OLED partial clock change, e.g. 12:34 → 12:35 | 63 bytes / 12 I²C transactions | 51 / 6 | Byte count from actual C rendering and a mocked bus |
| OLED changes at opposite ends of one page | 139 / 4 | 16 / 4 | Avoid sending long unchanged spans |
| OLED full-screen change | 1,112 / 32 | 1,080 / 16 | Batch command bytes; unchanged screen remains 0 / 0 |
| ESP dashboard idle: 250 polls at 40 ms | 250 address queries | 10 | Repeated address discovery throttled; host instrumentation |
| HTTP chunked body of 4,096 B | 4,096 B largest individual read | 256 B | Read size, **not** peak or free heap |
| Transient SPI read error with two active streams | 0 retained | 2 retained | Recovery test; pending payload re-used |
| Packed 40-block atlas | 12,658 B | 12,468 B | Redrawn art plus minimum-size parse for same runtime format |
| 164-slot audio bank | 502,268 B | 502,268 B | New loop envelopes, same storage and device contract |

On identical new art, the old greedy encoder needs 14,099 B; the minimum-byte parser needs 12,468 B (11.57% less). All six synthesized loops now have a zero end-to-start decoded step in the fixture, versus 2–29 PCM counts before. This metric does not predict audibility on the device.

## What the tests establish

- **STM32:** verify 36,525 Gregorian dates in the supported RTC century, repeat/day transitions, invalid RTC data, long tick counter wrap, paused-focus accumulation and snooze surviving normal navigation in the C harness. These check application logic, not the DS3231 oscillator or actual key bounce.
- **ESP8266:** verify transient SPI loss, truncated stream isolation, stale weather/date validity, dashboard address polling, and weather response bounds on the host. Real heap fragmentation, end-to-end data age and network recovery time are not measured.
- **Audio/media:** exercise actual C atlas/ADPCM decode and mix inputs on a host CPU. No claims about acoustic output, exact click audibility, or device underflow rate.
- **Bench:** use [physical verification](validation.md) with the candidate's exact hashes. Capture OLED and SPI traffic with external instruments for a true timing comparison. If testing concurrency, run music plus announcements while rendering a scene and forcing one network disconnect/reconnect; record underflow count, key latency, and retained settings against baseline on the same wiring.

## Reproduce

```text
python tools/verify_release.py
python tools/test_stm_timing_display.py --baseline <preserved v1.0.0 source ZIP>
python tools/test_firmware.py --compare-esp-baseline <preserved v1.0.0 source ZIP>
```

With a supported browser executable, add `--browser`; with already built dual firmware directories, add `--payload build/v1.1.0`. The unified command validates deployable file names, checksums, and application address limits. It never attempts to flash or open a serial port.

