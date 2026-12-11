# Engineering design · 技术讲解

SkyDesk is a desk device, not a general-purpose smart speaker. Whether the network is fast, slow, or absent should not determine how a physical button, alarm, or timer feels.

## 1. Separate what must run on time from what may stall

The STM32 retains local time, reads the keypad and sensors, renders a monochrome display and services the audio PWM. ESP8266 handles Wi-Fi, provider I/O, the monitor page, and filesystem reads for audio. This keeps a slow weather request out of the clock and keypad execution path. The trade-off is another chip, a protocol to maintain, and a need to define which side owns each piece of state.

The SPI slave validates CRC and enqueues data; it does not do ADPCM decode in the receive interrupt. The configured interrupt priorities put SPI2 first, then chip-select edge EXTI, 12 kHz audio TIM2, and the millisecond timer TIM3. The master retains a pending batch until a valid acknowledgement says it was accepted. ESP can retry without replaying already accepted blocks. The local clock, alarms, and timer remain independent of the network service. The public smoke test is not a proof of interrupt latency.

## 2. Keep media working sets small

Each IMA ADPCM record stores an initial predictor, step index, and packed deltas. 47 PCM samples occupy 26 bytes, versus 94 bytes as signed 16-bit PCM (3.62× smaller per block, before index overhead). A block has local decoder state, so a later valid block is not dependent on decoding every preceding block. A music stream at 4 kHz and prompt stream at 6 kHz require about 213 blocks/s combined. A full four-block message is 111 bytes, which corresponds to about 5.9 kB/s for audio messages alone. That is a wire-load estimate, not tested SPI goodput: the return reads, chip-select gaps, software SPI execution and status traffic are additional.

The 128-slot ring buffers use one slot to distinguish full from empty: 127 blocks nominally cover about 1.49 s at 4 kHz or 0.99 s at 6 kHz. That is maximum stored audio, not measured end-to-end latency. Separate queues let the renderer mix tracks and prompts without blocking a filesystem read inside an interrupt.

An OLED frame is 1,024 bytes. Dirty spans compare desired and last transferred bytes instead of blindly rewriting the screen. The compressed atlas separates map layers and sprite blocks, with bounded caches; the difference between compressed size and the total decoded size is not SRAM savings, since the design never holds all decoded blocks simultaneously. See [verification](validation.md) for aggregate data and where it was measured.

## 3. Recover without trusting incomplete state

- **Wire data:** CRC rejects corrupted frames, sequence/ACK distinguishes retries and queue capacity controls backpressure. This is integrity against accidental corruption, not cryptographic authentication.
- **STM32 Flash:** keep settings outside the application region. A record carries a sequence number, CRC and commit halfword; a torn record is ignored. Alternate pages allow the last committed record to survive rollover. Host fault tests do not quantify actual erase lifetime or power-cut tolerance.
- **ESP installation:** write an inactive slot, verify every payload, then switch the selector. The existing unmanaged boot file is not overwritten. The previous managed slot is useful for rollback but is not a replacement for an external backup.
- **Weather:** distinguish fresh data from local/offline state. Network reconnect and audio coexist in firmware, but host fault injection is not evidence of hardware jitter or field reliability.

## Interview walkthrough / 面试讲法

**60 seconds:** “这是一个不靠手机操作的桌面终端。最重要的取舍是把可能阻塞的网络和文件系统从实时外设里分开。ESP 送带 CRC 和序号的音频块，STM32 只在中断里验包入队，之后按时解码和混音。OLED 只刷新变化区域，设置用双页日志防止半写记录被当成有效。我们不只做出界面：固件可重建，协议和断写都有可复跑的故障测试。”

**If asked what to do next:** put a logic analyzer on SPI and OLED, record queue low-water marks, and make an intentional time-stamped coexistence test: Wi-Fi reconnect while music and prompts overlap and the scene renders. Compare underruns and input latency to the same hardware on the baseline build. A Host GCC pass or a higher nominal bus speed cannot substitute for that measurement.

**Interview boundaries:** show the actual STM32 and ESP build report; separate simulated bus counts and host native-C tests from original device acceptance and any representative lab measurements. Only claim individually owned contributions you can explain.

