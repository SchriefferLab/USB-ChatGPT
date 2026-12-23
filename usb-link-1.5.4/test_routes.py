"""Tests of incremental repair. All listeners, checks, and the hosts editor are simulated."""
import asyncio,threading
from types import SimpleNamespace
from unittest.mock import patch,Mock
from contextlib import ExitStack
import sky,connectivity as c

async def scenario():
    all_names=set(sky.targets.values())
    upload='sdmntprkoreacentral.oaiusercontent.com'
    protected='ws.chatgpt.com'
    mapped=set()
    changes=[]
    hits=[]
    pool=[]
    session=sky.Session()
    session.done=threading.Event()
    session.ready=threading.Event()
    def apply(pid,names=None):
        if pid:
            assert not mapped.intersection(names) and protected not in names
            changes.append(set(names))
            mapped.update(names)
            if upload in names:session.done.set()
        else:
            changes.append('restored')
            mapped.clear()
    async def bind(*args,**kwargs):
        srv=Mock()
        pool.append(srv)
        return srv
    async def probe(server,host):
        hits.append(host)
        if host==upload and hits.count(host)==1:raise OSError('offline')
    clocks=iter((0,31,32))
    with ExitStack() as stack:
        for obj,attr,value in (
            (sky,'source',lambda:('test','mock')),(sky,'valid',lambda g:True),
            (sky,'mapping',lambda:(set(mapped),{protected})),(sky,'elevate',apply),
            (sky,'broker',SimpleNamespace(conn=True)),(sky,'probe',probe),
            (sky,'time',SimpleNamespace(monotonic=lambda:next(clocks))),
            (sky.e,'event',Mock()),(sky.e,'readstate',lambda:dict(pid=1)),
            (sky,'socket',Mock()),(asyncio,'start_server',bind)):
            stack.enter_context(patch.object(obj,attr,value))
        await session.serve()
    assert changes==[all_names-{protected,upload},{upload},'restored'],changes
    assert session.missing=={protected}
    assert hits.count(upload)==2 and hits.count(protected)==0
    assert all(hits.count(h)==1 for h in all_names-{protected,upload})
    assert all(server.close.called for server in pool) and not mapped
    print('partial startup, retry, conflict preservation and cleanup passed')

def diagnosis():
    host='codex-cloud-backend.chatgpt.com'
    with patch.object(sky,'mapping',return_value=({host},set())),patch.object(c,'ping',return_value=(True,'HTTP 401')) as ping:
        with patch.object(c.socket,'getaddrinfo',return_value=[(0,0,0,0,('0.0.0.0',443))]):
            assert not c.check_site(('cloud',host,'/'))[0]
            assert ping.call_count==1
        with patch.object(c.socket,'getaddrinfo',return_value=[(0,0,0,0,('127.0.0.24',443))]):
            assert c.check_site(('cloud',host,'/'))[0]
            assert ping.call_count==3
    print('detect misrouting even when the proxy itself works')

if __name__=='__main__':
    asyncio.run(scenario())
    diagnosis()
