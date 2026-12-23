"""Focused USB Link diagnostics. Only anonymous HTTPS requests to fixed hosts."""
from concurrent.futures import ThreadPoolExecutor
import socket
import subprocess
import psutil
import engine as e
import sky

SITES=(
    ('申请上传地址','chatgpt.com','/backend-api/files'),
    ('文件服务','files.oaiusercontent.com','/'),
    ('视频存储（韩国）','sdmntprkoreacentral.oaiusercontent.com','/'),
    ('Codex 云端','codex-cloud-backend.chatgpt.com','/'),
    ('消息更新','ws.chatgpt.com','/'),
    ('客户端配置','ab.chatgpt.com','/'),
    ('OpenAI API','api.openai.com','/v1/models'),
    ('登录服务','auth.openai.com','/'),
    ('静态资源','cdn.oaistatic.com','/'),
)
EXPECTED={host:ip for ip,host in sky.targets.items()}
EXPECTED_ANON={
    'chatgpt.com':{401}, 'codex-cloud-backend.chatgpt.com':{401,404},
    'files.oaiusercontent.com':{400,404},'sdmntprkoreacentral.oaiusercontent.com':{400,404},
    'api.openai.com':{401},'cdn.oaistatic.com':{404},'ab.chatgpt.com':{403,404},
    'ws.chatgpt.com':{400,404,426},
}

def ping(host,path,local=None):
    e.check_quit()
    if local is not None:
        # Never send a direct test to an unverified or external address.
        if EXPECTED.get(host)!=local:raise ValueError('转发目标不匹配')
        route=['--noproxy','*','--resolve',f'{host}:443:{local}']
    else:
        route=['--noproxy','none.invalid','--proxy','http://'+e.endpoint]
    proc=subprocess.run([e.system/'curl.exe','-q',*route,'--connect-timeout','5',
        '--max-time','10','-sS','-o','NUL','-w','%{remote_ip} %{http_code} %{http_connect} %{ssl_verify_result}',
        'https://'+host+path],capture_output=True,text=True,timeout=12,creationflags=subprocess.CREATE_NO_WINDOW)
    parts=proc.stdout.split()
    if proc.returncode or len(parts)!=4:
        return False,'请求失败 '+str(proc.returncode)
    ip,code,connect,verify=parts
    if ip!=(local or '127.0.0.1') or (not local and connect!='200') or verify!='0' or code=='000':
        return False,'代理或证书校验失败'
    if code=='429':return False,'HTTP 429 限流'
    if code=='403' and host!='ab.chatgpt.com':return False,'HTTP 403 拒绝请求'
    if code.startswith('5'):return False,'HTTP '+code+' 服务端异常'
    ok=code.startswith(('2','3')) or (code.isdigit() and int(code) in EXPECTED_ANON.get(host,set()))
    return ok,'HTTP '+code

def check_site(site):
    title,host,path=site
    expected=EXPECTED.get(host)
    def try_ping(local=None):
        try:return ping(host,path,local)
        except Exception as ex:return False,'失败 '+type(ex).__name__
    ok,a=try_ping()
    info='代理 '+a
    if expected:
        own,conflict=sky.mapping()
        if host not in own or host in conflict:
            return False,title+' · '+info+'，本机转发未覆盖 '+host
        try:
            ips={r[4][0] for r in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)}
        except OSError:
            ips=set()
        if ips!={expected}:
            return False,title+' · '+info+'，系统解析与转发不一致 '+host
        local_ok,b=try_ping(expected)
        ok=ok and local_ok
        info+='，客户端转发 '+b
    return ok,title+' · '+info

def established():
    result=set()
    by_ip=sky.targets
    for c in psutil.net_connections(kind='tcp4'):
        if (c.status!=psutil.CONN_ESTABLISHED or not c.raddr or c.raddr.port!=443
            or c.raddr.ip not in by_ip or not c.pid):continue
        try:
            if psutil.Process(c.pid).name().lower() in ('codex.exe','chatgpt.exe','skydive.exe'):
                result.add(by_ip[c.raddr.ip])
        except psutil.Error:pass
    return result

def report():
    before=e.readstate()
    gw=before.get('gateway')
    if not gw or before.get('direct') or not e.running(before):
        raise RuntimeError('没有可验证的手机代理。')
    print('\n分项检测（匿名 HTTPS，不上传文件）')
    failed=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for site,(ok,info) in zip(SITES,pool.map(check_site,SITES)):
            e.check_quit()
            print(('✓ ' if ok else '! ')+info)
            if not ok:failed.append(site[0])
    print('✓ 表示网络可达。401 表示需要登录。存储根目录的 400、404 和配置站的 403 只表明收到服务响应。')
    print('匿名检测不验证账号权限、实际文件写入或视频处理。')
    try:
        hosts=established()
        print('当前客户端连接 · '+('、'.join(sorted(hosts)) if hosts else '暂未观察到使用本机域名转发的连接'))
    except (OSError,psutil.Error):print('当前连接记录不可用。')
    after=e.readstate()
    if after.get('pid')!=before.get('pid') or not sky.valid(gw):
        raise RuntimeError('检测期间手机网络发生变化，请重新检测。')
    if failed:raise RuntimeError('请检查 '+'、'.join(failed))
