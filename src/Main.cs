using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace PhoneLinkApp
{
    static class MainClass
    {
        [STAThread] static int Main(string[] args)
        {
            if(args.Contains("/preview") || args.Contains("/audit")){
                try{
                    var result=Firewall.Read(args.Contains("/preview")?"Preview":"Audit",Firewall.Saved());
                    Console.WriteLine(result);return 0;
                }catch(Exception ex){Console.WriteLine(ex.ToString());return 1;}
            }
            if(args.Contains("/admin-install") || args.Contains("/admin-remove")){
                try{
                    if(args.Contains("/admin-remove"))Firewall.Remove();
                    else Firewall.Read("Install",Firewall.Saved());
                    return 0;
                }catch(Exception ex){MessageBox.Show(ex.Message,"隔离操作未完成",MessageBoxButtons.OK,MessageBoxIcon.Warning);return 1;}
            }
            if(args.Contains("/report")){
                try{
                    string scope=Firewall.Read("Preview",Firewall.Saved());
                    string state;
                    try{Firewall.Read("Audit",Firewall.Saved());state="已核对本地规则。未验证实际流量和手机上游。";}
                    catch(Exception err){state="未通过检查："+err.Message;}
                    MessageBox.Show(state+"\n\n"+scope.Replace("APP|","程序   ").Replace("RELAY|","启动器   ").Replace("NIC|","限制启动器的网卡   ").Replace("USB|","USB   ").Replace("Preview","")+
                        "\n回环以外的直连将对列出的程序受限。系统 DNS、浏览器和其他程序不在范围内。","隔离范围 · 只读");
                    return 0;
                }catch(Exception ex){MessageBox.Show(ex.Message,"未能核对范围");return 1;}
            }
            if(args.Contains("/remove")){
                if(MessageBox.Show("仅撤销本工具创建的防火墙阻止规则。之后相关程序可直接联网。建议先退出 ChatGPT 和启动器。继续吗？","撤销隔离",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return 2;
                try{
                    if(!Guard.Configure(true))return 1;
                    MessageBox.Show("已核对并撤销本工具的隔离规则。","USB 启动器");return 0;
                }catch(Exception e){MessageBox.Show(e.Message,"未完成");return 1;}
            }

            if(args.Contains("/ownercheck")){try{Tests.CheckOwner();Console.WriteLine("TCP owner checks passed");return 0;}catch(Exception ex){Console.WriteLine(ex.GetType().Name+" "+ex.Message);return 5;}}
            if(args.Contains("/verify")){Tests.Run().GetAwaiter().GetResult();Console.WriteLine("Checks: "+Tests.Checks);return 0;}
            if(args.Contains("/probe")){
                using(var log=new StreamWriter(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"Probe.log"),false,System.Text.Encoding.UTF8)){
                    try{
                        var phone=Firewall.Saved();
                        log.WriteLine("USB: "+phone.Label);
                        Guard.Audit(phone,true);
                        using(var relay=new Relay(true)){
                            relay.Start();relay.Switch(phone);
                            using(var client=new TcpClient()){
                                client.Connect(IPAddress.Loopback,new Uri(relay.Url).Port);
                                var stream=client.GetStream();
                                Relay.Limit(Relay.ConnectTo(stream,"chatgpt.com:443"),16000).GetAwaiter().GetResult();
                                using(var ssl=new System.Net.Security.SslStream(stream,false)){
                                    Relay.Limit(ssl.AuthenticateAsClientAsync("chatgpt.com",null,System.Security.Authentication.SslProtocols.Tls12,false),12000).GetAwaiter().GetResult();
                                    log.WriteLine("PASS loopback -> USB "+phone.Source+" -> "+phone.Gateway+":"+phone.Port+" -> chatgpt.com "+ssl.SslProtocol);
                                }
                            }
                        }
                        return 0;
                    }catch(Exception ex){log.WriteLine(ex.GetBaseException().Message);return 1;}
                }
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            try
            {
                if(args.Contains("/test"))
                {
                    Tests.Run().GetAwaiter().GetResult();
                    Tests.CheckOwner();
                    MessageBox.Show("已通过本地自检。未访问互联网，也未更改网络设置。","USB · ChatGPT");
                    return 0;
                }
                bool first;
                using(var mutex=new Mutex(true,@"Local\ChatGPTUsbLink_105",out first))
                {
                    if(!first){PanelWindow.RequestWindow();return 0;}
                    using(var form=new PanelWindow()) Application.Run(form);
                }
                return 0;
            }
            catch(Exception e){MessageBox.Show(e.GetBaseException().Message,"USB · ChatGPT",MessageBoxButtons.OK,MessageBoxIcon.Error);return 1;}
        }
    }
    sealed class PanelWindow:Form
    {
        readonly Color ink=Color.FromArgb(27,44,59), muted=Color.FromArgb(77,97,110),
            teal=Color.FromArgb(0,106,94), pale=Color.FromArgb(230,242,240), amber=Color.FromArgb(151,81,10);
        readonly ComboBox list=new ComboBox();
        readonly NumericUpDown port=new NumericUpDown();
        readonly Relay relay=new Relay();
        readonly System.Windows.Forms.Timer timer=new System.Windows.Forms.Timer();
        Label phase,note,net,sys,total;
        Button primary,prefer,undo,edit;
        string selected="", seen="", launchError="";
        int selectedPort=27890, lastFailures;
        bool busy,closing,launched,waiting=true,editing,adjusting;
        DateTime nextProbe=DateTime.MinValue,lastLaunch=DateTime.MinValue;
        Phone lastPhone;
        readonly NotifyIcon tray = new NotifyIcon();
        readonly ContextMenuStrip trayMenu = new ContextMenuStrip();
        readonly System.Windows.Forms.Timer uiTimer = new System.Windows.Forms.Timer();
        EventWaitHandle showRequest;
        System.Drawing.Icon trayImage,windowImage;
        Stream iconStream;
        bool trayReady, pendingHide, quitRequested, inTray;
        const string ShowEvent = @"Local\ChatGPTUsbLink_Show_13";
        public static void RequestWindow()
        {
            try { using(var ev=EventWaitHandle.OpenExisting(ShowEvent)){ev.Set();} }
            catch {MessageBox.Show("启动器已运行，请在任务栏或右下角通知区域打开。","USB · ChatGPT");}
        }
        void SetupTray()
        {
            try
            {
                showRequest=new EventWaitHandle(false,EventResetMode.AutoReset,ShowEvent);
                iconStream=typeof(PanelWindow).Assembly.GetManifestResourceStream("Launcher.Tray.ico");
                trayImage=new System.Drawing.Icon(iconStream,SystemInformation.SmallIconSize);
                iconStream.Position=0;
                windowImage=new System.Drawing.Icon(iconStream,SystemInformation.IconSize);
                Icon=windowImage;
                tray.Icon=trayImage;
                tray.Text="USB 启动器 · 双击打开";
                trayMenu.Items.Add("打开启动器",null,delegate{OpenPanel();});
                trayMenu.Items.Add(new ToolStripSeparator());
                trayMenu.Items.Add("退出启动器",null,delegate{quitRequested=true;Close();});
                trayMenu.Items[0].Font=new Font(trayMenu.Font,FontStyle.Bold);
                tray.ContextMenuStrip=trayMenu;
                tray.MouseDoubleClick+=delegate(object s,MouseEventArgs e){if(e.Button==MouseButtons.Left)OpenPanel();};
                trayReady=true;
                uiTimer.Interval=400;
                uiTimer.Tick+=delegate{
                    if(closing)return;
                    if(showRequest.WaitOne(0)){OpenPanel();return;}
                    if(pendingHide && launched && !editing && !adjusting && WindowsInfo.Running()) ClientStarted();
                };
                uiTimer.Start();
            }
            catch {trayReady=false;try{Icon=System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath);}catch{}}
        }
        void ClientStarted()
        {
            if(!pendingHide)return;
            pendingHide=false;
            SendToTray();
        }
        bool SendToTray()
        {
            if(!trayReady || closing || IsDisposed)return false;
            if(inTray)return true;
            try{tray.Visible=true;}catch{return false;}
            inTray=true;
            Hide();
            ShowInTaskbar=false;
            return true;
        }
        void OpenPanel()
        {
            if(closing || IsDisposed)return;
            pendingHide=false;
            inTray=false;
            ShowInTaskbar=true;
            WindowState=FormWindowState.Normal;
            Show();
            Activate();
            tray.Visible=false;
        }
        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            if(trayReady && WindowState==FormWindowState.Minimized && !closing && !inTray)
                SendToTray();
        }
        protected override void Dispose(bool disposing)
        {
            if(disposing && !IsDisposed){
                uiTimer.Dispose();
                timer.Dispose();
                tray.Visible=false;
                tray.Dispose();
                trayMenu.Dispose();
                if(showRequest!=null)showRequest.Dispose();
                if(trayImage!=null)trayImage.Dispose();
                if(windowImage!=null)windowImage.Dispose();
                if(iconStream!=null)iconStream.Dispose();
            }
            base.Dispose(disposing);
        }

        Button enableGuard,removeGuard;
        Label guardState;
        bool guardOK;
        void GuardStatus(bool ok,string message)
        {
            guardOK=ok;
            guardState.ForeColor=ok?teal:amber;
            guardState.Text=message;
            enableGuard.Enabled=!ok && !editing && lastPhone!=null && !busy && !adjusting;
        }
        async void ManageGuard(bool remove)
        {
            if(busy || adjusting || closing || (!remove && (editing || lastPhone==null)))return;
            if(remove && WindowsInfo.Running()){
                MessageBox.Show(this,"请先退出 ChatGPT。撤销后，相关程序将可直接联网。","撤销隔离");
                return;
            }
            adjusting=true;
            enableGuard.Enabled=removeGuard.Enabled=false;
            bool proceed=false;
            try{
                string text=remove?"仅移除本工具添加的出站阻止规则。相关程序将可直接联网。撤销后启动器会停在检查界面。\n\n确定撤销吗？":
                    "为本机安装的 ChatGPT.exe、Codex.exe 和已识别的 Codex 运行程序添加持久出站阻止规则，只保留本机回环。限制启动器通过已识别的其他网卡联网。\n\n单独启动这些程序时也会受限。系统 DNS、外部程序及手机 VPN 状态不在规则范围内。不会修改系统代理或路由。\n\n是否启用并请求 Windows 管理员权限？";
                if(!Ask(text))return;
                proceed=true;
                relay.Switch(null);Guard.Reset();
                GuardStatus(false,"正在等待 Windows 授权");
                bool success=await Task.Run(()=>Guard.Configure(remove));
                if(closing)return;
                if(!success)throw new IOException("请核对授权和防火墙设置。");
                if(remove){
                    waiting=false;launched=false;pendingHide=false;
                    GuardStatus(false,"已撤销 · 转发已暂停");
                    MessageBox.Show(this,"已撤销本工具创建的规则。","USB 启动器");
                }else{
                    waiting=true;launchError="";nextProbe=DateTime.MinValue;
                    GuardStatus(false,"正在复核规则");
                }
            }
            catch(Exception e){if(!closing)MessageBox.Show(this,e.GetBaseException().Message,"操作未完成");}
            finally{adjusting=false;if(!closing){removeGuard.Enabled=true;if(proceed)Guard.Reset();RefreshStatus();}}
        }
        public PanelWindow()
        {
            Text="ChatGPT  /  USB 启动器"; SetupTray(); StartPosition=FormStartPosition.CenterScreen;
            Font=new Font("Microsoft YaHei UI",10F);
            AutoScaleDimensions=new SizeF(96,96);AutoScaleMode=AutoScaleMode.Dpi;
            ClientSize=new Size(672,606); BackColor=Color.White;
            FormBorderStyle=FormBorderStyle.FixedSingle; MaximizeBox=false;
            var header=new Panel {Left=0,Top=0,Width=672,Height=114,BackColor=ink};
            Controls.Add(header);
            LabelAt(header,26,12,400,24,"CHATGPT    /    USB LINK",9,true,Color.FromArgb(150,219,204));
            LabelAt(header,440,12,202,24,"WINDOWS   ·   1.4",9,true,Color.FromArgb(150,219,204)).TextAlign=ContentAlignment.MiddleRight;
            phase=LabelAt(header,24,37,620,38,"正在检查 USB 连接",17,true,Color.White);
            note=LabelAt(header,26,78,620,28,"ChatGPT 启动后会自动收至右下角通知区域。",9.5F,false,Color.FromArgb(222,233,238));
            LabelAt(this,26,127,480,24,"手机共享网卡",10,true,ink);
            LabelAt(this,525,127,126,24,"HTTP 端口",10,true,ink);
            list.SetBounds(27,157,478,32);list.DropDownStyle=ComboBoxStyle.DropDownList;list.DropDownWidth=770;
            Controls.Add(list);
            port.SetBounds(527,157,116,32);port.Minimum=1;port.Maximum=65535;port.Value=27890;Controls.Add(port);
            primary=Btn(27,204,210,"确认手机并启动",true,PrimaryClick);
            edit=Btn(250,204,128,"更换设备",false,EditClick);
            LabelAt(this,26,260,620,23,"其他应用的网络",10,true,ink);
            net=LabelAt(this,26,286,620,26,"默认路由    正在读取",9.5F,false,muted);
            sys=LabelAt(this,26,313,620,26,"正在检查 Windows 手动代理",9.5F,false,muted);
            Btn(27,350,180,"打开系统代理设置",false,delegate {
                try{Process.Start(new ProcessStartInfo("ms-settings:network-proxy"){UseShellExecute=true});}
                catch{MessageBox.Show("请打开 Windows 设置 → 网络和 Internet → 代理。");}
            });
            prefer=Btn(220,350,147,"降低 USB 优先级",false,delegate{Metric(false);});
            undo=Btn(380,350,128,"恢复自动",false,delegate{Metric(true);});
            enableGuard=Btn(27,407,113,"启用隔离",true,delegate{ManageGuard(false);});
            removeGuard=Btn(150,407,113,"撤销隔离",false,delegate{ManageGuard(true);});
            Btn(273,407,110,"查看范围",false,delegate{
                try{using(var proc=Process.Start(new ProcessStartInfo(Application.ExecutablePath,"/report"){UseShellExecute=false})){}}
                catch(Exception err){MessageBox.Show(err.Message);}
            });
            guardState=LabelAt(this,394,410,251,32,"正在核对防火墙规则",9.5F,true,amber);
            enableGuard.Enabled=false;
            var foot=new Panel {Left=0,Top=473,Width=672,Height=133,BackColor=Color.FromArgb(243,247,248)};
            Controls.Add(foot);
            total=LabelAt(foot,26,12,620,27,"本机转发待命",9.5F,true,ink);
            LabelAt(foot,26,44,620,25,"仅核对列出的程序和接口。系统 DNS、外部工具和手机 VPN 状态不在保护范围。",9.5F,false,muted);
            LabelAt(foot,26,71,620,25,"断线后会自动重试。已中断的任务可能需要重新发送。",9.5F,false,muted);
            LabelAt(foot,26,98,620,25,"阻止规则退出后仍保留。客户端或网卡变更时，请重新核对并启用。",9.5F,false,muted);
            Shown+=ShownFirst;
            timer.Interval=4500; timer.Tick+=delegate{RefreshStatus();};
            FormClosing+=OnExit;
            SwitchEditor(true); primary.Enabled=false;
        }
        Label LabelAt(Control parent,int x,int y,int w,int h,string text,float size,bool bold,Color color)
        {
            var label=new Label {Text=text,Font=new Font("Microsoft YaHei UI",size,bold?FontStyle.Bold:FontStyle.Regular),
                ForeColor=color,AutoSize=false,TextAlign=ContentAlignment.MiddleLeft,AutoEllipsis=true};
            label.SetBounds(x,y,w,h);parent.Controls.Add(label);return label;
        }
        Button Btn(int x,int y,int width,string caption,bool main,EventHandler action)
        {
            var b=new Button {Text=caption,FlatStyle=FlatStyle.Flat,BackColor=main?teal:pale,ForeColor=main?Color.White:teal,
                Font=new Font("Microsoft YaHei UI",9.5F,FontStyle.Bold),Cursor=Cursors.Hand};
            b.FlatAppearance.BorderSize=0; b.SetBounds(x,y,width,40);b.Click+=action;Controls.Add(b);return b;
        }
        void ShownFirst(object sender,EventArgs args)
        {
            try
            {
                relay.Start();
                try {WindowsInfo.Load(out selected,out selectedPort);}
                catch(Exception e){MessageBox.Show(e.Message,"读取设备记录");selected="";selectedPort=27890;}
                port.Value=selectedPort;
                SwitchEditor(selected=="");timer.Start();RefreshStatus();
            }
            catch(Exception e){MessageBox.Show("启动本机转发失败。"+e.Message);Close();}
        }
        void SwitchEditor(bool value)
        {
            editing=value; list.Enabled=value;port.Enabled=value;
            edit.Enabled=!value; prefer.Enabled=undo.Enabled=!value && lastPhone!=null;
            primary.Text=value?"确认手机并启动":"立即重试";
        }
        void Status(string title,string text)
        {
            phase.Text=title;note.Text=text;
            if(trayReady)tray.Text="USB 启动器 · "+title.Substring(0,Math.Min(title.Length,45));
            total.Text="已建立 "+relay.Served+" 次连接      暂停或失败 "+relay.Failures+" 次      拒绝 "+relay.Denied+" 次"+
                (relay.Denied>0 && relay.LastDenied.Length>0?"    "+relay.LastDenied:"");
        }
        void ShowList(Links links)
        {
            var before=list.SelectedItem as Phone;
            var id=editing?(before==null?"":before.Guid):selected;
            string key=String.Join(";",links.Phones.Select(p=>p.Key))+"|"+editing;
            if(seen==key)return;
            seen=key;
            list.BeginUpdate();list.Items.Clear();
            foreach(var p in links.Phones)list.Items.Add(p);
            var match=links.Phones.FirstOrDefault(p=>p.Guid==id);
            if(match!=null)list.SelectedItem=match;
            else if(editing&&links.Phones.Count==1)list.SelectedIndex=0;
            list.EndUpdate();
        }
        void PrimaryClick(object sender,EventArgs e)
        {
            if(busy || adjusting)return;
            if(editing)
            {
                var chosen=list.SelectedItem as Phone;
                if(chosen==null){MessageBox.Show("请先选择手机的 USB 网卡。");return;}
                try {WindowsInfo.Save(chosen.Guid,(int)port.Value);}
                catch(Exception ex){MessageBox.Show(ex.Message);return;}
                selected=chosen.Guid;selectedPort=(int)port.Value;
                SwitchEditor(false);
            }
            Guard.Reset();launchError=""; waiting=true; nextProbe=DateTime.MinValue; RefreshStatus();
        }
        void EditClick(object sender,EventArgs e)
        {
            if(busy||adjusting)return;
            if(launched && !Ask("重新选择将暂停此窗口的转发，可能中断请求。是否继续？"))return;
            pendingHide=false;relay.Switch(null);seen="";SwitchEditor(true);RefreshStatus();
        }
        bool Ask(string text)
        {
            return MessageBox.Show(this,text,"USB · ChatGPT",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)==DialogResult.Yes;
        }
        async void Metric(bool reset)
        {
            if(lastPhone==null || editing || adjusting)return;
            var p=lastPhone;
            adjusting=true;
            try
            {
                string text=reset?"将这块 USB 网卡中跃点数为 5000 的接口恢复为自动。":
                    "将这块 USB 网卡的 IPv4 和 IPv6 跃点数设为 5000，让其他可用默认路由优先。已有其他手动值时会停止。";
                if(!Ask(p.Label+"\n\n"+text+"\n此项会保留到再次修改。仅在自己的电脑上操作。是否继续并请求管理员权限？"))return;
                await Task.Run(()=>WindowsInfo.ChangeMetric(p.Guid,reset));
                MessageBox.Show("操作已完成。请核对窗口中两个协议的默认路由。","网卡优先级");
            }
            catch(Win32Exception ex){if(ex.NativeErrorCode!=1223)MessageBox.Show(ex.Message);}
            catch(Exception ex){MessageBox.Show(ex.Message,"网卡优先级");}
            finally{adjusting=false;if(!closing)RefreshStatus();}
        }
        async void RefreshStatus()
        {
            if(busy||closing||adjusting)return;
            busy=true;
            primary.Enabled=edit.Enabled=removeGuard.Enabled=enableGuard.Enabled=false;
            try
            {
                int checkPort=editing?(int)port.Value:selectedPort;
                Links links=await Task.Run(()=>WindowsInfo.Detect(checkPort));
                if(closing)return;
                net.Text="默认路由    "+links.Default;
                sys.ForeColor=links.Manual?amber:teal;
                sys.Text=links.Notice(editing?"":selected);
                ShowList(links);
                lastPhone=editing?null:links.Phones.FirstOrDefault(p=>p.Guid==selected);
                prefer.Enabled=undo.Enabled=lastPhone!=null;
                if(editing)
                {
                    GuardStatus(false,"请先确认手机");
                    if(links.Phones.Count==0) Status("等待手机 USB 共享",links.Info==""?"接好数据线，开启手机的 USB 网络共享和 HTTP 代理。":links.Info);
                    else Status("确认手机网卡和代理端口","请选择手机共享网卡，勿选 USB 有线网卡。首次确认后会记住选择。");
                    return;
                }
                var phone=lastPhone;
                if(phone==null)
                {
                    relay.Switch(null);nextProbe=DateTime.MinValue;
                    Guard.Reset();GuardStatus(false,"USB 已断开 · 转发暂停");
                    Status("等待已选手机重新连接",links.Info==""?"请检查 USB 共享。若更换了 USB 端口或设备，请点“更换设备”。":links.Info);
                    return;
                }
                if(links.Manual){
                    Guard.Reset();relay.Switch(null);GuardStatus(false,"系统手动代理仍在使用");
                    Status("已暂停转发","请先核对 Windows 手动代理，避免其他应用跟随系统代理。");return;
                }
                try{
                    if(!guardOK)Status("核对程序与隔离规则","首次使用需点击下方的启用隔离。未通过检查前不会启动客户端。");
                    if(phone.Key!=activeKey)relay.Switch(null);
                    await Task.Run(()=>Guard.Audit(phone,false));
                    if(closing)return;
                    GuardStatus(true,"已核对出站阻止规则");
                }catch(Exception ex){
                    if(closing)return;
                    bool warn=guardOK;
                    pendingHide=false;
                    relay.Switch(null);GuardStatus(false,"隔离未通过 · 转发暂停");
                    Status("请核对隔离规则",ex.GetBaseException().Message);
                    if(warn && inTray)OpenPanel();
                    return;
                }
                if(!relay.HasTarget || phone.Key!=activeKey || relay.Failures!=lastFailures || DateTime.UtcNow>=nextProbe)
                {
                    if(phone.Key!=activeKey)relay.Switch(null);
                    if(!relay.HasTarget)Status("正在检查手机代理","通过 USB 检查代理和 chatgpt.com 的 TLS 连接。");
                    lastFailures=relay.Failures;
                    try
                    {
                        await phone.Check();
                        if(closing)return;
                        relay.Switch(phone);activeKey=phone.Key;
                        nextProbe=DateTime.UtcNow.AddSeconds(60);
                    }
                    catch(Exception e)
                    {
                        relay.Switch(null);nextProbe=DateTime.MinValue;
                        Status("转发已暂停，正在自动重试",Reason(e));
                        return;
                    }
                }
                bool running=WindowsInfo.Running();
                if(launched && running)
                {
                    if(!adjusting)ClientStarted(); waiting=false;
                    Status("USB 代理可用 · 客户端运行中",relay.Served==0?"等待 ChatGPT 发出请求。请进入工作模式，确认能正常对话。":"最小化可收回通知区域，双击托盘图标重新打开。");
                    return;
                }
                if(running)
                {
                    Status("请先退出原有的 ChatGPT","请从系统托盘完全退出。检测到原客户端关闭后，将自动重新启动。");
                    return;
                }
                if(launched && (DateTime.UtcNow-lastLaunch).TotalSeconds<10)
                { Status("正在启动 ChatGPT","正在等待客户端进入运行状态。");return;}
                launched=false;pendingHide=false;
                if(!waiting)
                {
                    Status(launchError==""?"客户端已退出":"未能启动客户端",launchError==""?"点击“启动 ChatGPT”再次打开。":launchError);return;
                }
                waiting=false;launchError="";
                Status("正在启动 ChatGPT","正在查找当前版本并应用专用代理。");
                try
                {
                    await Task.Run(()=>Guard.Audit(phone,true));
                    string exe=Guard.MainPath;
                    Guard.Require(phone);
                    if(closing)return;
                    if(WindowsInfo.Running()){waiting=true;return;}
                    using(Process proc=Process.Start(WindowsInfo.LaunchInfo(exe,relay.Url))){}
                    launched=true;pendingHide=true;lastLaunch=DateTime.UtcNow;
                }
                catch(Exception e)
                {
                    relay.Switch(null);GuardStatus(false,"启动未完成 · 请重试");
                    launchError=e.GetBaseException().Message;
                    Status("未能启动客户端",launchError);
                }
            }
            catch(Exception e)
            {
                if(closing)return;
                Guard.Reset();GuardStatus(false,"无法核对 · 已暂停");relay.Switch(null); Status("连接检查未完成",e.GetBaseException().Message);
            }
            finally
            {
                busy=false;
                if(!closing)
                {
                    primary.Text=editing?"确认手机并启动":(!waiting&&!launched?"启动 ChatGPT":"立即重试");
                    primary.Enabled=!editing||list.Items.Count>0;edit.Enabled=!editing;
                    enableGuard.Enabled=!guardOK && !editing && lastPhone!=null;
                    removeGuard.Enabled=true;
                }
            }
        }
        string activeKey="";
        string Reason(Exception error)
        {
            var e=error.GetBaseException();
            if(e is SocketException)return "请确认手机代理在 USB 共享地址及指定端口监听。错误 "+((SocketException)e).ErrorCode;
            if(e is System.Security.Authentication.AuthenticationException)return "TLS 验证失败，请核对电脑时间及手机网络。";
            if(e is TimeoutException)return "连接超时。请检查手机移动数据、代理服务和 USB 共享。";
            return e.Message;
        }
        void OnExit(object s,FormClosingEventArgs e)
        {
            if(adjusting && e.CloseReason==CloseReason.UserClosing){quitRequested=false;e.Cancel=true;return;}
            if(!quitRequested && launched && e.CloseReason==CloseReason.UserClosing && WindowsInfo.Running() && SendToTray()){e.Cancel=true;return;}
            quitRequested=false;
            if(launched && e.CloseReason==CloseReason.UserClosing && WindowsInfo.Running() &&
                !Ask("ChatGPT 正在运行，退出启动器将停止转发。\n\n现在关闭启动器吗？"))
            {e.Cancel=true;return;}
            closing=true; uiTimer.Stop();tray.Visible=false;timer.Stop();relay.Dispose();
        }
    }
}






