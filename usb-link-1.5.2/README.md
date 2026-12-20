# USB Link 1.5.2

[下载 Windows x64 版](https://github.com/SchriefferLab/USB-ChatGPT/releases/download/v1.5.2/USB-Link-1.5.2.exe) · [校验文件](https://github.com/SchriefferLab/USB-ChatGPT/releases/download/v1.5.2/SHA256SUMS.txt)

1. 在可信电脑上使用数据线连接 Android 手机。若希望使用独立的移动网络，请确认手机正在使用移动数据。打开系统 USB 网络共享，保留一张 RNDIS 网卡。
2. 手机连接 Flow，开启「设置 → 网络共享 → USB Link · 免密」，等待出现网关地址和 27890 端口。也可使用兼容的 HTTP 代理。
3. 保存工作，从托盘退出旧版和 ChatGPT，再运行 USB-Link-1.5.2.exe。选择「GPT 专用」，其他网站按默认网络访问。「全局」使用 Windows 系统代理。
4. 点击「开始检测」。本地转发就绪只说明转发服务已启动。匿名云服务请求返回 401 表示需要认证，403 表示该次请求被拒绝。请在客户端验证实际登录和消息收发。

程序会管理当前用户的系统代理、自动代理配置和相关防火墙规则。Skydive 兼容功能会临时修改系统 hosts 中的 chatgpt.com 和 ab.chatgpt.com 映射，影响其他程序，可能请求管理员权限。关闭窗口后程序驻留托盘。结束使用时请切到直连并从托盘退出。USB 断开后可能通过有线网络直连。

## 构建

Windows x64，Python 3.13，包含 Tk。进入本目录后执行以下命令。发布的 EXE 未进行代码签名。

```powershell
python -m pip install pillow==13.0.0 psutil==7.2.2 pystray==0.19.5 pyinstaller==6.22.3
python -m PyInstaller USB-Link-1.5.2.spec
.\dist\USB-Link-1.5.2.exe --selftest
```
