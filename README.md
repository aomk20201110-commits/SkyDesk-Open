[English](README_EN.md) · [用户指南](docs/user-guide.md) · [开发者指南](docs/developer.zh.md)

# 晴时 SkyDesk
**Embedded Smart Desktop Companion · 抬眼看天气，按键开始专注。**

来做 STM32 / ESP8266 天气时钟或电装实习？从[中文复现指南](docs/weather-clock-lab.md)开始：先试玩，再按模块接线、构建和验收。

一块 128×64 OLED、一圈状态灯和一组实体键盘。看时间、查天气、开始番茄钟，不用拿起手机；Wi-Fi 断开，本地时钟、按键和提醒仍然可用。

![真实固件绘制的六种桌面界面：时钟、天气、环境、专注、闹钟、声音](docs/media/oled-gallery.png)

这六幅图运行 STM32 固件的绘图代码并读取帧缓冲生成；时间和传感器读数为测试输入，不是实物照片。

**[产品介绍](docs/demo-showcase.html) · [交互体验](docs/demo.html) · [听一段原创短曲](docs/media/track-preview.wav)**  
下载后直接打开 HTML 即可离线体验，无需账号或启动服务。GitHub 文件浏览器显示 HTML 源码，不是已部署的网站。

| 桌面场景 | 试试看 |
| --- | --- |
| 开始一天 | 主页按 2 看天气，按 4 看室内读数。天气更新与本地控制分开工作。 |
| 专注工作 | 主页按 5、# 开始专注；可暂停、继续，用灯环反馈状态。 |
| 短暂休息 | 播放原创短曲，或切换[四个像素场景](docs/media/scene-preview.gif)。动画由发布版 C 渲染器在主机上生成，不是实拍。 |

## 一台设备，两种时序

STM32F103C8 负责按键、OLED、音频解码和外设时序；ESP8266 负责网络、天气校验和按需读取音频资源。带 CRC 的双向 SPI 帧同时传输命令、状态和分批 ADPCM 数据；通过确认与队列余量协调快慢两端。界面只刷新已变化的显示内容，图集按需解包，设置写入独立的 Flash 双页日志。

[系统架构与数据流](docs/architecture.md) · [工程权衡与面试讲解](docs/engineering-interview.md) · [性能与验证条件](docs/benchmarks-v1.1.md)

## 构建自己的晴时

1. 按[硬件接线](docs/hardware.md)核对电源、逻辑电平及外设连接。
2. 按[构建与部署指南](docs/build.md)准备工具链，生成资源并构建双端固件。刷写前备份已有内容，选择自己的目标设备；不要将网络凭据加入仓库。
3. 按[验证清单](docs/validation.md)复查显示、音频、并发负载和断网恢复。原样机验收、公开版本的主机回归和新版实物复验分开记录。

[发布文件与校验说明](releases/README.md) · [变更记录](CHANGELOG.md) · [资源与第三方许可](docs/licensing.md)

本仓库按 [MIT](LICENSE) 开放自有源码、文档和原创素材；[第三方许可](docs/licensing.md)保持不变。不提供预编译固件。
