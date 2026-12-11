# Wiring / 硬件接线

This is a signal map for the accepted firmware family, not a substitute for a board schematic. **Power down before connecting modules. Connect common ground first; use 3.3 V logic for the two controllers.** Check each module's actual power and logic-voltage ratings.

| Function | Source | Destination |
| --- | --- | --- |
| SPI clock | ESP8266 GPIO14 | STM32 PB13 / SPI2 SCK |
| SPI ESP → STM32 | ESP8266 GPIO13 | STM32 PB15 / SPI2 MOSI |
| SPI STM32 → ESP | STM32 PB14 / SPI2 MISO | ESP8266 GPIO12 |
| Chip select | ESP8266 GPIO4 | STM32 PB12 / SPI2 NSS |
| Indoor temperature/RH | DHT11 DATA | ESP8266 GPIO5 |
| Main I²C clock/data | STM32 PB6/PB7 | OLED 0x3C, BH1750 0x23, MPU6050 0x68, PCF8574 input/keypad 0x20/0x24 |
| RTC I²C clock/data | STM32 PB10/PB11 | DS3231 0x68 |
| Ring data | STM32 PB8 | WS2812 DIN, suitable level translation for a 5 V ring when required |
| Audio | STM32 PA8 / PWM | Filter/coupling and an appropriately rated amplifier, then speaker |
| Programming | SWDIO/SWCLK + ground | STM32 debug header; follow the probe’s target-reference requirements |

I²C addresses are 7-bit. The RTC and motion sensor share 0x68 but use separate buses. Pull-ups must go to a logic-safe rail. Do not connect a low-impedance speaker directly to PA8. Supply the ring and amplifier for their own load, rather than drawing power from a GPIO. Use the GPIO numbers, not similarly named module silkscreen labels.

```mermaid
flowchart LR
  E["ESP8266<br/>GPIO14,13,12,4"] <-->|SCK / MOSI / MISO / CS| S["STM32<br/>PB13,15,14,12"]
  D["DHT11"] -->|GPIO5| E
  S -->|PB6/PB7| I["OLED · sensors · keypad"]
  S <-->|PB10/PB11| R["DS3231"]
  S -->|PB8| L["Level translation as needed → WS2812"]
  S -->|PA8| A["Filter → amplifier → speaker"]
```

Bring up one subsystem at a time: power and ground, OLED and keypad, RTC and sensors, then SPI bridge, then lighting/audio. Verify the actual assembly before attributing a fault to software. [Deployment](build.md) · [Verification checklist](validation.md)

