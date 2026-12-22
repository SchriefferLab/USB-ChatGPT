import asyncio, ctypes, ssl, threading, time, socket, ipaddress, subprocess
import engine as e

hosts=e.system/'drivers/etc/hosts'
targets={'127.0.0.22':'chatgpt.com','127.0.0.23':'ab.chatgpt.com'}
mark='# USBLink-Sky-v13'
rows=[ip+' '+name+' '+mark for ip,name in targets.items()]

def status():
    data=hosts.read_bytes().decode('latin1').splitlines()
    own=[x for x in rows if x in data]
    if own:return 'active' if len(own)==2 else 'partial'
    for line in data:
        if any(x.lower().rstrip('.') in targets.values() for x in line.partition('#')[0].split()[1:]):
            return 'external' if 'SkydiveUSBTemp19' in line else 'conflict'
    return 'off'

# Only this fixed, embedded hosts editor runs elevated.
editor=r"""
$ErrorActionPreference='Stop'
$file=Join-Path ([Environment]::SystemDirectory) 'drivers\etc\hosts'
$rows=@('ROW1','ROW2')
$ownerId=OWNERID
function EditHosts([bool]$add){
 if((Get-Item -LiteralPath $file -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'link'}
 $stream=[IO.File]::Open($file,'Open','ReadWrite','Read')
 try{
  if($stream.Length -gt 4194304){throw 'size'}
  $bytes=New-Object byte[] $stream.Length
  if($stream.Read($bytes,0,$bytes.Length) -ne $bytes.Length){throw 'read'}
  $enc=[Text.Encoding]::GetEncoding(28591)
  $old=$enc.GetString($bytes)
  if($old.Contains([char]0)){throw 'encoding'}
  $nl=[Environment]::NewLine
  $block=$nl+($rows -join $nl)+$nl
  if($add){
   foreach($line in ($old -split '\n')){
    if(($line -split '#',2)[0] -match '(?i)(?:^|\s)(?:ab\.)?chatgpt\.com\.?(?:\s|$)'){throw 'conflict'}
   }
   $new=$old+$block
  }else{
   $new=$old.Replace($block,'')
   foreach($row in $rows){$new=[regex]::Replace($new,'(?m)^'+[regex]::Escape($row)+'(?:\r?\n|$)','')}
  }
  if($new -ceq $old){return}
  $out=$enc.GetBytes($new)
  try{
   if($add){$stream.Position=$bytes.Length;$stream.Write($out,$bytes.Length,$out.Length-$bytes.Length)}
   else{$stream.Position=0;$stream.Write($out,0,$out.Length);$stream.SetLength($out.Length)}
   $stream.Flush($true)
  }catch{$stream.Position=0;$stream.Write($bytes,0,$bytes.Length);$stream.SetLength($bytes.Length);throw}
 }finally{$stream.Dispose()}
 Clear-DnsClientCache -ErrorAction SilentlyContinue
}
function Alive {
 $ips=@(Get-NetTCPConnection -OwningProcess $ownerId -State Listen -LocalPort 443 -ErrorAction SilentlyContinue | Select-Object -ExpandProperty LocalAddress)
 return ($ips -contains '127.0.0.22' -and $ips -contains '127.0.0.23')
}
function Cleanup {
 for($i=0;$i -lt 8;$i++){try{EditHosts $false;return}catch{Start-Sleep -Milliseconds 500}}
}
$client=New-Object Net.Sockets.TcpClient
$client.Connect('127.0.0.1',CONTROLPORT)
$stream=$client.GetStream()
$writer=New-Object IO.StreamWriter($stream)
$writer.AutoFlush=$true
$writer.WriteLine('SESSIONKEY')
$mapped=$false
try{
 while($true){
  $cmd=$stream.ReadByte()
  if($cmd -eq 65){
   if(!(Alive)){throw 'listener'}
   if(!$mapped){EditHosts $true;$mapped=$true}
  }elseif($cmd -eq 68){
   Cleanup
   $mapped=$false
  }else{break}
  $stream.WriteByte(75)
 }
}finally{if($mapped){Cleanup};$client.Close()}
""".replace('ROW1',rows[0]).replace('ROW2',rows[1])

class Broker:
    conn=None
    attempted=False
    def request(self,cmd):
        if cmd==b'A':e.check_quit()
        if self.conn is None:
            if self.attempted:raise PermissionError('授权失效，请在控制台重选模式。')
            self.attempted=True
            with socket.socket() as server:
                server.bind(('127.0.0.1',0))
                server.listen()
                server.settimeout(15)
                token=e.secrets.token_hex(24)
                code=editor.replace('OWNERID',str(e.os.getpid())).replace('CONTROLPORT',str(server.getsockname()[1])).replace('SESSIONKEY',token)
                args=subprocess.list2cmdline(['-NoProfile','-NonInteractive','-Command',code])
                run=ctypes.windll.shell32.ShellExecuteW
                run.restype=ctypes.c_void_p
                if cmd==b'A':e.check_quit()
                if (run(None,'runas',str(e.system/'WindowsPowerShell/v1.0/powershell.exe'),args,str(e.system),0) or 0)<=32:
                    raise PermissionError('未授权，重选模式可重试。')
                conn,_=server.accept()
                conn.settimeout(15)
                if conn.makefile('rb').readline(80).strip()!=token.encode():
                    conn.close()
                    raise PermissionError('管理通道验证失败')
                self.conn=conn
                e.event('Sky hosts helper connected')
        try:
            if cmd==b'A':e.check_quit()
            self.conn.sendall(cmd)
            if self.conn.recv(1)!=b'K':raise OSError('管理通道已关闭，请重选模式。')
        except Exception:
            self.conn.close()
            self.conn=None
            raise

broker=Broker()

def elevate(pid):
    broker.request(b'A' if pid else b'D')



def source():
    gw=e.phone().split(':')[0]
    d=e.readstate()
    if not valid(gw):raise RuntimeError('请先开启 GPT 专用或全局代理，并连接手机 USB。')
    ip=e.ps(f"""
if(!(Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 37981 -State Listen -OwningProcess {int(d['pid'])})){{throw '代理进程不匹配'}}
(Find-NetRoute -RemoteIPAddress '{gw}' | Where-Object {{$_.IPAddress}}).IPAddress
""")
    return gw,str(ipaddress.IPv4Address(ip))

def valid(gw):
    d=e.readstate()
    return e.current() in ('gpt','global') and d.get('gateway')==gw and d.get('direct') is False and e.running(d)

async def forward(r,w,host,gw,ip):
    remote=None
    tasks=[]
    try:
        src,remote=await e.usb_tunnel(gw,ip,host+':443',lambda:valid(gw),10)
        tasks=[asyncio.create_task(e.pipe(r,remote)),asyncio.create_task(e.pipe(src,w))]
        await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
    except (OSError,ValueError,EOFError,asyncio.LimitOverrunError):pass
    finally:
        for t in tasks:t.cancel()
        w.close()
        if remote:remote.close()
        await asyncio.gather(*tasks,return_exceptions=True)

async def probe(server,name):
    addr=server.sockets[0].getsockname()
    _,w=await asyncio.wait_for(asyncio.open_connection(*addr,ssl=ssl.create_default_context(),server_hostname=name),16)
    w.close()

class Session:
    active=False
    error=''
    def start(self):
        self.ready=threading.Event()
        self.done=threading.Event()
        self.error=''
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.thread.start()
        while not self.ready.wait(.8):publish('starting')
        if not self.active:raise RuntimeError(self.error or '手机代理暂不可用')
    def run(self):
        try:asyncio.run(self.serve())
        except Exception as ex:self.error=str(ex)
        finally:
            self.active=False
            self.ready.set()
    def stop(self,repair=False):
        if self.active:
            self.done.set()
            self.thread.join(18)
        if status() in ('active','partial'):elevate(0)
        for _ in range(50):
            if status() not in ('active','partial'):return
            time.sleep(.2)
        raise RuntimeError('映射尚未清理，请重新选择代理模式重试。')
    async def serve(self,test=False):
        if not test and status()!='off':raise RuntimeError('已有映射，请先还原。')
        gw,ip=await asyncio.to_thread(source)
        self.gateway=gw
        servers=[]
        try:
            for addr,name in targets.items():
                sock=socket.socket()
                try:
                    sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
                    sock.bind((addr,0 if test else 443))
                    server=await asyncio.start_server(lambda r,w,h=name:forward(r,w,h,gw,ip),sock=sock)
                except OSError as exc:
                    sock.close()
                    raise RuntimeError(f'{addr} 端口不可用，请检查是否已启动旧版转发。') from exc
                servers.append(server)
            await asyncio.gather(*(probe(s,h) for s,h in zip(servers,targets.values())))
            if test:return
            if not valid(gw):raise RuntimeError('手机网络已变化')
            await asyncio.to_thread(elevate,e.os.getpid())
            e.event('Sky mapped')
            for _ in range(75):
                if status()=='active':break
                await asyncio.sleep(.2)
            else:raise RuntimeError('未能添加映射，请检查 hosts 冲突和系统权限。')
            self.active=True
            self.ready.set()
            while not self.done.is_set():
                if not e.readstate() and e.listening() and not self.done.is_set():
                    await asyncio.sleep(1)
                    continue
                if not valid(gw) or status()!='active':
                    raise RuntimeError('网络或映射已变化，Skydive 兼容已停止。')
                await asyncio.sleep(.5)
        finally:
            if not test and broker.conn:
                await asyncio.to_thread(elevate,0)
                e.event('Sky unmapped')
            for server in servers:server.close()

import json
report=e.root/'sky13.json'
retry=e.root/'sky13.retry'

def snapshot():
    try:
        row=json.loads(report.read_text('utf8'))
        if 0<=time.time()-row['at']<6:return row
    except (ValueError,OSError,KeyError):pass
    return {}

def publish(state,detail=''):
    tmp=report.with_suffix('.tmp')
    try:tmp.write_text(json.dumps(dict(state=state,detail=detail,at=time.time())),encoding='utf8')
    except OSError:return
    try:e.os.replace(tmp,report)
    except OSError:pass

def ensure(recheck=False):
    if e.quit_requested.is_set():return
    row=snapshot()
    if recheck and row.get('state')=='error':retry.touch()
    if not row or row['state']=='off':e.launch_companion('--sky')

def monitor():
    mutex=ctypes.WinDLL('kernel32',use_last_error=True).CreateMutexW
    mutex.restype=ctypes.c_void_p
    handle=mutex(None,False,r'Local\USBLinkSky13')
    if not handle:return
    try:
        if ctypes.get_last_error()!=183:monitor_loop()
    finally:
        if broker.conn:
            broker.conn.close()
            broker.conn=None
        broker.attempted=False
        ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(handle))

def monitor_loop():
    session=Session()
    blocked=None
    failure=''
    retry_at=0
    idle=0
    while True:
        try:
            mode=e.current()
            d=e.readstate()
            proxy=mode in ('gpt','global') and not e.exiting.is_set() and not e.quit_requested.is_set()
            gw=d.get('gateway') if proxy and d.get('direct') is False and e.running(d) else None
            if proxy and not d and session.active and e.listening():
                publish('waiting')
                time.sleep(1)
                continue
            if proxy:idle=0
            if retry.exists():
                retry.unlink(missing_ok=True)
                broker.attempted=False
                blocked=None
            if session.active:
                if not gw or gw!=session.gateway:
                    publish('cleanup')
                    session.stop()
                    continue
                publish('ready')
            elif blocked==(mode,gw) and (not retry_at or time.monotonic()<retry_at):
                publish('error',failure)
            else:
                blocked=None
                if status() in ('active','partial'):
                    publish('cleanup')
                    session.stop(repair=True)
                if not proxy:
                    publish('off')
                    idle+=1
                    if idle>=6 or e.exiting.is_set():return
                elif not gw:
                    publish('waiting')
                else:
                    idle=0
                    publish('starting')
                    try:
                        session.start()
                    except Exception as exc:
                        blocked=(mode,gw)
                        failure=str(exc)[:160] or type(exc).__name__
                        e.event('Sky unavailable '+type(exc).__name__)
                        retry_at=0 if broker.attempted and not broker.conn else time.monotonic()+30
                        publish('error',failure)
                    continue
        except Exception as exc:
            failure=str(exc)[:160]
            retry_at=0
            blocked=(locals().get('mode'),locals().get('gw'))
            publish('error',failure)
        time.sleep(.65)
