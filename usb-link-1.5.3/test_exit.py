"""Windows integration checks. Real Tk, tray and worker threads, no system proxy changes."""
import os, sys, subprocess, time, tempfile, threading, json, ctypes, traceback
from pathlib import Path
from unittest.mock import patch
from contextlib import ExitStack
from uuid import uuid4

def simulate(case):
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        os.environ['LOCALAPPDATA']=tmp
        import tkinter as tk
        import engine as e, sky, panel, lifecycle as life
        from pystray._win32 import win32
        assert Path(tmp) in e.root.parents
        def replace(obj,name,value):stack.enter_context(patch.object(obj,name,value))
        prefix='Local\\USBLinkTest_'+uuid4().hex
        init=life.init_events
        claim=life.claim_panel
        replace(life,'init_events',lambda:init(prefix))
        replace(life,'claim_panel',lambda:claim(prefix+'mutex'))
        replace(life,'legacy',lambda:[])
        replace(panel,'query_links',lambda:{})
        replace(e,'web_ready',lambda:True)
        replace(e,'flags',lambda:5)
        replace(e,'ensure_health',lambda:None)
        replace(e,'listening',lambda:False)
        replace(sky,'ensure',lambda *a:None)
        replace(sky,'snapshot',lambda:dict(state='off'))
        replace(sky,'status',lambda:'off')
        real_quit=life.shutdown
        releases=threading.Event()
        job_finished=threading.Event()
        job_started=threading.Event()
        cleanup_started=threading.Event()
        cleanup_finished=threading.Event()
        log=[]
        errors=[]
        results=[]
        busy=case in ('test','switch')
        url=[e.pacurl]
        original=(0,'old',e.exceptions)
        local=[original]
        if case=='global':
            local[0]=(1,'192.168.6.1:27890',e.exceptions)
            url[0]=''
            e.modefile.write_text(json.dumps(dict(id='mock',target=local[0],before=original,web=True,bits=5)))
        elif case=='external':
            url[0]='http://example.invalid/other.pac'
        replace(e,'pac_value',lambda:url[0])
        replace(e,'settings',lambda:local[0])
        replace(e,'event',log.append)
        def configure(pac,bits,manual=None):
            if case=='retry' and not failed.is_set():
                failed.set()
                raise OSError('simulated write error')
            if manual:local[0]=tuple(manual)
            url[0]=pac
        replace(e,'configure',configure)
        failed=threading.Event()
        def slow_job(*args):
            job_started.set()
            if not releases.wait(5):errors.append('job timed out')
            job_finished.set()
            raise RuntimeError('late diagnostic must stay hidden')
        replace(e,'diagnose',slow_job)
        replace(panel,'set_mode',slow_job)
        def shutdown():
            if busy and not job_finished.is_set():errors.append('racing the pending job')
            cleanup_started.set()
            if not releases.wait(5):errors.append('cleanup timed out')
            real_quit()
            cleanup_finished.set()
        replace(life,'shutdown',shutdown)
        class TestTray(life.Tray):
            def __init__(self,root,*args):
                self.errors=errors
                root.attributes('-alpha',0)
                self.failure_window=False
                super().__init__(root,*args)
                root.after(100,self.prepare)
                root.after(11000,lambda:self.abort('timeout'))
                root.report_callback_exception=lambda typ,val,tb:self.abort(''.join(traceback.format_exception(typ,val,tb)))
            def abort(self,msg):
                self.errors.append(msg)
                releases.set()
                self.stop()
                self.root.destroy()
            def prepare(self):
                if not self.ready or not self.icon._menu_handle:
                    self.root.after(50,self.prepare)
                    return
                if case=='tray':
                    self.root.tk.call(self.root.protocol('WM_DELETE_WINDOW'))
                    assert self.root.state()=='withdrawn' and self.icon.visible
                    self.icon()
                    self.root.after(260,self.restored)
                    return
                if busy:
                    canvas=self.root.winfo_children()[0]
                    x,y=(584,580) if case=='test' else (548,375)
                    for ev in ('<Motion>','<Button-1>','<ButtonRelease-1>'):
                        canvas.event_generate(ev,x=int(x*canvas.winfo_width()/700),y=int(y*canvas.winfo_height()/682))
                    self.root.after(30,self.click)
                    return
                self.click()
            def restored(self):
                assert self.root.state()=='normal'
                self.root.withdraw()
                self.click()
            def click(self):
                if busy:assert job_started.is_set()
                if self.root.state()=='normal':
                    pop=tk.Toplevel(self.root)
                    pop.attributes('-alpha',0)
                    pop.transient(self.root)
                    self.root.update_idletasks()
                self.start=time.perf_counter()
                self.hid=None
                assert win32.PostMessage(self.icon._hwnd,win32.WM_NOTIFY,0,win32.WM_RBUTTONUP)
                self.root.after(3,self.verify)
            def verify(self):
                ms=(time.perf_counter()-self.start)*1000
                if self.icon.visible or self.root.state()!='withdrawn':
                    assert ms<350,('slow hide',ms)
                    self.root.after(3,self.verify)
                    return
                assert not any(isinstance(x,tk.Toplevel) for x in self.root.winfo_children())
                assert not cleanup_finished.is_set()
                results.append(round(ms,1))
                self.actions.put('quit')
                self.actions.put('show')
                self.actions.put('gpt')
                self.root.after(330,self.finish)
            def finish(self):
                assert not self.icon.visible and self.root.state()=='withdrawn'
                assert busy or cleanup_started.is_set()
                releases.set()
                if case=='retry' and not self.failure_window:
                    self.root.after(300,self.retry)
            def retry(self):
                assert failed.is_set() and self.icon.visible and self.root.state()=='normal'
                assert not e.exiting.is_set() and not e.quit_requested.is_set()
                assert any(isinstance(x,tk.Toplevel) and x.title()=='退出未完成' for x in self.root.winfo_children())
                self.failure_window=True
                releases.clear()
                self.click()
        replace(life,'Tray',TestTray)
        # Simulate selecting the last menu entry through the real Win32 tray thread.
        replace(win32,'SetForegroundWindow',lambda *args:None)
        replace(win32,'TrackPopupMenuEx',lambda *args:3)
        panel.main()
        assert not errors,errors
        assert results and cleanup_finished.is_set()
        assert log.count('tray exit completed')==1,log
        assert not e.stopfile.exists() and not e.modefile.exists()
        assert url[0]==('http://example.invalid/other.pac' if case=='external' else '')
        assert local[0]==original
        print(case,results,'ms')

if __name__=='__main__':
    if len(sys.argv)>1:simulate(sys.argv[1])
    else:
        for case in ('tray','global','test','switch','retry','external'):
            subprocess.run([sys.executable,'-X','utf8',__file__,case],check=True,timeout=20)
