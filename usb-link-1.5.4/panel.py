import engine as e
import sky
import lifecycle as life
import sys,os,ctypes,time,asyncio,threading,queue,contextlib,io,json
from pathlib import Path
assets=Path(__file__).resolve().parent

def run_bg():
    arg=sys.argv[1] if len(sys.argv)>1 else ''
    if arg=='--selftest':
        import tkinter as tk
        import connectivity
        ctypes.windll.user32.SetProcessDPIAware()
        root=tk.Tk();root.withdraw()
        for image in assets.glob('*.png'): tk.PhotoImage(file=str(image))
        assert (assets/'link.ico').is_file()
        assert e.launcher[0]==sys.executable or not e.frozen
        assert 'GPTUSB-7D2C-' in e.MONITOR
        assert len(sky.targets)==6 and set(sky.targets.values())==set(connectivity.EXPECTED)
        assert set(connectivity.EXPECTED)<=set(s[1] for s in connectivity.SITES)
        assert sky.mask(sky.targets.values())==63
        assert b'oaiusercontent.com' in e.pacdata and b'api.openai.com' in e.pacdata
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
    # IP_ADAPTER_INFO prefix on Windows.
    C=ctypes
    class Address(C.Structure):
        _fields_=[('next',C.c_void_p),('ip',C.c_char*16),('mask',C.c_char*16),('ctx',C.c_uint)]
    class Adapter(C.Structure):
        _fields_=[('next',C.c_void_p),('combo',C.c_uint),('name',C.c_char*260),
                  ('desc',C.c_char*132),('length',C.c_uint),('mac',C.c_byte*8),
                  ('index',C.c_uint),('kind',C.c_uint),('dhcp',C.c_uint),
                  ('current',C.c_void_p),('addr',Address),('gw',Address)]
    size=C.c_ulong()
    f=C.windll.iphlpapi.GetAdaptersInfo
    if f(None,C.byref(size))!=111:return {}
    buf=C.create_string_buffer(size.value)
    if f(buf,C.byref(size)):return {}
    result={}
    ptr=C.addressof(buf)
    while ptr:
        a=Adapter.from_address(ptr)
        ptr=a.next
        ip=a.addr.ip.decode()
        if not ip or ip=='0.0.0.0' or ip.startswith('169.254.'):continue
        desc=a.desc.lower()
        if b'rndis' in desc or b'remote ndis' in desc:result['usb']=ip
        elif a.kind==6 and not any(x in desc for x in (b'virtual',b'vmware',b'hyper-v')):
            result.setdefault('lan',ip)
    return result



def main():
    import tkinter as tk
    from tkinter import ttk
    opening='--gpt' in sys.argv
    life.init_events()
    title='USB Link  ·  网络控制台'
    if not life.claim_panel():
        life.wake('gpt' if opening else 'show')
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
    skybtn=text(554,41,'Codex / Skydive  ·  自动',14,teal,True,'e')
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
    result=text(102,591,'检查视频上传、云端连接、登录与消息更新',13,sub)
    buttons={}
    for key,y,t in [('auto',500,'开启'),('test',580,'开始检测')]:
        im=c.create_image(522,y-19,image=pics['idle'],anchor='nw',tags=key)
        buttons[key]=(im,text(585,y,t,14,'white',True,'center',key))
    foot=text(30,649,'关闭窗口收至托盘，右键托盘图标可退出。',13,sub)
    text(669,649,'USB LINK    /    1.5.4',11,'#698194',True,'e',family='Segoe UI')
    q=queue.Queue()
    st=dict(web=None,sky='off',retry=False,failed='',busy='',mode='',running=False,refresh=False,last=0,details='',laststate='',checked=False)
    def info(name,content):
        if e.quit_requested.is_set():return
        w=tk.Toplevel(root);w.title(name);w.geometry('%dx%d+%d+%d'%(px(594),px(380),root.winfo_x()+px(48),root.winfo_y()+px(120)));w.configure(bg='#F2F5F8')
        w.transient(root);w.iconbitmap(str(assets/'link.ico'))
        tk.Label(w,text=name,font=('Microsoft YaHei UI',-px(19),'bold'),fg=dark,bg='#F2F5F8').pack(anchor='w',padx=20,pady=14)
        box=tk.Text(w,wrap='word',font=('Microsoft YaHei UI',-px(14)),bg='white',fg=dark,padx=14,pady=12,relief='flat',spacing3=6)
        box.pack(fill='both',expand=True,padx=20,pady=(0,18))
        box.insert('1.0',content.strip());box.config(state='disabled')
        w.bind('<Escape>',lambda _:w.destroy())
    def refresh():
        if st['refresh'] or e.quit_requested.is_set():return
        st.update(refresh=True,last=time.monotonic())
        def work():
            try:
                links=query_links()
                links.update(web=bool(e.flags()&4 and e.web_ready()) if e.current()=='gpt' else None)
                q.put(('links',links,None))
            except Exception as err:q.put(('links',{},str(err)))
        threading.Thread(target=work,daemon=True).start()
    def start(key):
        if e.quit_requested.is_set() or st.get('closing'):return
        if key=='refresh': refresh();return
        if st['busy']:return
        if key=='auto' and st['running'] and st['checked'] and st['sky']!='error':
            change(foot,'自动切换已在运行，插拔网线或 USB 后会自动更新。');return
        st['busy']=key
        st['failed']=''
        paint()
        change(foot,{'test':'正在检测代理，请稍候…','auto':'正在检查自动切换服务…'}.get(key,'正在切换模式，请留意 Windows 管理员提示…'))
        root.update_idletasks()
        def job():
            out=io.StringIO();err=''
            try:
                with contextlib.redirect_stdout(out):
                    e.check_quit()
                    if key=='launch':
                        if e.current()=='global':e.auto()
                        else:set_mode('gpt')
                        if e.current() not in ('global','gpt') or not e.running():raise RuntimeError('请检查 USB 网络。')
                        e.ensure_health()
                        sky.ensure()
                        if e.ps("if(Get-Process ChatGPT -ErrorAction SilentlyContinue){'yes'}")=='yes':
                            e.ps("$p=Get-AppxPackage OpenAI.Codex;Start-Process explorer.exe -ArgumentList ('shell:AppsFolder\\'+$p.PackageFamilyName+'!App')")
                    elif key=='test': e.diagnose()
                    elif key=='auto':
                        e.auto()
                        if not e.running(): raise RuntimeError('后台未启动。请检查管理员提示和配套防火墙规则。')
                    else:
                        set_mode(key)
                        if e.current()!=key:raise RuntimeError('模式已变化，请检查系统设置。')
                        if key=='gpt':
                            if not e.web_ready() or not e.flags()&4:raise RuntimeError('自动代理脚本未就绪。')
                            if e.readstate().get('gateway'):e.check(e.endpoint,('chatgpt.com',))
                            elif not e.running():raise RuntimeError('本机服务未运行。')
            except Exception as exc:err=str(exc)
            if e.quit_requested.is_set():return
            if key in ('gpt','global','auto'):
                try:sky.ensure(True)
                except Exception as ex:err=err or str(ex)
            q.put((key,out.getvalue(),err))
        st['job']=threading.Thread(target=job,daemon=True)
        st['job'].start()
    c.scale('all',0,0,scale,scale)
    def bind(k):
        def enter(_):hover.add(k);c.config(cursor='hand2');paint()
        def leave(_):hover.discard(k);c.config(cursor='');paint()
        c.tag_bind(k,'<Enter>',enter);c.tag_bind(k,'<Leave>',leave)
        c.tag_bind(k,'<Button-1>',lambda _:start(k))
    def paint():
        busy=st['busy']
        mode=busy if busy in modes else st['mode']
        if busy in modes:
            change(heading,names[modes.index(mode)])
            change(health,'切换中…')
            change(caption,'正在应用设置并检查网络，请稍候')
            c.itemconfigure(dot,fill='#FFBF69')
        label={'ready':'转发就绪','partial':'部分可用','starting':'连接中…','waiting':'等待 USB','error':'未就绪','cleanup':'清理中…','off':'直连'}.get(st['sky'],'自动')
        change(skybtn,'Codex / Skydive  ·  '+label)
        c.itemconfigure(skybtn,fill='#A85109' if st['sky'] in ('error','partial') else teal)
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
        if e.quit_requested.is_set():
            root.after(150,poll)
            return
        while not q.empty():
            key,val,err=q.get()
            if key=='links':
                st['refresh']=False
                st['web']=val.get('web')
                if st['retry']:st['retry']=False;refresh()
                change(lan,val.get('lan') or ('未知' if err else '未连接'))
                change(usb,val.get('usb') or ('未知' if err else '未连接'))
                continue
            st['busy']=''
            if key in modes:
                st['web']=None
                st['failed']='pending' if err else ''
            if st['refresh']:st['retry']=True
            else:refresh()
            if key=='test':
                change(result,time.strftime('%H:%M:%S')+'  ·  '+('检测异常' if err else '检测完成，详见报告'))
                info('代理检测报告',val+'\n'+err)
            elif err: show();info('操作未完成',val+'\n'+err)
            elif '云服务匿名检测' in val:info('云服务提示',val)
            elif '其他入口' in val:info('桌面端提示',val)
            change(foot,('操作未完成，请查看提示。' if err else '检测完成。' if key=='test' else '设置已更新。已有连接可能需要刷新。'))
        if time.monotonic()-st['last']>8:refresh()
        if st['busy']:
            paint();root.after(100,poll);return
        row=sky.snapshot()
        state=row.get('state','auto')
        if state!=st['sky']:
            if state=='error':change(foot,('转发未就绪 · '+row.get('detail','')+'，请重选模式')[:44])
            elif state=='partial':change(foot,'部分域名转发不可用，将自动重试。点击「开始检测」查看详情。')
            elif state=='starting':change(foot,'正在配置 Codex 与上传服务临时 hosts 映射，请留意授权。')
            elif state=='ready':change(foot,'本地转发已就绪，可点击「开始检测」检查上传和云服务。')
            elif state=='waiting':change(foot,'连接手机 USB 后将自动配置客户端转发。')
            elif state=='off':change(foot,'直连模式，客户端转发已停止。')
            st['sky']=state
        try:
            mode=e.current(); d=e.readstate()
            st.update(mode=mode,running=e.running())
            label=e.network_label()
            st['checked']=mode!='gpt' or (not d.get('direct') and st['web'] is True)
            ok=st['running'] and st['checked'] and label!='等待网络就绪'
            change(health,{'双网':'双网在线','仅 USB':'仅手机 USB','仅有线':'仅有线网络'}.get(label,'后台未就绪') if ok else '请检查后台服务')
            c.itemconfigure(dot,fill='#63EAC2' if ok else '#FFBF69')
            change(heading,{'off':'直连模式','gpt':'GPT 专用','global':'全局代理','external':'外部配置'}[mode])
            desc={'off':'应用使用系统默认网络','global':'支持系统代理的应用使用手机代理','gpt':'ChatGPT 走手机，其他网站走有线','external':'当前由其他工具管理代理'}[mode]
            if mode=='off' and d.get('direct')==False and ok:desc='后台尚未同步，请使用代理检测'
            if not ok:desc='请开启自动切换或运行代理检测'
            elif mode=='gpt' and not d.get('gateway'):desc='手机未连接，ChatGPT 使用有线网络'
            elif mode=='gpt' and label=='仅 USB':desc='ChatGPT 走代理，其他应用用手机共享'
            if mode=='gpt' and st['web'] is None:change(health,'正在核对配置');desc='正在检查本机代理服务'
            if st['failed']=='pending':st['failed']=mode
            if st['failed']==mode:
                change(health,'上次操作未通过检查')
                c.itemconfigure(dot,fill='#FFBF69')
                desc='当前显示实际配置，请运行代理检测'
            change(caption,desc)
            paint()
        except Exception as err:change(foot,str(err)[:46])
        root.after(400,poll)
    def show():
        if e.quit_requested.is_set():return
        root.deiconify();root.lift();root.focus_force()
    def close():
        if tray.ready:root.withdraw()
        else:change(foot,'托盘尚未就绪，请稍后再试。')
    def quit_app():
        if st.get('closing'):return
        st['closing']=True
        root.withdraw()
        for w in root.winfo_children():
            if isinstance(w,tk.Toplevel):w.destroy()
        pending=st.get('job')
        done=queue.Queue()
        def stop():
            try:
                if pending:pending.join()
                life.shutdown()
            except Exception as exc:
                done.put(str(exc) or type(exc).__name__)
            else:
                done.put(None)
        def check():
            if done.empty():root.after(50,check);return
            err=done.get()
            if err is not None:
                # Do not replay reports, prompts or launch requests from before exit.
                while not q.empty():q.get_nowait()
                st.update(closing=False,busy='',job=None,refresh=False,last=0,requested=False)
                tray.resume()
                show()
                change(foot,'退出未完成，请检查提示后重试。')
                info('退出未完成',err)
                if e.running():e.ensure_health()
                return
            tray.stop();root.destroy()
        threading.Thread(target=stop,daemon=True).start()
        check()
    tray=life.Tray(root,assets,show,quit_app,lambda:start('launch'))
    root.protocol('WM_DELETE_WINDOW',close)
    root.bind('<Escape>',lambda _:close())
    def maintain():
        try:
            if e.quit_requested.is_set():return
            if sky.snapshot().get('state','off')=='off' and (e.current() in ('gpt','global') or sky.status() in ('active','partial')):
                if not st.get('requested'):
                    st['requested']=True
                    sky.ensure()
            else:st['requested']=False
        finally:root.after(10000,maintain)
    poll()
    if opening:root.after(300,lambda:start('launch'))
    else:root.deiconify()
    root.after(250,maintain)
    if e.running(): threading.Thread(target=e.ensure_health,daemon=True).start()
    root.mainloop()
if __name__=='__main__':
    if not run_bg():main()
