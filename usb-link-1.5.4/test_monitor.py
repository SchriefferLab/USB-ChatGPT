import sky,engine as e
from unittest.mock import patch,Mock
states=[]
class Fake:
    missing=set()
    active=False
    gateway='a'
    def start(self):
        states.append('start')
        self.active=True
    def stop(self):
        states.append('stop')
        self.active=False
modes=iter([('gpt','a'),('gpt','a'),('global','a'),('gpt',None),('gpt',None),('gpt','a'),('gpt','a')]+[('off',None)]*8)
def current():
    global addr
    mode,addr=next(modes)
    return mode
with patch.object(sky,'Session',Fake),patch.object(sky,'retry') as retry,patch.object(sky,'status',return_value='off'),patch.object(sky,'publish',lambda v,*a:states.append(v)),patch.object(e,'current',current),patch.object(e,'readstate',lambda:dict(gateway=addr,direct=False)),patch.object(e,'running',return_value=True),patch.object(sky.time,'sleep'):
    retry.exists.return_value=False
    sky.monitor_loop()
print(states)
assert states.count('start')==states.count('stop')==2 and 'waiting' in states and states.count('ready')==3
