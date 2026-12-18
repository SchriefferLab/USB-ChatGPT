# USB-ChatGPT 1.4 Guard

电脑同时连接有线网络和手机 USB 共享时，让指定的 ChatGPT 和 Codex 程序通过手机上的 HTTP 代理联网，其他应用继续使用系统原有的网络设置。

**[下载 Windows 64 位正式版 1.4（ZIP）](https://github.com/Schrieffer123/USB-ChatGPT/releases/download/v1.4/USB-ChatGPT-1.4-Windows-x64.zip)** · [放大查看图解](../guide.png)

解压后运行 USB-ChatGPT-local.exe。规则跨重启生效，卸载前先撤销。以下为操作示意图。

![四步使用与恢复指南](../guide.png)

这是一个第三方 Windows 工具。它按程序路径限制出站连接，不能隔离整台电脑，也不能保证其他应用始终走有线网络。

> 启用后，防火墙规则在退出程序或重启电脑后仍然有效。卸载、移动程序或换回旧版前，请先撤销隔离。

[Python 脚本修复版](../python-repair/) 供已安装旧版 Python 脚本及配套防火墙规则的用户更新。

## 使用条件

- Windows x64、.NET Framework 4.8、已启用的 Windows 防火墙。
- 手机开启 USB 网络共享，电脑识别为 RNDIS 网卡。手机上需另行运行可通过该网卡访问的 HTTP 代理。
- 在有权管理的设备和网络上使用。启用和撤销规则需要管理员授权。

## 编译与启动

1. 下载完整源码并解压，双击 src 目录中的 Rebuild.cmd。脚本调用系统 C# 编译器并运行本地自检。
2. 看到 Local build and test passed（编译和自检通过）后，回到项目根目录找到 USB-ChatGPT-local.exe。
3. 保存工作，从托盘退出 ChatGPT 和旧版启动器。以普通用户身份打开新程序，选择手机网卡并核对实际代理端口。
4. 点击「查看范围」，检查受影响的程序路径和网卡。确认后点击「启用隔离」，核对管理员授权提示。
5. 等待规则核对和代理连接检查。隔离检查未通过时，启动器会停止转发。

## 怎么检查和撤销

| 文件 | 用途 |
| --- | --- |
| Check-Isolation.cmd | 查看规则范围和当前状态 |
| SelfTest.cmd | 执行本地测试，不需要访问互联网 |
| Probe.cmd | 通过手机代理检查 chatgpt.com 的 TLS 连接，结果写入 Probe.log |
| Undo-Isolation.cmd | 撤销本工具标记的隔离规则 |

撤销前请先退出 ChatGPT。在启动器内点击「撤销隔离」，或完全退出启动器后运行 Undo-Isolation.cmd。撤销不需要连接手机。完成后用 Check-Isolation.cmd 复查。

## 适用范围

- 规则限制已识别路径的 ChatGPT 和 Codex 程序直接对外联网，保留本机回环连接。同一路径的程序单独启动时也受影响，可能波及其他用户。
- 启动器使用选定的 USB 接口，并限制通过其他已识别网卡出站。更换网卡、移动应用或升级后请重新核对。
- 登录、语音和依赖直连的外部工具可能受到影响。本地自检通过仅说明测试用例通过。实际使用时仍需核对规则和连接状态。

## 许可

本项目采用 [MIT 许可证](../LICENSE)。
