# USB Link 2.0 · Windows 图形版

让 ChatGPT 桌面应用和网页通过手机 USB 共享的 HTTP 代理连接网络，同时保留电脑的有线连接。支持直连、GPT 专用和全局系统代理，界面显示网卡状态、自动切换和代理检测。

**[下载 Windows x64 正式版 ZIP](https://github.com/Schrieffer123/USB-ChatGPT/releases/download/v2.0.0/USB-Link-2.0.0-Windows-x64.zip)** · [发布记录](https://github.com/Schrieffer123/USB-ChatGPT/releases/tag/v2.0.0)

## 快速开始

1. 下载上方 ZIP 并全部解压到普通文件夹。无需安装 Python、开发工具或旧版。GitHub 自动生成的 Source code 压缩包仅供开发使用。
2. 在安卓手机上开启 USB 网络共享和 HTTP 代理共享，端口设为 **27890**。电脑应识别到一张 RNDIS 网卡。有线连接可选。程序不包含 VPN 服务。
3. 保存工作，完全退出已打开的 ChatGPT 桌面端。双击 **USB-Link.exe**，选择 **GPT 专用**。Windows 请求管理员确认时核对操作，服务需要管理本工具的出站规则。可直接用遵循系统代理设置的浏览器访问 [ChatGPT](https://chatgpt.com/)。支持的桌面版会尝试自动启动。
4. 点击 **开始检测** 查看站点和连接信息。检测通过只表示当时可达，不能证明所有应用的实际出口或手机 VPN 状态。

## 模式与恢复

| 模式 | 行为 |
| --- | --- |
| 直连 | 关闭本工具设置的代理，按默认网络连接。 |
| GPT 专用 | 代理桌面端和匹配 ChatGPT 相关域名的网页请求。其他应用访问相同域名也可能匹配。 |
| 全局代理 | 使用当前用户的 Windows 系统代理。自带代理设置、UDP 和部分游戏不一定跟随。 |

**拔掉 USB 后，ChatGPT 可以经有线网络直连。** 拔掉网线后，其他应用可以使用手机共享流量。自动切换按网卡连接状态判断，不区分家庭或校园网络。仅在允许使用此功能的网络上运行。

关闭主窗口会保留后台。重新启动 Windows 后请再次打开程序并启动自动切换。退出或卸载前先保存工作，退出 ChatGPT 和主窗口，双击同目录的 **Restore.cmd**，确认恢复后再删除文件夹。意外退出后如果网络异常，也可使用此入口。恢复只处理本版本管理的配置和规则。

## 系统要求和限制

- 面向 Windows 11 x64，依赖系统自带的 Windows PowerShell、curl.exe、Windows 防火墙和管理员确认。当前版本未做代码签名。
- 适用于一张有线网卡和一张 RNDIS 网卡。请勿与其他代理工具、旧版或其他自动代理配置同时使用。已有外部代理时请自行确认配置。
- 双网代理模式会建立 USB Link 2 组的出站规则，限制 USB 网卡公网直连，并按检测到的程序路径限制 ChatGPT 和 Codex 的有线连接。规则可能影响同机其他用户或应用，异常中止后可能保留。程序不保证严格隔离。手机代理不可达时，相关请求可能失败。
- 本机转发和代理配置端口为 37981 和 37982，只监听本机。日志和状态位于 %LOCALAPPDATA%\ChatGPT-USB。网络变化时会话可能需要刷新。
- 升级前请使用旧版本自身的撤销工具恢复网络并退出旧后台。1.4 Guard 用户请先运行旧版 Undo-Isolation.cmd。使用过定制 Python 脚本的用户需要另行核对其 GPTUSB-7D2C 规则。
- 独立第三方项目，与 OpenAI 无隶属关系。

## 源码

在 Windows x64 和 Python 3.13 环境下进入 [usb-link](usb-link/) 并运行 Build.cmd。构建产物位于 dist 目录。运行 USB-Link.exe --selftest 可执行无网络切换的资源及子进程自检。

[旧版 1.4 文档](docs/guard-1.4.md) · [旧版发布](https://github.com/Schrieffer123/USB-ChatGPT/releases/tag/v1.4) · [MIT 许可证](LICENSE)
