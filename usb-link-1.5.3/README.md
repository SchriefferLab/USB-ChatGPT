# USB Link 1.5.3

## 使用

- 首次升级时，先保存工作，等不需要当前连接时，从托盘退出旧版。旧版退出完毕后运行 USB-Link-1.5.3.exe。窗口底部显示版本号。
- 点击右上角 × 或按 Esc 会把窗口收至托盘，代理继续运行。左键点击托盘图标可恢复窗口。
- 右键托盘图标选择「退出」，窗口、检测报告和托盘图标立即隐藏。代理、临时 hosts 映射等设置会在后台还原，完成后程序自行结束。这段时间任务管理器中可能仍显示 USB Link。退出会中断依赖代理的连接。
- 清理期间重新打开本版会等待上一实例完成。若还原失败，控制台和托盘图标将恢复，并显示错误提示。

## 连接

使用 Windows x64 电脑。通过数据线连接 Android 手机，开启 USB 网络共享。保留一张 RNDIS 网卡，打开手机上兼容的 HTTP 代理，端口为 27890。选择「GPT 专用」或「全局代理」后可点击「开始检测」。请在客户端确认登录和实际收发消息。

本程序会管理当前用户的系统代理、自动代理配置和相关防火墙规则。Skydive 临时映射影响所有使用系统解析的应用对 chatgpt.com 和 ab.chatgpt.com 的访问，可能请求管理员权限。拔下 USB 后可能经有线网络直连。本地版本未签名。

## 源码构建

在包含 Tk 的 Windows x64 Python 3.13 环境中执行以下命令。

```powershell
python -m pip install pillow==13.0.0 psutil==7.2.2 pystray==0.19.5 pyinstaller==6.22.3
python test_exit.py
python test_handoff.py
python -m PyInstaller --clean --noconfirm USB-Link-1.5.3.spec
.\dist\USB-Link-1.5.3.exe --selftest
```
