import engine as e
import sys,os,ctypes,time,asyncio,threading,queue,contextlib,io,json
from pathlib import Path
assets=Path(__file__).resolve().parent

def run_bg():
    arg=sys.argv[1] if len(sys.argv)>1 else ''
    if arg=='--restore':
        import tkinter as tk
        from tkinter import messagebox
        win=tk.Tk();win.withdraw()
        if messagebox.askyesno('USB Link · 恢复','关闭本工具的代理和后台，并撤销 USB Link 2 规则？请先关闭主窗口，保存工作并退出 ChatGPT。'):
            try:
                e.restore()
                e.disable_web()
                e.stopfile.touch()
                time.sleep(3)
                rules="Get-NetFirewallRule -Group 'USB Link 2' -ErrorAction SilentlyContinue | Where-Object {$_.Name -like 'USBLink-2-*'}"
                if e.ps('('+rules+' | Measure-Object).Count;exit 0')!='0':
                    e.ps("Start-Process powershell.exe -Verb RunAs -WindowStyle Hidden -Wait -ArgumentList '-NoProfile -Command Get-NetFirewallRule -Name USBLink-2-* -ErrorAction SilentlyContinue | Where-Object {$_.Group -eq ''USB Link 2''} | Remove-NetFirewallRule'")
                if e.ps('('+rules+' | Measure-Object).Count;exit 0')!='0' or e.current() in ('gpt','global') or e.listening():
                    raise RuntimeError('未完全恢复，请重启后再运行恢复工具。')
                messagebox.showinfo('USB Link','本工具的代理和 2.0 防火墙规则已撤销。')
            except Exception as err:messagebox.showerror('恢复未完成',str(err))
        win.destroy()
    elif arg=='--health': e.supervise()
    elif arg=='--pac': e.serve_web()
    elif arg=='--worker': asyncio.run(e.worker())
    elif arg=='--guard': e.guard(sys.argv[-1])
    elif arg=='--selftest':
        import tkinter as tk
        ctypes.windll.user32.SetProcessDPIAware()
        root=tk.Tk();root.withdraw()
        for image in assets.glob('*.png'): tk.PhotoImage(file=str(image))
        assert (assets/'link.ico').is_file()
        assert e.launcher[0]==sys.executable or not e.frozen
        assert 'USBLink-2-' in e.MONITOR
        e.ps("'ok'")
        root.destroy()
        if '--child' not in sys.argv and e.frozen:
            import subprocess
            subprocess.run(e.launcher+['--selftest','--child'],env=e.childenv(),check=True,timeout=45)
    else: return False
    return True

def set_mode(target):
    before=e.current()
    if before=='external': raise RuntimeError('检测到其他代理配置，已保留。')
    if before==target:
        if target=='gpt': e.auto()
        return
    if target=='off':
        if before=='global':
            e.toggle_global()
        if e.current()=='gpt': e.toggle_gpt()
    elif target=='gpt': e.toggle_gpt()
    elif target=='global': e.toggle_global()
    if e.current()!=target: raise RuntimeError('切换未完成，当前配置已保留。请检查手机连接或管理员提示。')
    e.ensure_health()

def query_links():
    return json.loads(e.ps("""
$a=[Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() | Where-Object {$_.OperationalStatus -eq 'Up'}
$u=$a | Where-Object {$_.Description -match 'Remote NDIS|RNDIS'} | Select-Object -First 1
$l=$a | Where-Object {$_.NetworkInterfaceType -eq 'Ethernet' -and $_.Description -notmatch 'Remote NDIS|RNDIS|Virtual|Hyper-V|VMware'} | Select-Object -First 1
function LinkIP($n){if($n){[string]($n.GetIPProperties().UnicastAddresses.Address | Where-Object {$_.AddressFamily -eq 'InterNetwork'} | Select-Object -First 1)}}
@{lan=(LinkIP $l);usb=(LinkIP $u)} | ConvertTo-Json -Compress
"""))

def main():
    import tkinter as tk
    from tkinter import ttk
    title='USB Link  ·  网络控制台'
    mutex=ctypes.WinDLL('kernel32',use_last_error=True).CreateMutexW
    mutex.restype=ctypes.c_void_p
    handle=mutex(None,False,r'Local\USBLinkPanel_3')
    if handle and ctypes.get_last_error()==183:
        hwnd=ctypes.windll.user32.FindWindowW(None,title)
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd,9)
            ctypes.windll.user32.SetForegroundWindow(hwnd)
        return
    ctypes.windll.user32.SetProcessDPIAware()
    root=tk.Tk();root.withdraw()
    root.title(title); root.resizable(False,False)
    root.iconbitmap(str(assets/'link.ico'))
    from PIL import Image,ImageTk
    scale=min(2,ctypes.windll.user32.GetDpiForSystem()/96,(root.winfo_screenheight()-125)/682,(root.winfo_screenwidth()-40)/700)
    def px(x):return round(x*scale)
    W,H=px(700),px(682)
    root.geometry('%dx%d+%d+%d'%(W,H,max(0,(root.winfo_screenwidth()-W)//2),max(0,(root.winfo_screenheight()-H-45)//2)))
    def picture(p):
        im=Image.open(p)
        return ImageTk.PhotoImage(im.resize((px(im.width/2),px(im.height/2)),Image.Resampling.LANCZOS))
    pics={p.stem:picture(p) for p in assets.glob('*.png')}
    c=tk.Canvas(root,width=W,height=H,highlightthickness=0,bg='#F2F5F8')
    c.pack(); c.create_image(0,0,image=pics['base'],anchor='nw')
    dark='#162F42'; sub='#546B7D';teal='#007664'
    def text(x,y,s,size=14,col=dark,b=False,anchor='w',tag='',family='Microsoft YaHei UI'):
        return c.create_text(x,y,text=s,font=(family,-px(size),'bold' if b else 'normal'),anchor=anchor,fill=col,tags=tag)
    def change(item,s): c.itemconfigure(item,text=s)
    text(83,40,'USB Link',23,dark,True,family='Segoe UI')
    text(196,41,'网络控制台',14,sub)
    text(669,41,'刷新状态  ↻',14,teal,True,'e','refresh')
    dot=c.create_oval(53,110,62,119,fill='#68E8C5',outline='')
    health=text(72,114,'正在读取状态',14,'#AAEADD',True)
    heading=text(50,152,'正在连接',30,'white',True)
    caption=text(53,184,'',14,'#C1D5E3')
    text(53,233,'有线网络',14,'#B3CCD9')
    text(366,233,'手机 USB',14,'#B3CCD9')
    lan=text(315,233,'读取中',15,'white',True,'e','', 'Segoe UI')
    usb=text(647,233,'读取中',15,'white',True,'e','', 'Segoe UI')
    text(30,296,'代理模式',18,dark,True)
    text(670,296,'点击卡片切换',13,sub,False,'e')
    modes=['off','gpt','global']
    names=['直连','GPT 专用','全局代理']
    hints=['关闭本工具的代理','桌面应用和网页端','遵循系统代理的应用']
    cards=[]; hover=set();actions={}
    for i,x in enumerate([28,246,464]):
        tag=modes[i]
        im=c.create_image(x,321,image=pics[str(i)+'off'],anchor='nw',tags=tag)
        head=text(x+18,381,names[i],17,dark,True,tag=tag)
        text(x+18,407,hints[i],13,sub,tag=tag)
        cards.append((im,head))
    text(102,488,'自动切换',16,dark,True)
    text(102,511,'跟随网线和手机 USB 的连接状态',13,sub)
    text(102,568,'代理检测',16,dark,True)
    result=text(102,591,'检查转发服务与 ChatGPT 站点',13,sub)
    buttons={}
    for key,y,t in [('auto',500,'开启'),('test',580,'开始检测')]:
        im=c.create_image(522,y-19,image=pics['idle'],anchor='nw',tags=key)
        buttons[key]=(im,text(585,y,t,14,'white',True,'center',key))
    foot=text(30,649,'关闭窗口后，已启动的后台服务将继续运行。',13,sub)
    text(669,649,'USB LINK    /    2.0',11,'#698194',True,'e',family='Segoe UI')
    q=queue.Queue()
    st=dict(busy='',mode='',running=False,refresh=False,last=0,details='',laststate='',checked=False)
    def info(name,content):
        w=tk.Toplevel(root);w.title(name);w.geometry('%dx%d+%d+%d'%(px(594),px(380),root.winfo_x()+px(48),root.winfo_y()+px(120)));w.configure(bg='#F2F5F8')
        w.transient(root);w.iconbitmap(str(assets/'link.ico'))
        tk.Label(w,text=name,font=('Microsoft YaHei UI',-px(19),'bold'),fg=dark,bg='#F2F5F8').pack(anchor='w',padx=20,pady=14)
        box=tk.Text(w,wrap='word',font=('Microsoft YaHei UI',-px(14)),bg='white',fg=dark,padx=14,pady=12,relief='flat',spacing3=6)
        box.pack(fill='both',expand=True,padx=20,pady=(0,18))
        box.insert('1.0',content.strip());box.config(state='disabled')
        w.bind('<Escape>',lambda _:w.destroy())
    def refresh():
        if st['refresh']:return
        st.update(refresh=True,last=time.monotonic())
        def work():
            try: q.put(('links',query_links(),None))
            except Exception as err:q.put(('links',{},str(err)))
        threading.Thread(target=work,daemon=True).start()
    def start(key):
        if key=='refresh': refresh();return
        if st['busy']:return
        if key=='auto' and st['running'] and st['checked']:
            change(foot,'自动切换已在运行，插拔网线或 USB 后会自动更新。');return
        st['busy']=key
        change(foot,{'test':'正在检测代理，请稍候…','auto':'正在检查自动切换服务…'}.get(key,'正在切换模式，请留意 Windows 管理员提示…'))
        def job():
            out=io.StringIO();err=''
            try:
                with contextlib.redirect_stdout(out):
                    if key=='test': e.diagnose()
                    elif key=='auto':
                        e.auto()
                        if not e.running(): raise RuntimeError('后台未启动。请检查管理员提示和配套防火墙规则。')
                    else:set_mode(key)
            except Exception as exc:err=str(exc)
            q.put((key,out.getvalue(),err))
        threading.Thread(target=job,daemon=True).start()
    c.scale('all',0,0,scale,scale)
    def bind(k):
        def enter(_):hover.add(k);c.config(cursor='hand2');paint()
        def leave(_):hover.discard(k);c.config(cursor='');paint()
        c.tag_bind(k,'<Enter>',enter);c.tag_bind(k,'<Leave>',leave)
        c.tag_bind(k,'<Button-1>',lambda _:start(k))
    def paint():
        mode=st['mode']
        for i,(img,h) in enumerate(cards):
            sel=mode==modes[i]
            c.itemconfigure(img,image=pics[str(i)+('on' if sel else 'hover' if modes[i] in hover else 'off')])
            c.itemconfigure(h,fill=teal if sel else dark)
        for k,(img,h) in buttons.items():
            on=k=='auto' and st['running'] and st['checked']
            c.itemconfigure(img,image=pics['light' if on else 'busy' if st['busy'] else 'idle'])
            c.itemconfigure(h,fill=teal if on else sub if st['busy'] else 'white')
            change(h,('检测中…' if k=='test' else '开启中…') if st['busy']==k else ('已运行  ✓' if on else '开启') if k=='auto' else '开始检测')
    for k in modes+['auto','test','refresh']:bind(k)
    def poll():
        while not q.empty():
            key,val,err=q.get()
            if key=='links':
                st['refresh']=False
                change(lan,val.get('lan') or ('未知' if err else '未连接'))
                change(usb,val.get('usb') or ('未知' if err else '未连接'))
                continue
            st['busy']='';refresh()
            if key=='test':
                change(result,time.strftime('%H:%M:%S')+'  ·  '+('检测异常' if err else '检测完成，详见报告'))
                info('代理检测报告',val+'\n'+err)
            elif err: info('操作未完成',val+'\n'+err)
            elif '其他入口' in val:info('桌面端提示',val)
            change(foot,('操作未完成，请查看提示。' if err else '检测完成。' if key=='test' else '设置已更新。已有连接可能需要刷新。'))
        if time.monotonic()-st['last']>12:refresh()
        try:
            mode=e.current(); d=e.readstate()
            st.update(mode=mode,running=e.running())
            label=e.network_label()
            st['checked']=mode!='gpt' or (not d.get('direct') and e.flags()&4 and e.web_ready())
            ok=st['running'] and st['checked'] and label!='等待网络就绪'
            change(health,{'双网':'双网在线','仅 USB':'仅手机 USB','仅有线':'仅有线网络'}.get(label,'后台未就绪') if ok else '请检查后台服务')
            c.itemconfigure(dot,fill='#63EAC2' if ok else '#FFBF69')
            change(heading,{'off':'直连模式','gpt':'GPT 专用','global':'全局代理','external':'外部配置'}[mode])
            desc={'off':'应用使用系统默认网络','global':'支持系统代理的应用使用手机代理','gpt':'ChatGPT 走手机，其他网站走有线','external':'当前由其他工具管理代理'}[mode]
            if mode=='off' and d.get('direct')==False and ok:desc='后台尚未同步，请使用代理检测'
            if not ok:desc='请开启自动切换或运行代理检测'
            elif mode=='gpt' and not d.get('gateway'):desc='手机未连接，ChatGPT 使用有线网络'
            elif mode=='gpt' and label=='仅 USB':desc='ChatGPT 走代理，其他应用用手机共享'
            change(caption,desc)
            paint()
        except Exception as err:change(foot,str(err)[:46])
        root.after(1500,poll)
    def close():
        if st['busy']:change(foot,'操作进行中，完成后即可关闭。')
        else: root.destroy()
    root.protocol('WM_DELETE_WINDOW',close)
    root.bind('<Escape>',lambda _:close())
    poll();root.deiconify()
    if e.running(): threading.Thread(target=e.ensure_health,daemon=True).start()
    root.mainloop()
if __name__=='__main__':
    if not run_bg():main()
