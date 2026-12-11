# 齐我输入法 · 下载

Qiwo Input Method —— 基于 [RIME | 中州韵输入法引擎](https://rime.im)、
默认搭载[白霜拼音](https://github.com/gaboolic/rime-frost)的跨平台输入法。
数据完全本地处理，支持自托管 WebDAV 跨设备同步词库与配置。

## 下载

所有版本见 [Releases 列表](https://github.com/LeaWron/qiwo-releases/releases)，按 tag 前缀区分端。
各端版本号独立递增，互不相干。

| 平台 | tag 前缀 | 当前 | 说明 |
|------|----------|------|------|
| Windows | `win-v*` | 0.2.17.1 | 单个安装器，内含 x64 与 32 位组件；ARM64 的 Win11 装 x64 那份。可与小狼毫共存 |
| macOS | `mac-v*` | 0.1.5 | 压缩包附 `install.sh`；macOS 13.0+，通用二进制（Intel / Apple Silicon） |
| Linux / IBus | `ibus-v*`（历史 `lin-v0.1.0` 至 `lin-v0.1.9`） | [0.1.7](https://github.com/LeaWron/qiwo-releases/releases/tag/lin-v0.1.7) | IBus 引擎；压缩包附 `install.sh`，装到 `/usr` |
| Linux / Fcitx5 | `fcitx5-v*` | [0.1.8](https://github.com/LeaWron/qiwo-releases/releases/tag/fcitx5-v0.1.8) | Ubuntu 26.04 amd64 / X11；独立 deb，内置助手；Qt 私有 ABI 6.10.2 |
| Android | `android-v*` | [0.2.11](https://github.com/LeaWron/qiwo-releases/releases/tag/android-v0.2.11) | 单 APK，装完即用（内置白霜）；Android 6.0+，四个 ABI 各一个包 |
| Android 助手插件 | `companion-android-v*` | [0.1.18](https://github.com/LeaWron/qiwo-releases/releases/tag/companion-android-v0.1.18) | 独立 APK，需输入法 0.2.11；与本体使用相同 ABI |
| 桌面助手 | `companion-v*` | [0.1.18](https://github.com/LeaWron/qiwo-releases/releases/tag/companion-v0.1.18) | 内置助手，四个桌面端均可独立更新，见下 |

### 桌面助手首次随输入法安装，之后独立更新

`companion-v*` 这个通道是给构建流程用的：Windows / macOS / Linux 的输入法安装包
都已经把助手打包在里面，装完输入法就有，从输入法托盘菜单的「齐我助手」打开。

Windows、macOS、IBus 和 Fcitx5 助手均支持在助手内独立检查更新和自更新。
旧的 macOS、IBus、Fcitx5 用户先分别升级输入法到 0.1.5、0.1.7、0.1.8，获得支持独立更新的助手；
之后点击「更新助手」即可独立升级，无需更新输入法。Linux 和 macOS 将新版存放在用户数据目录，
校验附件与启动结果后切换；失败保留现有版本。各端构建统一锁定共享助手的正式版本与源码提交。
Android 0.2.11 起支持独立助手插件；旧版用户先升级本体，再从助手内检查更新安装插件，见下方说明。

### 安装

- **Windows**：运行 `qiwo-*-installer.exe`
- **macOS**：解包后 `./install.sh`（不提供 dmg：没有代码签名，dmg 装法容易被系统拦下）
- **Linux / IBus**：解包后 `./install.sh`，然后在 IBus 设置里添加「齐我输入法」
- **Linux / Fcitx5**：安装对应 deb 后，以普通用户运行 `qiwo-fcitx5-setup enable`；已有其他 Fcitx5 配置时先阅读安装说明
- **Android**：按机器架构选 APK（不确定就选 `arm64-v8a`）

> Windows 提示「未知发布者」、macOS 提示无法验证开发者均属预期（未做代码签名，
> macOS 首次运行按 `install.sh` 提示放行）；
> 与原版小狼毫共存安装没问题，但两者共享 Rime 用户目录，**不建议同时运行**。

Android 的 APK 全部由同一个证书签名（SHA-256
`1c1b542012c0a362445ec828e7acb76bcbe238cc39bc5b30bf920f98c0ab0780`），
换版本可以直接覆盖安装。发布流程会逐个校验这个指纹，签错 key 的包发不出来。

## 更新

已发布的 Windows、macOS、IBus 和 Android 通道支持应用内更新：

| 平台 | 入口 | 机制 |
|------|------|------|
| Windows | 托盘菜单「检查更新」 | WinSparkle，读 `appcast/win.xml` |
| macOS | 输入法菜单「检查更新」 | Sparkle，读 `appcast/mac.xml`，更新包经 Ed25519 签名 |
| Linux | IBus 面板「检查更新」 | 拉起齐我助手 → 下载安装包 → `pkexec` 提权安装 → 重启 ibus |
| Android | 设置 → Qiwo → 检查更新 | 优先读取公开发布索引，下载对应 ABI 的 APK 后调起系统安装器；打开设置界面时也会自动检查，每天最多一次 |

齐我助手里的「检查更新」会同时报告助手和本机输入法的版本。四个桌面端均可独立更新助手，
「更新助手」和「更新输入法」分别操作；Android 0.2.11 起也支持独立助手插件更新。0.1.15 起，助手优先读取公开静态发布索引，并缓存
查询结果；GitHub Releases API 作为备用，减少共享出口 IP 的 API 限流影响。下载完成后
校验发布清单、大小和 SHA-256，失败时保留现有助手。

Windows 另有测试通道 `appcast/win-testing.xml`，在注册表
`HKCU\Software\Qiwo` 下把 `UpdateChannel` 设为 `testing` 启用。

## 致谢

Qiwo 构建于以下开源项目之上：[librime](https://github.com/rime/librime)、
[weasel](https://github.com/rime/weasel)、[squirrel](https://github.com/rime/squirrel)、
[ibus-rime](https://github.com/rime/ibus-rime)、
[fcitx5-android](https://github.com/fcitx5-android/fcitx5-android)、
[rime-frost](https://github.com/gaboolic/rime-frost) 等。各端源码依相应
开源许可证（GPLv3 / LGPL-2.1 等）提供。

## Fcitx5 发布通道

当前版本为 **[0.1.8](https://github.com/LeaWron/qiwo-releases/releases/tag/fcitx5-v0.1.8)**，使用独立的 `fcitx5-v*` 标签。下载 [amd64 deb](https://github.com/LeaWron/qiwo-releases/releases/download/fcitx5-v0.1.8/qiwo-fcitx5_0.1.8_amd64.deb) 和 [SHA-256 校验和](https://github.com/LeaWron/qiwo-releases/releases/download/fcitx5-v0.1.8/release-SHA256SUMS.txt)，在下载目录执行：

```sh
sha256sum -c release-SHA256SUMS.txt
sudo apt-get --no-remove --no-install-recommends install ./qiwo-fcitx5_0.1.8_amd64.deb
qiwo-fcitx5-setup enable
```

启用命令以桌面用户运行，保存工作后重新登录 X11。0.1.1 已通过旧版升级、设备 ID 与词库保留、重启后的自动启动，以及 Qt6 / GTK3 系统输入验收。当前只支持 Ubuntu 26.04 amd64 / X11，Wayland 和其他发行版尚未验收。

源码与构建说明位于 [qiwo-fcitx5](https://github.com/LeaWron/qiwo-fcitx5)（当前为私有源码仓库）。

0.1.2 起支持应用内更新：打开“齐我输入法设置”自动检查版本，或从托盘“检查更新”进入，有新版本时点击“立即更新”并完成系统授权。下载先校验，安装前备份词库，完成后恢复输入法并重新打开助手。0.1.1 首次升级需要手动安装最新版。Fcitx5 请使用 `fcitx5-v*` 更新包；IBus 包使用 `ibus-v*` 或历史 `lin-v*` 标签。升级前结束输入和同步、关闭助手并退出 Fcitx5；安装新包后运行 `qiwo-fcitx5-setup enable`。回退使用 `qiwo-fcitx5-setup rollback`，用户词库与设备 ID 保留。

0.1.3 起支持定时自动同步：在设置中填写自动同步间隔并保存，0 关闭，1–10080 分钟开启。由 Fcitx5 本体执行，关闭助手仍有效；输入、部署或更新期间延后，失败后按间隔重试。旧配置默认关闭。

桌面助手统一使用 `companion-v*` 发布基线：三端构建与附件校验齐全后才公开，各输入法固定版本及源码提交取用，禁止某端先分发尚未正式发布的助手版本。输入法整包版本与助手版本分别显示。

Fcitx5 0.1.8 内置已正式通用发布的齐我助手 0.1.17，直接取用公开的同一 Linux 二进制；检查更新同时报告助手与输入法版本，支持独立更新助手。

助手 0.1.12 的同步内容管理四端统一：Windows 0.2.15、macOS 0.1.2、IBus 0.1.4、Fcitx5 0.1.5 均接入本体执行。请同时升级助手和输入法本体，再使用清理；旧本体会显示升级提示。

助手 0.1.13 更新清理说明：先备份到本机，再删除所选残留。备份不参与 WebDAV 同步，也不会自动删除；旧设备再次同步时，文件可能重新出现。Windows 0.2.16、macOS 0.1.3、IBus 0.1.5、Fcitx5 0.1.6 统一内置该版本。

Android 0.2.7 支持自定义自动同步间隔：在 WebDAV 同步设置中填写分钟数，最小 15 分钟，默认 360 分钟。自动同步开关独立控制启用状态；修改间隔后更新已有后台任务。系统省电策略可能延迟实际执行。旧配置继续使用原有 6 小时周期。


助手 0.1.14 与 Windows 0.2.17、macOS 0.1.4、IBus 0.1.6、Fcitx5 0.1.7 接入安全同步：至少 5 秒无输入且无组词/候选状态后导出，网络期间允许输入；只合并实际变化的其他设备学习快照，等待真实完成后确认。同步结束不再无条件完整部署。配置、方案与基础词典的实际本机变更保留为待部署，重启、后续无变化同步、失败和取消都不会误清除；通过查看变更文件、重试合并和立即部署处理。设备备份缓存和未知用途文件保留检查记录。手动部署只清除开始时捕获的变更。


Android 0.2.8 采用相同同步规则：安全导出和词库合并均等待至少 5 秒输入空闲，网络期间正常输入，真实合并完成后才确认；同步后不再自动完整部署。待部署文件、待合并快照及各阶段结果重启后保留，提供查看文件、重试合并与“立即部署 Rime”。取消已开始的词库写入会等待安全结束。Android 应用设置仍使用独立的“手动应用”入口；自动同步自定义间隔继续保留。四个 ABI APK 已校验使用原有签名证书，可直接升级。

Android 0.2.10 内置共享齐我助手 0.1.16：设置 → Qiwo → 齐我助手，可管理同步内容、预览并清理旧设备残留、查看待合并和待部署状态。修复原生状态读取层级错误导致清理误报“其他维护任务占用”的问题，清理后自动刷新实际文件列表并显示结果。

设置 → 高级 → 接收测试版更新，默认关闭。打开后，输入法和助手的检查更新会包含 RC 版本，按 `0.2.10 < 0.2.11-rc1 < 0.2.11-rc2 < 0.2.11` 升级。RC 与正式版都递增 Android 安装版本码，保持原有签名。此前 0.2.9 为未正式发布的候选包，0.2.10 可覆盖升级；若旧候选版在安装前等待输入空闲时卡住，可从公开发布页直接安装一次，后续更新使用修正后的应用内流程。

### Android 独立助手插件

正式提供 [输入法 0.2.11](https://github.com/LeaWron/qiwo-releases/releases/tag/android-v0.2.11) 和 [齐我助手插件 0.1.18](https://github.com/LeaWron/qiwo-releases/releases/tag/companion-android-v0.1.18)。首次先升级输入法，再安装对应 ABI 的助手插件；此后界面与共享管理核心可以独立更新。词库、WebDAV 设置、设备 ID、同步调度和原生维护状态继续由输入法保存。未安装插件时仍可使用内置助手。

应用内安装：检查更新并升级输入法 → 设置 → Qiwo → 齐我助手 → 检查更新 → 更新助手。每次 APK 安装需完成 Android 系统确认，也可从上述发布页按顺序手动安装。正式版无需开启「接收测试版更新」，可直接覆盖 RC。插件使用独立的 `companion-android-v*` 通道，桌面助手正式版仍为 0.1.17。

49 项 Android 单元测试和 5 项原生插件、管理测试通过，验证了同进程替换核心、保留本体版本和同步配置，以及真实备份删除设备残留。所有 8 个 APK 已校验原有签名、源码身份、安装版本码和完整性；RC 手机使用反馈未发现问题。


### Windows 0.2.17.1 同步修复

自动与手动同步统一覆盖学习词库快照、`*.custom.yaml` 和 `custom_phrase.txt`；修复大写设备 ID 导致本机 `sync/` 快照漏传。学习词库按需合并，配置变更仍需手动部署。Windows 10 x64 原生同步回归、定时器同步和安装包内容校验通过，程序内部文件版本与安装版本统一为 `0.2.17.1`。
