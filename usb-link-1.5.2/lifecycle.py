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
        if e.current()=='global':e.restore()
        if e.pac_value()==e.pacurl:e.disable_web()
        if e.current() in ('global','gpt'):raise RuntimeError('代理仍在使用，未停止服务。')
    except Exception:
        e.exiting.clear()
        raise
    for _ in range(80):
        if (not e.running() or e.readstate().get('direct')) and sky.status() not in ('active','partial'):break
        time.sleep(.2)
    e.stopfile.touch()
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
        def send(key):
            return lambda icon,item:self.actions.put(key)
        self.icon=pystray.Icon('USBLink',Image.open(assets/'link.ico').convert('RGBA'),'USB Link · 网络控制台',
            pystray.Menu(pystray.MenuItem('打开控制台',send('show'),default=True),
            pystray.Menu.SEPARATOR,pystray.MenuItem('退出',send('quit'))))
        def setup(icon):
            icon.visible=True
            self.ready=True
        threading.Thread(target=self.icon.run,args=(setup,),daemon=True).start()
        root.after(100,self.poll)
    def poll(self):
        for command,h in signals.items():
            if ctypes.windll.kernel32.WaitForSingleObject(ctypes.c_void_p(h),0)==0:self.actions.put(command)
        while not self.actions.empty():self.callbacks[self.actions.get()]()
        self.root.after(120,self.poll)
    def stop(self):
        self.icon.stop()

signals={}
def init_events():
    create=ctypes.windll.kernel32.CreateEventW
    create.restype=ctypes.c_void_p
    for k in ('show','gpt'):
        signals[k]=create(None,False,False,'Local\\USBLink15_'+k)
def wake(command):
    ctypes.windll.kernel32.SetEvent(ctypes.c_void_p(signals[command]))
