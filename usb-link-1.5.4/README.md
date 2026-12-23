# USB Link 1.5.4

## 使用

1. 在可信电脑上连接 Android 手机。打开 USB 网络共享，保留一张已连接的 RNDIS 网卡。手机代理应在 USB 网关的 27890 端口提供 HTTP CONNECT 服务。
2. 在方便短暂断网时保存工作，从托盘完全退出旧版和 ChatGPT。不要同时运行多个版本。
3. 运行 USB-Link-1.5.4.exe，选择「GPT 专用」。也可以用「启动 ChatGPT.cmd」让 USB Link 先配置代理再打开客户端。如果已经使用全局代理，快捷入口会保留该模式。
4. 点击「开始检测」查看各入口的连通性。检测只发送匿名 HTTPS 请求。文件服务根路径可能返回 400 或 404，登录服务可能要求认证。匿名检测无法证明文件已写入、登录有效或视频可以处理。
5. 关闭窗口或按 Esc 收到托盘，代理继续工作。右键选择「退出」时界面立即隐藏，代理、临时域名映射等设置在后台还原。清理失败会显示提示。退出会中断依赖代理的连接。

## 本版变化

- 分开检测申请上传地址、文件服务、区域存储、Codex 云端、消息更新、客户端配置、API、登录和静态资源。
- 兼容忽略系统自动代理配置的客户端连接。手机在位时，先通过手机代理检查 TLS，再添加以下临时 hosts 映射。不会安装证书，也不会解密 HTTPS 内容。
- 单个域名自检失败时保留其他可用连接，退避重试失败入口。已有同名 hosts 记录或端口冲突时跳过对应项。
- 上传端结束发送后，允许等待服务器的最终回执。不会自动重复提交文件内容。

| 本机地址 | 临时转发域名 |
| --- | --- |
| 127.0.0.22 | chatgpt.com |
| 127.0.0.23 | ab.chatgpt.com |
| 127.0.0.24 | codex-cloud-backend.chatgpt.com |
| 127.0.0.25 | files.oaiusercontent.com |
| 127.0.0.26 | ws.chatgpt.com |
| 127.0.0.27 | sdmntprkoreacentral.oaiusercontent.com |

## 使用边界

临时映射对使用系统名称解析的所有程序生效，仅提供 TCP 443 转发。PAC 覆盖 oaiusercontent.com 及其子域名。未遵循代理的程序若改用其他地区的存储域名，仍可能需要补充适配。优先使用配套入口启动客户端，以便相关子进程继承代理设置。

程序会使用当前用户的 Windows 代理配置、USB Link 原有的 GPTUSB-7D2C 防火墙规则及临时 hosts 条目，需要管理员确认。商店应用更新后，旧防火墙规则可能仍指向旧路径，不能据此保证所有连接都经过手机。断开 USB 时允许按原设置通过有线直连。请按所在网络的使用规定使用。本地版本未签名。

## 构建与隔离测试

在包含 Tk 的 Windows x64 Python 3.13 环境中执行下列命令。测试使用模拟设置、临时文件或本机回环传输，不需要提供个人视频。

```powershell
python -m pip install pillow==13.0.0 psutil==7.2.2 pystray==0.19.5 pyinstaller==6.22.3
python test_routes.py
python test_broker.py
python test_upload.py
python test_switch.py
python test_monitor.py
python test_exit.py
python test_handoff.py
python -m PyInstaller --clean --noconfirm USB-Link-1.5.4.spec
.\dist\USB-Link-1.5.4.exe --selftest
```
