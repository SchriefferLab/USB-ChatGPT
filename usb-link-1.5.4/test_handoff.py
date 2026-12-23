"""Exercise the real Windows single-instance handoff using disposable names."""
from pathlib import Path
from uuid import uuid4
import os, sys, subprocess, tempfile, time

def process(prefix,mode):
    import lifecycle as life
    life.init_events(prefix)
    if mode=='owner':
        assert life.claim_panel(prefix+'mutex')
        print('running',flush=True)
        assert input()=='close'
        life.set_closing(True)
        print('cleaning',flush=True)
        if input()=='fail':
            life.set_closing(False)
            print('resumed',flush=True)
            input()
    else:
        print('request',flush=True)
        print('acquired' if life.claim_panel(prefix+'mutex') else 'existing',flush=True)

def run(recover):
    with tempfile.TemporaryDirectory() as d:
        env=dict(os.environ,LOCALAPPDATA=d)
        prefix='Local\\USBLinkTest_'+uuid4().hex
        processes=[]
        def spawn(mode):
            p=subprocess.Popen([sys.executable,__file__,prefix,mode],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
            processes.append(p)
            return p
        def send(p,value):
            p.stdin.write(value+'\n')
            p.stdin.flush()
        def expect(p,value):
            line=p.stdout.readline().strip()
            assert line==value,(line,value)
        try:
            owner=spawn('owner')
            expect(owner,'running')
            initial=spawn('new')
            expect(initial,'request')
            expect(initial,'existing')
            assert initial.wait(3)==0
            send(owner,'close')
            expect(owner,'cleaning')
            second=spawn('new')
            expect(second,'request')
            time.sleep(.55)
            assert second.poll() is None,'new owner started during cleanup'
            if recover:
                send(owner,'fail')
                expect(owner,'resumed')
                expect(second,'existing')
                send(owner,'done')
            else:
                send(owner,'done')
                expect(second,'acquired')
            assert owner.wait(3)==second.wait(3)==0
            print('handoff passed:', 'failure' if recover else 'success')
        finally:
            for p in processes:
                if p.poll() is None:p.terminate()
                p.wait(3)

if __name__=='__main__':
    if len(sys.argv)>1:process(*sys.argv[1:])
    else:
        run(False)
        run(True)
