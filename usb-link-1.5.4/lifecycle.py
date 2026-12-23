import ctypes,os,time,threading,queue,sys
from pathlib import Path
import psutil
import engine as e
import sky

def legacy():
    if not e.frozen:return []
    folder=Path(sys.executable).parent
    names={'usb-link.exe',*(f'usb-link-1.{i}.exe' for i in range(5))}
    found=[]
    for p in psutil.process_iter(['name']):
        if (p.info['name'] or '').lower() not in names:continue
        try:
            if Path(p.exe()).parent!=folder or p.username()!=psutil.Process().username():continue
            args=p.cmdline()[1:]
            if args and args[0] in ('--worker','--sky','--health','--pac','--guard'):
                found.append(p)
        except psutil.Error:pass
    return found

def shutdown():
    e.exiting.set()
    try:
        _restore_and_stop()
    except Exception:
        e.exiting.clear()
        raise

def _restore_and_stop():
    if e.current()=='global':e.restore()
    if e.pac_value()==e.pacurl:e.disable_web()
    if e.current() in ('global','gpt'):raise RuntimeError('代理仍在使用，未停止服务。')
    for _ in range(80):
        if (not e.running() or e.readstate().get('direct')) and sky.status() not in ('active','partial'):break
        time.sleep(.2)
    if sky.status() in ('active','partial'):
        raise RuntimeError('Skydive 临时映射尚未清理，请检查 hosts 权限后再退出。')
    e.stopfile.touch()
    try:
        for _ in range(32):
            if not e.listening():break
            time.sleep(.15)
        old=legacy()
        parents=set()
        for p in old:
            try:parents.add(p.ppid())
            except psutil.Error:pass
        for p in old:
            if p.pid not in parents:
                try:p.terminate()
                except psutil.Error:pass
        _,alive=psutil.wait_procs(old,timeout=4)
        for p in alive:
            try:p.kill()
            except psutil.Error:pass
    finally:
        e.stopfile.unlink(missing_ok=True)
    e.event('tray exit completed')

class Tray:
    def __init__(self,root,assets,show,quit_app,gpt):
        import pystray
        from PIL import Image
        self.actions=queue.Queue()
        self.ready=False
        self.root=root
        self.callbacks={'show':show,'quit':quit_app,'gpt':gpt}
        root.bind('<<USBLinkQuit>>',self._dispatch)
        self.icon=pystray.Icon('USBLink',Image.open(assets/'link.ico').convert('RGBA'),'USB Link · 网络控制台',
            pystray.Menu(pystray.MenuItem('打开控制台',lambda icon,item:self.actions.put('show'),default=True),
            pystray.Menu.SEPARATOR,pystray.MenuItem('退出',self._request_quit)))
        def setup(icon):
            icon.visible=True
            self.ready=True
        threading.Thread(target=self.icon.run,args=(setup,),daemon=True).start()
        root.after(100,self.poll)
    def _request_quit(self,icon,item):
        # The menu callback runs on the tray thread. Remove the icon here,
        # and let Tk withdraw its own windows without waiting for a poll.
        if e.quit_requested.is_set():return
        e.quit_requested.set()
        set_closing(True)
        try:
            icon.visible=False
        finally:
            self.actions.put('quit')
            self.root.event_generate('<<USBLinkQuit>>',when='tail')
    def resume(self):
        e.quit_requested.clear()
        set_closing(False)
        self.icon.visible=True
    def _dispatch(self,event=None):
        while not self.actions.empty():
            command=self.actions.get()
            if command=='quit' or not e.quit_requested.is_set():
                self.callbacks[command]()
    def poll(self):
        for command,h in signals.items():
            if ctypes.windll.kernel32.WaitForSingleObject(ctypes.c_void_p(h),0)==0:self.actions.put(command)
        self._dispatch()
        self.root.after(120,self.poll)
    def stop(self):
        self.icon.stop()

signals={}
closing_event=None
def init_events(prefix='Local\\USBLink15_'):
    global closing_event
    create=ctypes.windll.kernel32.CreateEventW
    create.restype=ctypes.c_void_p
    for k in ('show','gpt'):
        signals[k]=create(None,False,False,prefix+k)
    closing_event=ctypes.c_void_p(create(None,True,False,prefix+'closing'))
def set_closing(value):
    k=ctypes.windll.kernel32
    (k.SetEvent if value else k.ResetEvent)(closing_event)

def claim_panel(name=r'Local\USBLinkPanel_3'):
    # A second launch during cleanup must not start a competing proxy or
    # accidentally reopen the old window. Let the new instance take over.
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateMutexW.restype=ctypes.c_void_p
    handle=ctypes.c_void_p(k.CreateMutexW(None,True,name))
    if not handle:raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error()==183:
        while k.WaitForSingleObject(closing_event,0)==0:
            result=k.WaitForSingleObject(handle,150)
            if result in (0,128):break
            if result!=258:raise ctypes.WinError(ctypes.get_last_error())
        else:
            k.CloseHandle(handle)
            return False
    set_closing(False)
    return True
def wake(command):
    ctypes.windll.kernel32.SetEvent(ctypes.c_void_p(signals[command]))
