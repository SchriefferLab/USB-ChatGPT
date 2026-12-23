import sky,engine as e,socket,tempfile,time,subprocess as sp
from pathlib import Path
from unittest.mock import patch
class Fake:
    def __call__(self,hw,action,exe,args,cwd,show):
        assert 'drivers' not in args and str(f) in args
        self.proc=sp.Popen('"'+exe+'" '+args,creationflags=sp.CREATE_NO_WINDOW)
        return 42
fake=Fake()
with tempfile.TemporaryDirectory() as d:
    f=Path(d)/'hosts'
    f.write_bytes(b'#keep')
    socks=[]
    for ip in sky.targets:
        sock=socket.socket()
        sock.bind((ip,socks[0].getsockname()[1] if socks else 0))
        sock.listen()
        socks.append(sock)
    script=sky.editor.replace("Join-Path ([Environment]::SystemDirectory) 'drivers\\etc\\hosts'", "'"+str(f)+"'").replace('Clear-DnsClientCache -ErrorAction SilentlyContinue','').replace('LocalPort 443','LocalPort '+str(sock.getsockname()[1]))
    with patch.object(sky,'editor',script),patch.object(sky,'hosts',f),patch.object(sky.ctypes.windll.shell32,'ShellExecuteW',fake),patch.object(e,'event'):
        sky.elevate(1)
        assert b'USBLink' in f.read_bytes()
        pid=fake.proc.pid
        sky.elevate(0)
        assert f.read_bytes()==b'#keep'
        sky.elevate(1,set(sky.BASE.values()))
        assert sky.status()=='partial'
        assert sky.mapping()[0]==set(sky.BASE.values())
        sky.elevate(1,set(sky.EXTRA.values()))
        assert sky.status()=='active'
        with f.open('ab') as out:out.write(b'\r\n# keep this new line')
        sky.elevate(0)
        assert f.read_bytes()==b'#keep\r\n# keep this new line'
        sky.elevate(1)
        assert fake.proc.pid==pid and b'USBLink' in f.read_bytes()
        sky.broker.conn.close()
        assert fake.proc.wait(timeout=8)==0 and f.read_bytes()==b'#keep\r\n# keep this new line'
        print('broker passed')
