import asyncio, ctypes, ssl, threading, time, socket, ipaddress, subprocess
import engine as e

hosts=e.system/'drivers/etc/hosts'
BASE={'127.0.0.22':'chatgpt.com','127.0.0.23':'ab.chatgpt.com'}
EXTRA={'127.0.0.24':'codex-cloud-backend.chatgpt.com',
       '127.0.0.25':'files.oaiusercontent.com','127.0.0.26':'ws.chatgpt.com',
       '127.0.0.27':'sdmntprkoreacentral.oaiusercontent.com'}
targets={**BASE,**EXTRA}
# Only these compiled-in names can ever be sent to the privileged editor.
assert len(targets)<=7
rows=[ip+' '+name+(' # USBLink-Sky-v13' if ip in BASE else ' # USBLink-Cloud-v154')
      for ip,name in targets.items()]

def mapping():
    data=hosts.read_bytes().decode('latin1').splitlines()
    own=set()
    conflicts=set()
    for line in data:
        if line in rows:
            own.add(line.split()[1])
        else:
            for field in line.partition('#')[0].split()[1:]:
                key=field.lower().rstrip('.')
                if key in targets.values():conflicts.add(key)
    return own,conflicts

def status():
    own,conflicts=mapping()
    if own:return 'active' if len(own)==len(rows) and not conflicts else 'partial'
    return 'conflict' if conflicts else 'off'

def mask(names):
    return sum(1<<i for i,h in enumerate(targets.values()) if h in names)

# Only this fixed, embedded hosts editor runs elevated.
editor=r"""
$ErrorActionPreference='Stop'
$file=Join-Path ([Environment]::SystemDirectory) 'drivers\etc\hosts'
$all=@(FIXEDROWS)
$rows=$all
$blocks=@()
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
    $fields=(($line -split '#',2)[0].Trim() -split '\s+')
    foreach($item in $rows){
     if($fields.Where({$_.TrimEnd('.') -eq ($item -split ' ')[1]}).Count){throw 'conflict'}
    }
   }
   $new=$old+$block
  }else{
   $new=$old.Replace($block,'')
   foreach($chunk in $blocks){$new=$new.Replace($chunk,'')}
   foreach($row in $all){$new=[regex]::Replace($new,'(?m)^'+[regex]::Escape($row)+'(?:\r?\n|$)','')}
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
 foreach($item in $rows){if($ips -notcontains ($item -split ' ')[0]){return $false}}
 return ($rows.Count -gt 0)
}
function Cleanup {
 for($i=0;$i -lt 8;$i++){try{EditHosts $false;return}catch{Start-Sleep -Milliseconds 500}}
 throw 'cleanup failed'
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
  if($cmd -gt 0 -and $cmd -lt (1 -shl $all.Count)){
   $rows=@(for($i=0;$i -lt $all.Count;$i++){if($cmd -band (1 -shl $i)){$all[$i]}})
   if(!(Alive)){throw 'listener'}
   EditHosts $true
   $mapped=$true
   $nl=[Environment]::NewLine
   $blocks+=($nl+($rows -join $nl)+$nl)
  }elseif($cmd -eq 0){
   Cleanup
   $mapped=$false
   $blocks=@()
  }else{break}
  $stream.WriteByte(75)
 }
}finally{if($mapped){Cleanup};$client.Close()}
""".replace('FIXEDROWS',','.join("'"+row+"'" for row in rows))

class Broker:
    conn=None
    attempted=False
    def request(self,cmd):
        if cmd!=b'\x00':e.check_quit()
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
                if cmd!=b'\x00':e.check_quit()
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
            if cmd!=b'\x00':e.check_quit()
            self.conn.sendall(cmd)
            if self.conn.recv(1)!=b'K':raise OSError('管理通道已关闭，请重选模式。')
        except Exception:
            self.conn.close()
            self.conn=None
            raise

broker=Broker()

def elevate(pid,names=None):
    if not pid:broker.request(b'\x00');return
    bits=mask(targets.values() if names is None else names)
    if not bits:raise RuntimeError('没有通过检查的转发入口。')
    broker.request(bytes([bits]))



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
    try:
        src,remote=await e.usb_tunnel(gw,ip,host+':443',lambda:valid(gw),10)
        await e.exchange(r,w,src,remote)
    except (OSError,ValueError,EOFError,asyncio.LimitOverrunError):pass
    finally:
        w.close()
        if remote:remote.close()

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
            self.thread.join(20)
            if self.thread.is_alive():raise RuntimeError('转发仍在收尾，请稍候。')
        if status() in ('active','partial'):elevate(0)
        for _ in range(50):
            if status() not in ('active','partial'):return
            time.sleep(.2)
        raise RuntimeError('映射尚未清理，请重新选择代理模式重试。')
    async def serve(self,test=False):
        own,conflicts=mapping()
        if not test and own:raise RuntimeError('检测到未清理的映射。')
        gw,ip=await asyncio.to_thread(source)
        self.gateway=gw
        servers={}
        mapped=set()
        self.missing=set(targets.values())
        async def open_one(addr,host):
            sock=socket.socket()
            srv=None
            try:
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
                sock.bind((addr,0 if test else 443))
                srv=await asyncio.start_server(lambda r,w:forward(r,w,host,gw,ip),sock=sock)
                await probe(srv,host)
                servers[host]=srv
            except BaseException:
                if srv:srv.close()
                else:sock.close()
                raise
        async def try_missing():
            _,conflicts=mapping()
            pending={h:open_one(a,h) for a,h in targets.items()
                     if h not in servers and (test or h not in conflicts)}
            results=await asyncio.gather(*pending.values(),return_exceptions=True)
            for h,res in zip(pending,results):
                if isinstance(res,BaseException):
                    if test:raise res
                    e.event('TLS probe failed '+h+' '+type(res).__name__)
            if test:return
            new=set(servers)-mapped
            if not new:return
            if not valid(gw) or self.done.is_set():raise RuntimeError('手机网络已变化')
            e.check_quit()
            await asyncio.to_thread(elevate,e.os.getpid(),new)
            mapped.update(new)
            own,conflicts=mapping()
            if own!=mapped or conflicts.intersection(mapped):
                raise RuntimeError('临时映射检查失败。')
            self.missing=set(targets.values())-mapped
            e.event('USB TLS ready '+','.join(sorted(new)))
        try:
            await try_missing()
            if test:return
            if not mapped:raise RuntimeError('转发自检均未通过，请检查手机代理或端口冲突。')
            self.active=True
            self.ready.set()
            delay=30
            retry_at=time.monotonic()+delay
            while not self.done.is_set():
                if not e.readstate() and e.listening() and not e.quit_requested.is_set():
                    await asyncio.sleep(1)
                    continue
                own,conflicts=mapping()
                if not valid(gw) or own!=mapped or conflicts.intersection(mapped):
                    raise RuntimeError('网络或映射已变化，转发已停止。')
                if self.missing and time.monotonic()>=retry_at:
                    await try_missing()
                    delay=min(300,delay*2)
                    retry_at=time.monotonic()+delay
                await asyncio.sleep(.5)
        finally:
            try:
                if mapped and broker.conn:
                    await asyncio.to_thread(elevate,0)
                    e.event('Sky unmapped')
            finally:
                for server in servers.values():server.close()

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
    if not row or row['state']=='off' or (recheck and row['state']=='error'):e.launch_companion('--sky')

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
                if session.missing:
                    publish('partial','、'.join(sorted(session.missing)))
                else:publish('ready')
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
