# Portfolio materials · 简历与面试

**晴时 SkyDesk｜STM32F103C8 + ESP8266 异构桌面终端**

- 设计双 MCU 分工，将网络与文件读取隔离于 OLED、按键、音频和灯环的实时控制；用 SPI、CRC16、序号 ACK 和队列容量反馈维护双向通信。
- 实现 IMA ADPCM 流式传输、双路音频解码混音、OLED 局部更新和压缩图集按需解包；使用独立的双页 Flash 日志保留设置。
- 构建可复现发布与验证流程。以同输入做 C 总线回放，时钟单次刷新由 12 次 I²C 事务减至 6 次；注入一次 SPI 读取异常时保留两个活动音频流。均为主机验证；原样机实物验收另列。

面试时可带一张[架构图](architecture.md)、一个[边界对照](benchmarks-v1.1.md)和一段[源码级设计解释](engineering-interview.md)，不要把主机回放数字描述为硬件实测。

