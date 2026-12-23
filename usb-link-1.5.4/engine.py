import os, sys, subprocess as sp, json, winreg, ctypes, ipaddress, time, threading
from pathlib import Path

# Stop starting new work immediately. Finish any in-flight configuration
# transaction before the shutdown thread restores the system settings.
quit_requested=threading.Event()
def check_quit():
    if quit_requested.is_set():raise RuntimeError('USB Link 正在退出。')

frozen=getattr(sys,'frozen',False)
launcher=[sys.executable] if frozen else [Path(sys.executable).with_name('pythonw.exe'),'-I',Path(__file__).resolve()]
def childenv():
    return dict(os.environ,PYINSTALLER_RESET_ENVIRONMENT='1') if frozen else dict(os.environ)
system = Path(os.environ['SystemRoot'])/'System32'
key = r'Software\Microsoft\Windows\CurrentVersion\Internet Settings'
exceptions = 'localhost;127.*;192.168.*;172.29.*;*.local;<local>'
def ps(command):
    check_quit()
    cmd = "$ErrorActionPreference='Stop';[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + command
    r = sp.run([system/'WindowsPowerShell/v1.0/powershell.exe','-NoProfile','-NonInteractive','-Command',cmd],
               creationflags=sp.CREATE_NO_WINDOW,capture_output=True,encoding='utf-8-sig',errors='replace',timeout=25)
    if r.returncode:
        raise RuntimeError(r.stderr.strip() or '网络查询失败')
    return r.stdout.strip()

def phone():
    result = ps("""
$a=@(Get-NetAdapter | Where-Object {$_.Status -eq 'Up' -and $_.InterfaceDescription -match 'RNDIS|Remote NDIS'})
if($a.Count -ne 1){throw '请检查安卓 USB 网络共享，需有一张已连接的 RNDIS 网卡。'}
$g=@(Get-NetRoute -InterfaceIndex $a[0].ifIndex -DestinationPrefix '0.0.0.0/0')
if($g.Count -ne 1){throw 'USB 网关不唯一'}
$r=Find-NetRoute -RemoteIPAddress $g[0].NextHop | Where-Object {$_.DestinationPrefix}
if(!$r -or $r.InterfaceIndex -ne $a[0].ifIndex){throw '手机地址不经 USB 到达，停止。'}
$g[0].NextHop
""")
    return str(ipaddress.IPv4Address(result))+':27890'

def settings():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key) as k:
        def read(n):
            try: return winreg.QueryValueEx(k,n)[0]
            except FileNotFoundError: return None
        return tuple(map(read,['ProxyEnable','ProxyServer','ProxyOverride']))

def check(addr,sites=('chatgpt.com','auth.openai.com','cdn.oaistatic.com')):
    for site in sites:
        for attempt in range(2):
            check_quit()
            r=sp.run([system/'curl.exe','-q','--head','--noproxy','none.invalid','--proxy','http://'+addr,
                '--connect-timeout','5','--max-time','12','-sS','-o','NUL','-w','%{http_connect} %{http_code} %{remote_ip}',
                'https://'+site+'/'],creationflags=sp.CREATE_NO_WINDOW,stderr=sp.PIPE,stdout=sp.PIPE,text=True,timeout=16)
            print(site,'代理握手 / HTTP / 连接地址',r.stdout)
            parts=r.stdout.split()
            if not r.returncode and len(parts)==3 and parts[0]=='200' and parts[2]==addr.split(':')[0]:
                if parts[1].startswith(('2','3')) or (site=='cdn.oaistatic.com' and parts[1]=='404'):
                    break
        else: raise RuntimeError('未通过检查，保留现有设置。若为 403，可能需要浏览器验证。可在浏览器中复核。')
    print('网站可达。静态站根路径 404 可接受。登录和实时回复仍需在窗口中验证。')

PACKAGE=r"""
$ErrorActionPreference='Stop'
try {
$test=$TESTMODE
if(!$test -and (Get-Process ChatGPT -ErrorAction SilentlyContinue)){throw '请保存工作，从右下角托盘退出 ChatGPT，保留 USB 代理，然后再双击此文件。'}
$p=Get-AppxPackage OpenAI.Codex
if($p.Status -ne 'Ok'){throw '未检测到正常的 ChatGPT 应用包。'}
$s=Get-Content "$env:LOCALAPPDATA\ChatGPT-USB\switch.json" -Raw -Encoding UTF8 | ConvertFrom-Json
if($s.direct -or !(Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 37981 -State Listen -OwningProcess $s.pid -ErrorAction SilentlyContinue)){throw '请先开启 ChatGPT-USB 手机代理。'}
$report=Join-Path $env:TEMP ("SkyCheck-"+[guid]::NewGuid()+".txt")
$inner={
$ErrorActionPreference='Stop'
try {
$package=[Windows.ApplicationModel.Package,Windows.ApplicationModel,ContentType=WindowsRuntime]::Current
if($package.Id.FamilyName -ne $family){throw '程序包身份校验失败'}
$env:NODE_USE_ENV_PROXY='1'
$env:HTTPS_PROXY=$env:HTTP_PROXY='http://127.0.0.1:37981'
$env:NO_PROXY='localhost,127.0.0.1,::1'
$exe=Join-Path $package.InstalledLocation.Path 'app\ChatGPT.exe'
if(!(Test-Path -LiteralPath $exe)){throw '找不到客户端'}
$code='wired'
if($requireUSB){
$code=& "$env:SystemRoot\System32\curl.exe" -q --noproxy none.invalid --proxy http://127.0.0.1:37981 --max-time 8 -s -o NUL -w '%{http_code}' https://codex-cloud-backend.chatgpt.com/
if($LASTEXITCODE -ne 0 -or $code -eq '000'){throw '云服务连接失败，请检查手机线路和 USB 共享。'}
if($test -and $code -notin '401','404','200'){throw "云服务匿名检测返回 HTTP $code"}
}
if(!$test){
if(Get-Process ChatGPT -ErrorAction SilentlyContinue){throw 'ChatGPT 已启动，请完全退出后重试'}
$client=Start-Process -PassThru -FilePath $exe -WorkingDirectory (Split-Path $exe) -ArgumentList '--proxy-server=http://127.0.0.1:37981','--open-skydive'
Start-Sleep -Seconds 3
if($client.HasExited){throw '客户端启动后退出，请确认托盘中没有其他 ChatGPT 实例。'}
Add-Type -TypeDefinition 'using System;using System.Runtime.InteropServices;using System.Text; public class SkyIdentity{ [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true)] public static extern int GetPackageFullName(IntPtr p,ref int n,StringBuilder b); }'
$size=512
$buf=New-Object System.Text.StringBuilder 512
$err=[SkyIdentity]::GetPackageFullName($client.Handle,[ref]$size,$buf)
if($err -ne 0 -or $buf.ToString() -ne $package.Id.FullName){throw "ChatGPT 主进程程序包身份异常，代码 $err"}
}
"OK $family HTTP $code" | Set-Content -LiteralPath $report -Encoding UTF8
}catch{ $_.Exception.Message | Set-Content -LiteralPath $report -Encoding UTF8 }
}
$code='$requireUSB=$'+([bool]$s.gateway).ToString()+';$report='''+$report.Replace("'","''")+''';$family='''+$p.PackageFamilyName+''';$test=$'+$test.ToString()+';'+$inner.ToString()
$b=[Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($code))
Invoke-CommandInDesktopPackage -PackageFamilyName $p.PackageFamilyName -AppId App -Command "$PSHOME\powershell.exe" -Args "-NoProfile -WindowStyle Hidden -EncodedCommand $b"
for($i=0;$i -lt 70;$i++){Start-Sleep -Milliseconds 250;if(Test-Path -LiteralPath $report){break}}
if(!(Test-Path -LiteralPath $report)){throw '启动检查超时'}
$r=Get-Content -LiteralPath $report -Encoding UTF8
Remove-Item -LiteralPath $report
if($r -notlike 'OK *'){throw $r}
Write-Host "Skydive USB v2  $r"
}catch{[Console]::Error.WriteLine($_.Exception.Message);exit 1}
"""

def package(test=False,sky=False):
    command=PACKAGE.replace('TESTMODE','true' if test else 'false')
    if not sky:command=command.replace(",'--open-skydive'",'')
    return ps(command)

def desktop(sky=False):
    state=ps("""$p=Get-CimInstance Win32_Process -Filter "Name='ChatGPT.exe'" | Where-Object {$_.CommandLine -notmatch '--type='}
if($p){if($p.CommandLine -like '*127.0.0.1:37981*'){'ready'}else{'other'}}""")
    if state:
        if state!='ready': print('桌面端已从其他入口启动。如未采用代理，请保存工作并从托盘退出，再点击 GPT 专用。')
        if sky:print('已保留当前 ChatGPT 会话。请关闭并重新打开 Skydive。若仍转圈，请保存工作，从托盘退出 ChatGPT，再点 GPT 专用。')
        return
    if frozen and readstate().get('gateway') and current() in ('gpt','global'):
        import sky as bridge
        bridge.ensure()
        for _ in range(100):
            check_quit()
            if bridge.snapshot().get('state') in ('ready','partial','error'):break
            time.sleep(.2)
    report=package(sky=sky)
    print("ChatGPT 已启动。")
    if ' HTTP ' in report:
        code=report.rsplit(' HTTP ',1)[1].strip()
        if code.isdigit() and code not in ('401','200','404'):
            print(cloud_message(code))

def cloud_message(code):
    if code=='403':
        return '云服务匿名检测返回 HTTP 403。请在客户端确认登录和收发消息。若仍不可用，请在 Flow 手选其他节点后重新检测。'
    if code=='401':
        return '云服务匿名检测返回 HTTP 401，已收到认证要求。请在客户端确认会话。'
    if code in ('200','404'):
        return '云服务匿名检测返回 HTTP '+code+'，需在客户端确认会话。'
    return '云服务匿名检测异常 HTTP '+code+'。请稍后重试。'

def cloud_check(addr):
    check_quit()
    r=sp.run([system/'curl.exe','-q','--noproxy','none.invalid','--proxy','http://'+addr,
              '--connect-timeout','5','--max-time','10','-sS','-o','NUL','-w','%{http_connect} %{http_code} %{remote_ip}',
              'https://codex-cloud-backend.chatgpt.com/'],creationflags=sp.CREATE_NO_WINDOW,capture_output=True,text=True,timeout=14)
    parts=r.stdout.split()
    if r.returncode or len(parts)!=3 or parts[0]!='200' or parts[2]!=addr.split(':')[0]:
        raise RuntimeError('云服务连接失败，请检查手机线路、USB 共享和本机代理。')
    if parts[1] not in ('200','401','404'):raise RuntimeError(cloud_message(parts[1]))
    print(cloud_message(parts[1]))
import asyncio, socket, base64, secrets
root=Path(os.environ['LOCALAPPDATA'])/'ChatGPT-USB'
root.mkdir(exist_ok=True)
statefile=root/'switch.json'
stopfile=root/'switch.stop'
endpoint='127.0.0.1:37981'
MONITOR=r"""$ErrorActionPreference='Stop'
$client=New-Object Net.Sockets.TcpClient
$client.Connect('127.0.0.1',CONTROLPORT)
$writer=New-Object IO.StreamWriter($client.GetStream())
$writer.AutoFlush=$true
$writer.WriteLine('SESSIONKEY')
$prefix='GPTUSB-7D2C-'
$web=@(($prefix+'Internet4'),($prefix+'Internet6'))
$apps=@(($prefix+'ChatGPT.exe'),($prefix+'codex.exe'))
$last=''
function Toggle($names,$on){
 foreach($name in $names){
  $rule=Get-NetFirewallRule -Name $name
  if([string]$rule.Enabled -ne [string]$on){Set-NetFirewallRule -Name $name -Enabled ([string]$on)}
 }
}
function V4($nic){
 if($null -ne $nic){
  $nic.GetIPProperties().UnicastAddresses | Where-Object {$_.Address.AddressFamily -eq 'InterNetwork' -and $_.Address.IPAddressToString -notlike '169.254.*'} | Select-Object -First 1 -ExpandProperty Address
 }
}
while(Get-Process -Id WORKERPID -ErrorAction SilentlyContinue){
 if($client.Client.Poll(0,[Net.Sockets.SelectMode]::SelectRead)){break}
 try {
  $all=[Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces()
  $u=$all | Where-Object {$_.OperationalStatus -eq 'Up' -and $_.Description -match 'Remote NDIS|RNDIS'} | Select-Object -First 1
  if(!$wiredId){
   $aliases=@(Get-NetFirewallRule -Name $apps[0] | Get-NetFirewallInterfaceFilter | Select-Object -ExpandProperty InterfaceAlias)
   $wired=@($all | Where-Object {$_.Name -in $aliases -and $_.Description -notmatch 'Remote NDIS|RNDIS'})
   if($wired.Count -ne 1){throw 'Expected a single wired adapter in the existing ChatGPT firewall rule.'}
   $wiredId=$wired[0].Id
  }
  $l=$all | Where-Object {$_.OperationalStatus -eq 'Up' -and $_.Id -eq $wiredId}
  $gw=''
  if($u){$gw=[string]($u.GetIPProperties().GatewayAddresses.Address | Where-Object {$_.AddressFamily -eq 'InterNetwork'} | Select-Object -First 1)}
  $usb=[string](V4 $u)
  $lan=[string](V4 $l)
  $mode=if($u){if($gw -and $usb){'USB'}else{'WAIT'}}elseif($lan){'LAN'}else{'WAIT'}
  $k=[Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Software\Microsoft\Windows\CurrentVersion\Internet Settings')
  try{$direct=($k.GetValue('ProxyEnable',0) -eq 0 -and $k.GetValue('AutoConfigURL','') -ne 'http://127.0.0.1:37982/chatgpt.pac')}finally{$k.Close()}
  if(!$direct){$directSince=$null}
  if($direct -and $last -like 'USB|*'){
   if(!$directSince){$directSince=[DateTime]::UtcNow}
   if(([DateTime]::UtcNow-$directSince).TotalSeconds -lt 2){$direct=$false}
  }
  if($direct){$mode='DIRECT'}
  $state=$mode+'|'+$usb+'|'+$gw+'|'+$lan
  if($last -ne $state){

   $both=[bool]($u -and $lan -and $gw -and $usb)
   if($both){
    $b=([ipaddress]$gw).GetAddressBytes()
    [array]::Reverse($b)
    $n=[BitConverter]::ToUInt32($b,0)
    $lo=[BitConverter]::GetBytes([uint32]($n-1))
    $hi=[BitConverter]::GetBytes([uint32]($n+1))
    [array]::Reverse($lo);[array]::Reverse($hi)
    $ranges=@(('1.0.0.0-'+([ipaddress]$lo).ToString()),(([ipaddress]$hi).ToString()+'-223.255.255.255'))
    $old=(Get-NetFirewallRule -Name $web[0] | Get-NetFirewallAddressFilter).RemoteAddress
    if(($ranges -join ',') -ne ($old -join ',')){Set-NetFirewallRule -Name $web[0] -RemoteAddress $ranges}
    foreach($name in $web){
     if((Get-NetFirewallRule -Name $name | Get-NetFirewallInterfaceFilter).InterfaceAlias -notcontains $u.Name){Set-NetFirewallRule -Name $name -InterfaceAlias $u.Name}
    }
   }
   Toggle $web $both
   Toggle $apps ([bool]($u -and !$direct))
   $last=$state
  }
  $writer.WriteLine($state)
 }catch{
  $last=''
  $writer.WriteLine('ERROR|||'+[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($_.Exception.Message)))
 }
 Start-Sleep -Milliseconds 1200
}
try{Toggle $web $false;Toggle $apps $false}catch{}
$client.Close()"""
active=None
streams=set()
tick=0
def readstate():
    try:
        d=json.loads(statefile.read_text(encoding='utf8'))
        if time.time()-d['time']<24: return d
    except (ValueError,OSError,KeyError): pass
    return {}
def event(text):
    path=root/'service.log'
    try:
        if path.exists() and path.stat().st_size>160000:
            os.replace(path,root/'service.previous.log')
        with path.open('a',encoding='utf8') as f:
            print(time.strftime('%Y-%m-%d %H:%M:%S'),os.getpid(),text,file=f)
    except OSError: pass

def report(message,gateway=None):
    tmp=statefile.with_suffix('.%s.tmp'%os.getpid())
    for attempt in range(5):
        try:
            tmp.write_text(json.dumps(dict(pid=os.getpid(),time=time.time(),message=message,gateway=gateway,version=3,direct=bool(active and active[0]=='DIRECT'))),encoding='utf8')
            os.replace(tmp,statefile)
            return
        except OSError as exc:
            if attempt==4: event('state write failed '+type(exc).__name__)
            else: time.sleep(.015*(attempt+1))

def update(line):
    global active,tick
    mode,usb,gw,lan=line.split('|',3)
    if mode=='ERROR':
        event('monitor error')
        if active and time.monotonic()-tick<15: return
        msg='规则异常 '+base64.b64decode(lan).decode('utf8','replace')
        new=None
    elif mode=='DIRECT':
        new=('DIRECT',lan or usb or None,None)
        msg='双网' if lan and usb else ('仅有线' if lan else '仅 USB' if usb else '等待网络就绪')
    elif mode=='USB':
        new=('USB',str(ipaddress.IPv4Address(usb)),str(ipaddress.IPv4Address(gw)))
        msg='双网 · ChatGPT 用手机，其他软件用有线' if lan else '仅 USB · ChatGPT 用手机代理，其他软件用手机共享'
    elif mode=='LAN':
        new=('LAN',str(ipaddress.IPv4Address(lan)),None)
        msg='仅有线 · 全部使用有线'
    else:
        new=None
        msg='等待网络就绪'
    if new!=active:
        event('route '+mode)
        active=new
        for w in tuple(streams): w.close()
    tick=time.monotonic()
    report(msg,gw)

def keepalive(writer):
    try:
        sock=writer.get_extra_info('socket')
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_KEEPALIVE,1)
        sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_KEEPIDLE,30)
        sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_KEEPINTVL,10)
    except (OSError,AttributeError):pass

async def pipe(src,dst):
    while True:
        b=await src.read(65536)
        if not b: break
        dst.write(b)
        await dst.drain()

async def exchange(client,reply,upstream,send):
    """Preserve a pending response after the client closes its write half."""
    transmit=asyncio.create_task(pipe(client,send))
    receive=asyncio.create_task(pipe(upstream,reply))
    try:
        done,_=await asyncio.wait((transmit,receive),return_when=asyncio.FIRST_COMPLETED)
        if receive in done:
            receive.result()
            return
        transmit.result()
        if not reply.is_closing() and not send.is_closing() and send.can_write_eof():
            send.write_eof()
            await asyncio.wait_for(receive,90)
    finally:
        transmit.cancel()
        receive.cancel()
        await asyncio.gather(transmit,receive,return_exceptions=True)

async def direct(host,port,ip):
    loop=asyncio.get_running_loop()
    for _,_,_,_,dst in await loop.getaddrinfo(host,port,family=socket.AF_INET,type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(dst[0]).is_global: continue
        try: return await asyncio.wait_for(asyncio.open_connection(*dst,local_addr=(ip,0)),5)
        except OSError: pass
    raise OSError('unreachable')

async def usb_tunnel(gw,ip,target,valid,timeout):
    # Never fall back to the wired route if the phone disappears during CONNECT.
    writer=None
    try:
        for attempt in range(2):
            if not valid():raise ConnectionError('USB route changed')
            try:
                reader,writer=await asyncio.wait_for(
                    asyncio.open_connection(gw,27890,local_addr=(ip,0)),5)
                break
            except OSError:
                if attempt:raise
                await asyncio.sleep(.4)
        keepalive(writer)
        writer.write(f'CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n'.encode('ascii'))
        await writer.drain()
        reply=await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'),timeout)
        if reply.split(b'\r\n',1)[0].split()[1:2]!=[b'200'] or not valid():
            raise ConnectionError('USB CONNECT failed')
        result=reader,writer
        writer=None
        return result
    finally:
        if writer is not None:writer.close()

async def relay(r,w):
    up=None
    started=False
    try:
        req=await asyncio.wait_for(r.readuntil(b'\r\n\r\n'),12)
        method,target,version=req.split(b'\r\n',1)[0].decode('ascii').split()
        route=active
        if not route or not route[1] or time.monotonic()-tick>25: return
        mode,ip,gw=route
        if method!='CONNECT': return
        host,sep,num=target.rpartition(':')
        if not sep or not host or num not in ('443','80') or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789.-' for c in host.lower()): return
        if mode=='USB':
            src,up=await usb_tunnel(gw,ip,target,lambda: active==route and time.monotonic()-tick<=25,18)
        else:
            src,up=await asyncio.wait_for(direct(host,int(num),ip),18)
        if active!=route: return
        streams.add(w)
        w.write(b'HTTP/1.1 200 Connection Established\r\n\r\n')
        started=True
        await w.drain()
        await exchange(r,w,src,up)
    except Exception: pass
    finally:
        streams.discard(w)
        if up: up.close()
        if not started and not w.is_closing():
            try: w.write(b'HTTP/1.1 502 Bad Gateway\r\nConnection: close\r\nContent-Length: 0\r\n\r\n')
            except OSError: pass
        w.close()

async def worker(upgrade=False):
    check_quit()
    if listening():return
    event('relay starting')
    upgrade=upgrade or '--upgrade' in sys.argv
    if not upgrade:
        stopfile.unlink(missing_ok=True)
        report('等待管理员确认')
    done=asyncio.Event()
    secret=secrets.token_hex(16)
    async def watch(r,w):
        try:
            if (await asyncio.wait_for(r.readline(),5)).strip()!=secret.encode(): return
        except Exception: return
        try:
            while not stopfile.exists():
                try: raw=await asyncio.wait_for(r.readline(),25)
                except asyncio.TimeoutError:
                    event('monitor delayed; waiting for next update')
                    continue
                if not raw:
                    event('monitor disconnected')
                    break
                try: update(raw.decode().strip())
                except (ValueError,OSError) as e: event('update '+type(e).__name__)
        finally:
            w.close()
            done.set()
    control=await asyncio.start_server(watch,'127.0.0.1',0)
    script=MONITOR.replace('CONTROLPORT',str(control.sockets[0].getsockname()[1])).replace('WORKERPID',str(os.getpid())).replace('SESSIONKEY',secret)
    exe=str(system/'WindowsPowerShell/v1.0/powershell.exe')
    args='-NoProfile -NonInteractive -Command "'+script+'"'
    run=ctypes.windll.shell32.ShellExecuteW
    run.restype=ctypes.c_void_p
    run.argtypes=[ctypes.c_void_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_int]
    check_quit()
    if (run(None,'runas',exe,args,None,0) or 0)<=32:
        if not upgrade: report('未获得管理员确认')
        else: (root/'upgrade.cancel').touch()
        return
    if upgrade:
        stopfile.touch()
        for _ in range(60):
            if readstate().get('message')=='监测已停止': break
            await asyncio.sleep(.15)
        stopfile.unlink(missing_ok=True)
    listener=await asyncio.start_server(relay,'127.0.0.1',37981)
    async with listener,control:
        for _ in range(50):
            if done.is_set() or tick: break
            await asyncio.sleep(.5)
        if tick: await done.wait()
    report('监测已停止')
    event('relay stopped')
    for w in tuple(streams): w.close()

def start_auto(upgrade=False):
    check_quit()
    d=readstate()
    if not upgrade and not d and listening():
        print('代理端口仍在监听，但状态更新超时。未启动重复进程。')
        return False
    if upgrade or not d or (running() and not listening()) or d['message'] in ('未获得管理员确认','监测已停止'):
        cancel=root/'upgrade.cancel'
        cancel.unlink(missing_ok=True)
        launch_companion('--worker',upgrade)
        time.sleep(.7)
    for _ in range(80):
        check_quit()
        d=readstate()
        if upgrade and cancel.exists(): return False
        if d and (not upgrade or d.get('version')) and d['message'] not in ('监测已停止','等待管理员确认'): break

        time.sleep(.5)
    if upgrade and not d.get('version'): return False
    msg=d.get('message','未启动，检查本机端口 37981 是否占用')
    if not msg.startswith(('双网','仅有线','仅 USB')): print(network_label())
    return msg.startswith(('双网','仅有线','仅 USB','等待网络'))

# The ChatGPT relay never depends on the Windows proxy switch.
modefile=root/'global-mode.json'
def managed():
    try:
        d=json.loads(modefile.read_text(encoding='utf8'))
        if d['target'][0]==1 and d['target'][2]==exceptions and d['before'][0] in (0,None):
            return d
    except (OSError,ValueError,KeyError,TypeError,IndexError): pass
    return None

import http.server, http.client
pacurl='http://127.0.0.1:37982/chatgpt.pac'
pacdata=b"""function FindProxyForURL(url, host) {
    host = host.toLowerCase().replace(/[.]$/, "");
    var domains = ["chatgpt.com","oaistatic.com","oaiusercontent.com","auth.openai.com","oaistatsig.com"];
    var exact = ["chat.openai.com","auth0.openai.com","login.openai.com","accounts.openai.com",
                 "api.openai.com","desktop.chat.openai.com","cdn.platform.openai.com",
                 "tcr9i.chat.openai.com","cdn.openaimerge.com"];
    var i;
    for(i=0;i<domains.length;i++){
        if(host===domains[i] || host.slice(-domains[i].length-1)==="."+domains[i])
            return "PROXY 127.0.0.1:37981";
    }
    for(i=0;i<exact.length;i++){
        if(host===exact[i]) return "PROXY 127.0.0.1:37981";
    }
    return "DIRECT";
}
"""
def pac_value():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key) as k:
        try: return winreg.QueryValueEx(k,'AutoConfigURL')[0] or ''
        except FileNotFoundError: return ''

def flags():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key+r'\Connections') as k:
        return winreg.QueryValueEx(k,'DefaultConnectionSettings')[0][8]

def configure(url,bits,manual=None):
    class Value(ctypes.Union):
        _fields_=[('number',ctypes.c_uint32),('text',ctypes.c_wchar_p),('date',ctypes.c_uint32*2)]
    class Opt(ctypes.Structure):
        _fields_=[('kind',ctypes.c_uint32),('value',Value)]
    class Options(ctypes.Structure):
        _fields_=[('size',ctypes.c_uint32),('connection',ctypes.c_wchar_p),('count',ctypes.c_uint32),
                  ('error',ctypes.c_uint32),('items',ctypes.POINTER(Opt))]
    fields=[(4,url),(1,bits)]
    if manual is not None:
        fields=[(2,manual[1] or ''),(3,manual[2] or ''),(1,bits),(4,url)]
        if url: fields=[fields[3],fields[0],fields[1],fields[2]]
    opts=(Opt*len(fields))()
    for i,(kind,v) in enumerate(fields):
        opts[i].kind=kind
        if kind==1: opts[i].value.number=v
        else: opts[i].value.text=v
    data=Options(ctypes.sizeof(Options),None,len(fields),0,opts)
    fn=ctypes.WinDLL('wininet',use_last_error=True).InternetSetOptionW
    if not fn(None,75,ctypes.byref(data),data.size): raise ctypes.WinError(ctypes.get_last_error())
    for code in (39,37): fn(None,code,None,0)
    if pac_value()!=url or flags()&7!=bits&7: raise RuntimeError('Windows 未采用预期代理配置，请检查网络设置。')

saved=root/'before-web.json'
def disable_web():
    if pac_value()!=pacurl: return
    bits=9
    if saved.exists():
        bits=json.loads(saved.read_text())['bits']
    configure('',(bits&8)|1)
    saved.unlink(missing_ok=True)

class PacHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        if self.path!='/chatgpt.pac':
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type','application/x-ns-proxy-autoconfig')
        self.send_header('Content-Length',str(len(pacdata)))
        self.send_header('Cache-Control','no-cache')
        self.end_headers()
        if self.command!='HEAD': self.wfile.write(pacdata)
    do_HEAD=do_GET

class LocalServer(http.server.ThreadingHTTPServer):
    allow_reuse_address=False
    def server_bind(self):
        self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()
    def get_request(self):
        s,a=super().get_request()
        s.settimeout(4)
        return s,a

def serve_web():
    with LocalServer(('127.0.0.1',37982),PacHandler) as server:
        server.timeout=2
        event('PAC ready')
        while True:
            try: server.handle_request()
            except OSError as exc:
                event('PAC '+type(exc).__name__)
                time.sleep(1)

def web_ready():
    con=http.client.HTTPConnection('127.0.0.1',37982,timeout=1)
    try:
        con.request('GET','/chatgpt.pac')
        r=con.getresponse()
        return r.status==200 and r.read(len(pacdata)+1)==pacdata
    except (OSError,http.client.HTTPException): return False
    finally: con.close()

def prepare_web():
    check_quit()
    if pac_value() not in ('',pacurl): raise RuntimeError('检测到其他自动代理脚本，已保留原设置。')
    if not start_auto(): raise RuntimeError('自动切换未就绪，保留现有设置。')
    if not web_ready():
        launch_companion('--pac')
        for _ in range(80):
            check_quit()
            time.sleep(.15)
            if web_ready(): break
        else: raise RuntimeError('本机 PAC 服务未启动，检查 37982 端口。')

def enable_web():
    check_quit()
    if pac_value()==pacurl and flags()&4: return
    if pac_value() or settings()[0]: raise RuntimeError('代理配置发生变化，未覆盖。')
    bits=flags()
    saved.write_text(json.dumps(dict(bits=bits)))
    try: configure(pacurl,5)
    except Exception:
        if pac_value()==pacurl: disable_web()
        raise



def write_proxy(values):
    enable,server,bypass=values
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key,0,winreg.KEY_SET_VALUE) as k:
        items=[('ProxyServer',server),('ProxyOverride',bypass)]
        items.insert(2 if enable else 0,('ProxyEnable',enable))
        for name,v in items:
            if v is None:
                try: winreg.DeleteValue(k,name)
                except FileNotFoundError: pass
            else:
                winreg.SetValueEx(k,name,0,winreg.REG_DWORD if name=='ProxyEnable' else winreg.REG_SZ,v)
    for n in (39,37):
        if not ctypes.windll.wininet.InternetSetOptionW(None,n,None,0):
            print('部分应用可能需要重启才能采用新设置。')
    if settings()!=tuple(values): raise RuntimeError('代理设置未生效，请检查 Windows 设置。')

def revert(d):
    url=pacurl if d.get('web') else ''
    bits=5 if url else 1|(d.get('bits',9)&8)
    configure(url,bits,d['before'])
    event('global restored to '+('GPT' if url else 'direct'))

def restore(token=None,force_web=False):
    d=managed()
    if not d or (token and d['id']!=token): return False
    if settings()==tuple(d['target']):
        before=dict(d)
        if force_web and not before.get('web'):
            saved.write_text(json.dumps(dict(bits=d.get('bits',9))))
            before['web']=True
        revert(before)
    if managed()==d: modefile.unlink(missing_ok=True)
    return True

def verify_relay(addr):
    end=time.monotonic()+12
    while time.monotonic()<end:
        check_quit()
        d=readstate()
        if d.get('gateway')==addr.split(':')[0] and not d.get('direct') and running() and listening():
            break
        time.sleep(.25)
    else: raise RuntimeError('桌面端未连接到手机代理，检查 USB 网络。')
    if not flags()&2 or pac_value() or settings()[1]!=addr:
        raise RuntimeError('Windows 未启用全局代理。')
    r=sp.run([system/'curl.exe','-q','--head','--noproxy','none.invalid','--proxy','http://'+endpoint,
        '--connect-timeout','5','--max-time','10','-sS','-o','NUL','-w','%{http_connect} %{http_code}',
        'https://chatgpt.com/'],creationflags=sp.CREATE_NO_WINDOW,capture_output=True,text=True,timeout=13)
    if r.returncode or not r.stdout.startswith(('200 2','200 3')) or readstate().get('direct'):
        raise RuntimeError('GPT 本机转发检测失败。')
    event('global verified via local relay')

def local_mode():
    prepare_web()
    restore(force_web=True)
    now=settings()
    if now[0]:
        try: legacy=now[2]==exceptions and now[1]==phone()
        except Exception: legacy=False
        if not legacy: raise RuntimeError('检测到外部代理，未覆盖。请先在 Windows 设置中确认。')
        write_proxy((0,now[1],now[2]))
    enable_web()
    print('ChatGPT 桌面端和网页端已启用。普通网站直连，请刷新已有标签页。')

def global_mode():
    old=settings()
    if old[0]:
        print('系统代理已经开启。')
        return
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key) as k:
        try: pac=winreg.QueryValueEx(k,'AutoConfigURL')[0]
        except FileNotFoundError: pac=None
    if pac and pac!=pacurl: raise RuntimeError('已有自动代理脚本，未覆盖。')
    addr=phone()
    if not start_auto(): raise RuntimeError('自动切换未就绪，系统代理保持原样。')
    check(addr)
    if addr!=phone() or settings()!=old: raise RuntimeError('网络或代理设置已变化，请重试。')
    check_quit()
    target=(1,addr,exceptions)
    token=secrets.token_hex(12)
    data=dict(id=token,before=old,target=target,web=pac==pacurl,bits=flags())
    tmp=modefile.with_suffix('.'+token)
    tmp.write_text(json.dumps(data),encoding='utf8')
    os.replace(tmp,modefile)
    try:
        configure('',3,target)
        if settings()!=target: raise RuntimeError('系统代理未同步。')
        verify_relay(addr)
        launch_companion('--guard',token)
    except Exception:
        if settings()[1] in (old[1],addr) and pac_value() in ('',pacurl):
            revert(data)
            modefile.unlink(missing_ok=True)
        raise
    print('全局代理及 GPT 转发均已通过检测。')

def guard(token):
    # Prior versions of the running relay publish the same adapter states.
    missed=0
    while True:
        d=managed()
        if not d or d['id']!=token or settings()!=tuple(d['target']): return
        msg=readstate().get('message','')
        if msg.startswith('仅有线'):
            restore(token)
            return
        if msg.startswith(('双网','仅 USB')):
            missed=0
            current=readstate().get('gateway')
            if current and current+':27890'!=d['target'][1]:
                restore(token)
                return
        else:
            missed+=1
            if missed>=3:
                restore(token)
                return
        time.sleep(3)

def network_label():
    d=readstate()
    msg=d.get('message','未运行')
    return msg.split(' · ')[0]

def current():
    now=settings()
    if now[0]:
        d=managed()
        return 'global' if d and tuple(d['target'])==now else 'external'
    pac=pac_value()
    if pac not in ('',pacurl): return 'external'
    return 'gpt' if pac==pacurl else 'off'

def running(snapshot=None):
    return (readstate() if snapshot is None else snapshot).get('message','').startswith(('双网','仅 USB','仅有线','等待网络'))

def show_status():
    print(ps("""
Get-NetAdapter | Where-Object {$_.HardwareInterface -or $_.InterfaceDescription -match 'RNDIS|Remote NDIS' -or $_.Status -eq 'Up'} | ForEach-Object {
$ip=(Get-NetIPAddress -AddressFamily IPv4 -InterfaceIndex $_.ifIndex -ErrorAction SilentlyContinue).IPAddress
$_.Name+'  '+$_.Status+'  '+$ip+'  '+$_.LinkSpeed
}
$r=Find-NetRoute -RemoteIPAddress 1.1.1.1 -ErrorAction SilentlyContinue | Where-Object {$_.DestinationPrefix}
if($r){'默认 IPv4 出口  '+$r.InterfaceAlias}
foreach($clientName in @('ChatGPT','codex')){
 $activePaths=@(Get-Process -Name $clientName -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Path -Unique -ErrorAction SilentlyContinue)
 if($activePaths.Count){
  $ruleName='GPTUSB-7D2C-'+$clientName+'.exe'
  $rule=Get-NetFirewallRule -Name $ruleName -ErrorAction SilentlyContinue
  if($rule -and $rule.Enabled -eq 'True'){
   $path=(Get-NetFirewallApplicationFilter -AssociatedNetFirewallRule $rule -ErrorAction SilentlyContinue).Program
   if($activePaths -notcontains $path){'提示 · '+$clientName+' 路径与旧防火墙规则不一致，无法确认有线隔离。'}
  }
 }
}
exit 0"""))
    d=readstate()
    print('自动切换',network_label(),'  手机网关',d.get('gateway') or '未检测到')
    mode=current()
    print('代理模式',{'off':'关闭','global':'全局系统代理','gpt':'GPT 桌面端和网页端','external':'外部代理'}[mode])
    if mode=='gpt' and not web_ready(): print('网页代理未就绪或版本不同，请先确认旧版已退出。')
    if mode=='off' and running() and not d.get('direct'): print('桌面端仍在旧后台，请点击自动切换 同步。')

def diagnose():
    show_status()
    mode=current()
    if mode=='external':
        print('已保留外部配置，不代测其他代理。')
        return
    if mode=='off':
        print('当前为直连模式，没有启用代理。')
        return
    if mode=='gpt':
        if not running() or not listening() or not web_ready() or not flags()&4:
            print('GPT 已配置，但服务不完整。正在恢复…')
            if not start_auto(): return
            prepare_web()
            enable_web()
        sync_mode()
        d=readstate()
        if not running() or d.get('direct') or not web_ready() or not d.get('gateway'):
            print('未确认手机代理生效。当前可能仅有有线直连或后台尚未就绪。')
            return
        print('网页分流服务正常，正在通过电脑本机代理测试。')
    import connectivity
    connectivity.report()
    if mode=='global':
        addr=settings()[1]
        check(addr)
        verify_relay(addr)
        print('全局代理和 GPT 本机转发均可用。')
    else:
        if current()!='gpt' or not running() or readstate().get('direct') or not web_ready():
            print('检测期间代理状态变化，不能确认代理已启用。')
            return
        print('GPT 专用代理已启用，本机转发测试通过。')
    print(ps("""
Get-NetTCPConnection -State Established -ErrorAction SilentlyContinue | Where-Object {$_.RemotePort -in 37981,27890} |
ForEach-Object {(Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName+' → '+$_.RemoteAddress+':'+$_.RemotePort} |
Group-Object | ForEach-Object {$_.Name+'  '+$_.Count+' 条连接'}
exit 0"""))

def sync_mode():
    if not running(): return
    need_direct=current()=='off'
    if need_direct and not readstate().get('version'):
        print('首次关闭需要升级旧后台。请允许 Windows 管理员提示。')
        if not start_auto(True): raise RuntimeError('后台未完成升级。')
    for _ in range(65):
        check_quit()
        d=readstate()
        if d and d.get('direct',False)==need_direct and not d['message'].startswith('规则异常'): return
        time.sleep(.2)
    raise RuntimeError('后台未同步，请用 1 查看当前状态。')

def toggle_gpt():
    if current()=='gpt':
        if not running() and not start_auto(): return
        if not readstate().get('version'):
            print('首次关闭会升级后台。拒绝管理员提示时保留原模式。')
            if not start_auto(True): return
        event('manual off')
        disable_web()
        try: sync_mode()
        except Exception:
            enable_web()
            raise
        print('GPT 应用和网页已停止使用手机代理。现有连接可能需要刷新。')
    else:
        local_mode()
        sync_mode()
        desktop()

def toggle_global():
    if current()=='global':
        if not running() and not start_auto(): return
        restore()
        sync_mode()
        print('已关闭全局代理，恢复上一个模式。')
    else:
        global_mode()
        sync_mode()

def auto():
    if not start_auto(): return
    if current()=='gpt':
        prepare_web()
        enable_web()
    sync_mode()
    if current() in ('gpt','global'): desktop()
    print('自动切换已运行。')

def listening():
    try:
        with socket.create_connection(('127.0.0.1',37981),timeout=1): return True
    except OSError: return False

exiting=threading.Event()
jobs={}
job_lock=threading.Lock()
def launch_companion(arg,extra=None):
    key=(arg,extra if arg=='--guard' else None)
    def run():
        try:
            if arg=='--worker':asyncio.run(worker(bool(extra)))
            elif arg=='--pac':serve_web()
            elif arg=='--guard':guard(extra)
            elif arg=='--health':supervise()
            elif arg=='--sky':
                import sky
                sky.monitor()
        except Exception as exc:event(arg+' stopped '+type(exc).__name__)
    with job_lock:
        if quit_requested.is_set() or exiting.is_set() or key in jobs and jobs[key].is_alive():return
        jobs[key]=threading.Thread(target=run,name=arg,daemon=True)
        jobs[key].start()

def supervise():
    event('health check started')
    missing=0
    attempted=False
    legacy=False
    oldpac=False
    while not exiting.is_set():
        try:
            d=readstate()
            mode=current()
            if mode=='external': return
            if mode=='off' and (not oldpac or web_ready()): return
            if d and d.get('version')==2 and mode=='gpt':
                legacy=True
            if d.get('version')==3: legacy=False
            if mode=='gpt' and not web_ready():
                event('PAC restart')
                launch_companion('--pac')
                time.sleep(3)
            if running() and (not missing or listening()):
                missing=0
                attempted=False
                if oldpac and mode=='off' and not web_ready() and not settings()[0] and not pac_value():
                    event('restore legacy PAC after timeout')
                    launch_companion('--pac')
                    time.sleep(2)
                    if web_ready() and current()=='off': enable_web()
                oldpac=False
            elif mode=='off' and not oldpac: return
            else:
                missing+=1
                if legacy and mode=='gpt': oldpac=True
                if missing>=3 and not attempted and not listening():
                    attempted=True
                    event('relay absent; manual authorization required')
            time.sleep(4)
        except Exception as exc:
            event('health '+type(exc).__name__)
            time.sleep(6)

def ensure_health():
    if current() in ('gpt','global') and running(): launch_companion('--health')
