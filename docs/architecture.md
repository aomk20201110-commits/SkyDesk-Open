# SkyDesk engineering / 工程说明

![Network, real-time I/O, storage and transport responsibility](media/system.svg)

## Transport / 双向 SPI

The ESP8266 is the SPI master (software SPI, mode 0, configured for 1 MHz); STM32 SPI2 is the slave. Both the status/weather path and audio path validate CRC before committing state. CRC prevents accidental corruption; it is not authentication.

```mermaid
sequenceDiagram
    participant E as ESP8266 / SPI master
    participant S as STM32 / SPI slave
    E->>S: Status or weather frame (32 B)
    E->>S: Clock out STM32 telemetry
    S-->>E: Status snapshot (48 B)
    E->>S: Audio frame: sync, type, flags, n, n × 26 B, CRC
    E->>S: Clock out acknowledgement
    S-->>E: ACK, sequence echo, available slots
    Note over E,S: Keep a pending batch on retry; advance only on an accepted matching ACK
```

The 32-byte status frame has a validity bitmap. STM32 publishes a separate CRC-checked 48-byte telemetry payload. Audio batches hold one to four 26-byte blocks (maximum 111 B including framing), acknowledged with a sequence echo and receiver-capacity feedback. This lets the sender pace the independent buffers rather than schedule delivery on blind delays alone.

Sources: [ESP transport](../firmware/ESP8266/main.py), [audio sender](../firmware/ESP8266/audio_dual.py), [SPI receiver](../firmware/STM32/User/main.c), [telemetry and persistence](../firmware/STM32/User/product_port.h).

## Audio and display / 音频和显示

```mermaid
flowchart LR
    Files["ADPCM bank + index"] --> ESP["ESP: read ≤4 blocks"]
    ESP --> RX["SPI: CRC + enqueue"]
    RX --> M["Music queue"]
    RX --> A["Alert / voice queue"]
    M --> D["Timer: decode, resample, mix"]
    A --> D
    D --> P["TIM1 PWM → amplifier"]
    F["Packed atlas in Flash"] --> U["Bounded on-demand decode"]
    U --> B["Monochrome framebuffer"]
    B --> O["Differential OLED transfer"]
```

IMA ADPCM uses 47 decoded samples per 26-byte block; the 164-record catalog uses little-endian `<IIHH` (byte offset, byte length, sample rate, reserved). Music/voice sources use 4/6 kHz where specified by the slot; two 128-slot buffers use ring-buffer head/tail state, so their usable capacity is not 128 pending blocks each. No ADPCM decode in the SPI interrupt. The speaker path needs an amplifier, not a GPIO-driven load.

The monochrome OLED is 128×64 (1,024 bytes for one complete 1-bit frame). The 40-block atlas is decoded into bounded tile and sprite caches. TIM4 and DMA1 channel 7 drive the WS2812 output; RTC, sensors and the physical interface continue operating without network weather. A read-only LAN monitor on TCP 8080 is for a trusted local network, not direct Internet exposure.

## Memory and persistence / 内存与掉电

```text
STM32F103C8 physical Flash    64 KiB    0x08000000 … 0x0800FFFF
 ├── image ceiling          62 KiB    0x08000000 … 0x0800F7FF
 └── settings journal        2 KiB    0x0800F800 … 0x0800FFFF
      page A                 1 KiB    0x0800F800 … 0x0800FBFF
      page B                 1 KiB    0x0800FC00 … 0x0800FFFF

SRAM                         20 KiB
 └── original build RW + ZI 16,096 B  linker allocation, not peak stack/headroom
```

The settings record combines format/magic, sequence, CRC and a final commit halfword. Startup selects the newest valid record. Alternate pages let rollover retain the previous committed record until the new record is valid; recovery assumptions are distinct from a measured power-cut campaign. Avoid a mass erase when retaining settings.

ESP allocations are bounded by catalog reads, reusable packet buffers and staged service imports. Runtime free heap, endpoint return times and audio continuity should be measured on the board; static code review or compile success does not establish them.

## 中文概览

- ESP8266 管网络、天气校验、DHT11、局域网页和音频读取；STM32 管本机交互、OLED、RTC、音频解码混音和硬件时序。
- 32 字节下行状态帧与 48 字节上行遥测分开。音频批次校验后入队，ESP 按确认与剩余队列空间调整发送节奏。
- OLED 差分刷新，40 块图集按需解包。设置使用末端两页独立 Flash 日志，预留区不能被应用镜像覆盖。
- 原验收版的内存数据不等于公开版，更不是实机峰值。编译和实物测试分别见[验证记录](validation.md)。

