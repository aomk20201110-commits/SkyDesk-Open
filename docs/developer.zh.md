# 晴时 SkyDesk · 开发者指南

[English build guide](build.md) · [架构、时序和内存布局](architecture.md) · [接线表](hardware.md)

## 两端怎么分工

ESP8266 是 SPI 主机，负责 Wi‑Fi、天气校验、DHT11、局域网监测页和从文件流式读取音频；STM32 是 SPI 从机，负责 RTC、OLED、按键、专注与闹钟、ADPCM 双路解码混音和灯环时序。断网时天气不可更新，但本地控制不等网络。

- **追通信问题：** 从 `audio_dual.py` 对照 STM32 的 `main.c`、`audio_port.h`。正常状态帧长 32 字节、遥测快照长 48 字节；音频一次最多送四块。先看 CRC、ACK 序号和队列空间，不要靠延时掩盖丢包。
- **改图形和声音：** 优先编辑 `tools/scene_assets.py` 与 `assets/source`；不要在生成后的头文件手改数据。音频库和索引必须同批生成。公开版素材和原验收素材彼此独立。
- **改设置或启动：** STM32 应用不能覆盖 `0x0800F800` 起的两页日志。记录先写有效载荷和 CRC，再写提交半字。ESP 受管更新先写并回读验证非活动槽，再切换启动标记；首次安装不覆盖现有非受管 `main.py`。
- **改网络：** 局域网监测仅供受信任网络使用。旧版直连天气客户端不校验服务端证书，真实天气密钥不要用于不可信网络。凭据只放部署私有文件，不能进 Git。

## 构建、烧录、验证

1. 安装 Python 3.10+、Keil µVision 与 Arm Compiler 5.06 update 7 (build 960)，从授权渠道获取 [8 个匹配的 SDK 文件](../firmware/STM32/vendor-inputs.json)。ESP8266 运行 MicroPython 1.20.0；使用同版本的 `mpy-cross` 生成 Xtensa 模块。
2. 执行 [构建命令](build.md)，核对两份 `SHA256SUMS` 和 HEX 范围。运行 `python tools/test_firmware.py`；安装宿主 C 编译器后，运行 `python tools/test_media.py`、`python tools/test_native_core.py`。
3. 执行 [烧录 dry run](build.md)，备份原设备，再明确选择硬件加 `--apply`；如没有硬件，不视为烧录或实物验收。用 `tools/configure_network.py` 交互式创建私有热点配置。
4. 按[实物复验表](validation.md)测试断网、恢复、RGB 与音频同开、交互与掉电设置。测试时间、耗电和峰值堆内存没有测就不填。
5. 如需交付源码候选包，在 Git 工作树运行 `python tools/export_candidate.py --out <新的本地 ZIP>`，不要直接压缩工作目录。正式开源许可证和公开发布需要项目权利人授权。

