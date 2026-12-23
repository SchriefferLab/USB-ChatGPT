from unittest.mock import patch,MagicMock
import tempfile
from pathlib import Path
import engine as e
with tempfile.TemporaryDirectory() as td:
 e.root=Path(td)
 e.saved=e.root/'old.json'
 e.modefile=e.root/'global.json'
 e.winreg=MagicMock()
 e.winreg.QueryValueEx.return_value=(e.pacurl,1)
 addr='192.168.42.1:27890'
 orig=(0,'old:27890',e.exceptions)
 state=[e.pacurl,5,orig]
 hist=[]
 def config(url,bits,manual=None):
    state[:]=[url,bits,tuple(manual)]
    hist.append((url,bits))
 e.settings=lambda:state[2]
 e.flags=lambda:state[1]
 e.pac_value=lambda:state[0]
 e.phone=lambda:addr
 e.readstate=lambda:dict(gateway=addr.split(':')[0],direct=False,message='双网')
 e.listening=lambda:True
 e.check=lambda a:None
 e.start_auto=lambda:True
 e.configure=config
 e.launch_companion=MagicMock()
 e.sp=MagicMock()
 e.sp.run.return_value.returncode=0
 e.sp.run.return_value.stdout='200 200'
 for _ in range(25):
    e.global_mode()
    assert e.current()=='global'
    e.restore()
    assert state==[e.pacurl,5,orig]
 e.sp.run.return_value.stdout='000 000'
 try:e.global_mode()
 except RuntimeError:pass
 else:raise Exception('failure not detected')
 assert state==[e.pacurl,5,orig] and not e.managed()
 assert all(bits in (3,5) for url,bits in hist)
 print('PASS: 25 round trips, failed tunnel rollback, no DIRECT')
