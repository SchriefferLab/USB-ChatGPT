"""Loopback-only upload and response regression tests. Never uses user files or an external endpoint."""
import asyncio,hashlib,time
from unittest.mock import patch
import engine as e,sky

BLOB='sdmntprkoreacentral.oaiusercontent.com'
CHUNK=bytes(range(256))*256
REAL_OPEN=asyncio.open_connection

async def simulate():
    seen=[]
    async def phone(reader,writer):
        try:
            header=await reader.readuntil(b'\r\n\r\n')
            seen.append(header.splitlines()[0])
            writer.write(b'HTTP/1.1 200 Connection Established\r\n\r\n')
            await writer.drain()
            digest=hashlib.sha256()
            n=0
            while data:=await reader.read(65536):
                n+=len(data)
                digest.update(data)
            # Storage may confirm the upload only after the sending half is closed.
            await asyncio.sleep(.15)
            writer.write(str(n).encode()+b' '+digest.hexdigest().encode())
            await writer.drain()
        finally:writer.close()
    server=await asyncio.start_server(phone,'127.0.0.1',0)
    calls=[]
    async def in_memory_usb(host,port,**kwargs):
        assert host=='127.0.0.1' and port==27890
        assert kwargs.get('local_addr')==('127.0.0.1',0)
        calls.append((host,port))
        return await REAL_OPEN('127.0.0.1',server.sockets[0].getsockname()[1],**kwargs)
    async def transfer(direct,mib):
        async def handler(r,w):
            if direct:await sky.forward(r,w,BLOB,'127.0.0.1','127.0.0.1')
            else:await e.relay(r,w)
        endpoint=await asyncio.start_server(handler,'127.0.0.1',0)
        async with endpoint:
            r,w=await REAL_OPEN('127.0.0.1',endpoint.sockets[0].getsockname()[1])
            if not direct:
                w.write(f'CONNECT {BLOB}:443 HTTP/1.1\r\nHost: {BLOB}\r\n\r\n'.encode())
                await w.drain()
                assert b' 200 ' in await r.readuntil(b'\r\n\r\n')
            start=time.monotonic()
            digest=hashlib.sha256()
            count=mib*1024*1024//len(CHUNK)
            for _ in range(count):
                digest.update(CHUNK)
                w.write(CHUNK)
                await w.drain()
            w.write_eof()
            resp=await asyncio.wait_for(r.read(),10)
            assert resp==str(count*len(CHUNK)).encode()+b' '+digest.hexdigest().encode(),resp
            w.close()
            print('host forwarding' if direct else 'CONNECT',mib,'MiB, verified bytes and final receipt',round(time.monotonic()-start,2),'s')
    async with server:
        with patch.object(asyncio,'open_connection',in_memory_usb),patch.object(sky,'valid',lambda gw:True),patch.object(e,'active',('USB','127.0.0.1','127.0.0.1')),patch.object(e,'tick',time.monotonic()):
            await transfer(True,512)
            await transfer(False,16)
    assert seen==[f'CONNECT {BLOB}:443 HTTP/1.1'.encode()]*2 and len(calls)==2
    async def forbidden(*a,**kw):raise AssertionError('unexpected fallback')
    with patch.object(asyncio,'open_connection',forbidden):
        try:await e.usb_tunnel('127.0.0.1','127.0.0.1',BLOB+':443',lambda:False,2)
        except ConnectionError:pass
        else:raise AssertionError('stale route was accepted')
    print('no fallback on lost USB route')

if __name__=='__main__':asyncio.run(asyncio.wait_for(simulate(),80))
