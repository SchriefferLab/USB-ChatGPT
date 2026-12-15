using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Management;
using System.IO;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Text;
using System.Windows.Forms;
using System.Linq;
using Microsoft.Win32;
using System.Text.RegularExpressions;
using System.Globalization;

namespace PhoneLinkApp
{
    sealed class Links
    {
        public List<Phone> Phones=new List<Phone>();
        public string Default="未识别", Info="";
        public bool Manual;
        public string Server="", Bypass="";
        public string Notice(string selected)
        {
            if(!Manual)return "Windows 手动代理已关。其他应用沿用各自的网络设置。";
            var match=Phones.FirstOrDefault(p=>(selected==""||p.Guid==selected) &&
                Server.Trim()==p.Gateway+":"+p.Port);
            if(match==null)return "系统手动代理已开，未匹配手机。请保留设置并核对代理地址。";
            if(Bypass!="localhost;127.*;172.28.*;172.29.*;*.local;<local>")
                return "系统也在用手机代理。例外列表与旧脚本不同，请勿重复运行旧版开启脚本。";
            return "系统也在用手机代理。其他应用可能走手机，启动器不会自动关闭它。";
        }
    }
    static class WindowsInfo
    {
        static readonly string powershell=Path.Combine(Environment.SystemDirectory,@"WindowsPowerShell\v1.0\powershell.exe");
        static string Id(string s)
        {
            Guid id;
            return Guid.TryParse(s,out id) ? id.ToString("D") : "";
        }
        public static string Store=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ChatGPT-USB","device.txt");
        public static void Save(string id,int port)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(Store));
            File.WriteAllLines(Store,new string[]{Id(id),port.ToString(CultureInfo.InvariantCulture)});
        }
        public static bool Load(out string guid,out int port)
        {
            guid=""; port=27890;
            if(!File.Exists(Store))return false;
            string[] data=File.ReadAllLines(Store);
            int n;
            if(data.Length<2 || Id(data[0])=="" || !int.TryParse(data[1],out n) || n<1 || n>65535)
                throw new IOException("设备记录无效，请重新选择手机。");
            guid=Id(data[0]); port=n; return true;
        }
        public static Links Detect(int port)
        {
            var links = new Links();
            using(var key=Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Internet Settings"))
                if(key!=null){
                    links.Manual=Convert.ToInt32(key.GetValue("ProxyEnable",0))!=0;
                    links.Server=Convert.ToString(key.GetValue("ProxyServer",""));
                    links.Bypass=Convert.ToString(key.GetValue("ProxyOverride",""));
                }
            var usb=new HashSet<string>();
            try { using(var q=new ManagementObjectSearcher("SELECT GUID, PNPDeviceID FROM Win32_NetworkAdapter WHERE NetEnabled=True"))
            using(var result=q.Get())
                foreach(ManagementObject item in result)
                {
                    string g=Id(Convert.ToString(item["GUID"]));
                    string device=Convert.ToString(item["PNPDeviceID"]);
                    if(g!="" && device.StartsWith("USB\\",StringComparison.OrdinalIgnoreCase)) usb.Add(g);
                }
            } catch(Exception ex) {
                if(!(ex is ManagementException || ex is UnauthorizedAccessException || ex is System.Runtime.InteropServices.COMException)) throw;
            }
            var names=new Dictionary<int,string>();
            foreach(var nic in NetworkInterface.GetAllNetworkInterfaces())
            {
                try
                {
                    if(nic.OperationalStatus!=OperationalStatus.Up || !nic.Supports(NetworkInterfaceComponent.IPv4)) continue;
                    var info=nic.GetIPProperties();
                    var v=info.GetIPv4Properties();
                    if(v==null)continue;
                    string id=Id(nic.Id);
                    names[v.Index]=nic.Name;
                    if(!usb.Contains(id) || !Regex.IsMatch(nic.Description,@"\b(Remote NDIS|RNDIS)\b",RegexOptions.IgnoreCase))continue;
                    var phones=new List<Phone>();
                    foreach(var g in info.GatewayAddresses)
                        foreach(var a in info.UnicastAddresses)
                        {
                            if(g.Address.AddressFamily!=AddressFamily.InterNetwork || a.Address.AddressFamily!=AddressFamily.InterNetwork)continue;
                            if(!Phone.IsPhoneSubnet(a.Address,g.Address,a.IPv4Mask))continue;
                            if(phones.Any(x=>x.Gateway.Equals(g.Address)))continue;
                            phones.Add(new Phone(v.Index,id,nic.Name+" · "+nic.Description,a.Address,g.Address,port));
                        }
                    if(phones.Count==1) links.Phones.Add(phones[0]);
                    if(phones.Count>1) links.Info="USB 网卡有多个网关，暂不连接。";
                }
                catch(NetworkInformationException){}
            }
            links.Default=RouteSummary(names);
            return links;
        }
        static string RouteSummary(Dictionary<int,string> names)
        {
            // This is a read-only summary of the active default routes, not a packet trace.
            try
            {
                var metrics=new Dictionary<string,int>();
                using(var q=new ManagementObjectSearcher(@"root\StandardCimv2","SELECT InterfaceIndex,AddressFamily,InterfaceMetric FROM MSFT_NetIPInterface"))
                using(var r=q.Get())
                    foreach(ManagementObject m in r)
                        metrics[m["InterfaceIndex"]+"/"+m["AddressFamily"]]=Convert.ToInt32(m["InterfaceMetric"]);
                long[] best={long.MaxValue,long.MaxValue};
                string[] n={"无","无"};
                using(var q=new ManagementObjectSearcher(@"root\StandardCimv2","SELECT InterfaceIndex,DestinationPrefix,RouteMetric FROM MSFT_NetRoute WHERE DestinationPrefix='0.0.0.0/0' OR DestinationPrefix='::/0'"))
                using(var r=q.Get())
                    foreach(ManagementObject m in r)
                    {
                        int f=Convert.ToString(m["DestinationPrefix"])=="::/0"?1:0;
                        int i=Convert.ToInt32(m["InterfaceIndex"]), im;
                        if(!metrics.TryGetValue(i+"/"+(f==0?"2":"23"),out im))continue;
                        long score=im+Convert.ToInt64(m["RouteMetric"]);
                        string name=names.ContainsKey(i)?names[i]:"#"+i;
                        if(score<best[f]){best[f]=score;n[f]=name;}
                        else if(score==best[f]&&n[f]!=name)n[f]="多条同优先级";
                    }
                return "IPv4   "+n[0]+"       IPv6   "+n[1];
            }
            catch{return "请在 Windows 网络设置中确认";}
        }
        public static bool Running()
        {
            int session=Process.GetCurrentProcess().SessionId;
            bool found=false;
            foreach(var p in Process.GetProcessesByName("ChatGPT"))
                using(p)try { if(p.SessionId==session)found=true; } catch {}
            return found;
        }
        public static string AppPath()
        {
            const string code="[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-AppxPackage -Name OpenAI.Codex | Sort-Object Version -Descending | Select-Object -First 1 -ExpandProperty InstallLocation";
            var info=new ProcessStartInfo(powershell,"-NoLogo -NoProfile -NonInteractive -Command \""+code+"\"");
            info.UseShellExecute=false; info.CreateNoWindow=true;
            info.RedirectStandardOutput=true; info.StandardOutputEncoding=Encoding.UTF8;
            using(var p=Process.Start(info))
            {
                if(!p.WaitForExit(15000))throw new IOException("读取安装位置超时，请重试。");
                var path=p.StandardOutput.ReadToEnd().Trim().TrimStart('\ufeff');
                if(p.ExitCode==0 && path.Length>0 && Path.IsPathRooted(path))
                {
                    var app=Path.Combine(path,@"app\ChatGPT.exe");
                    if(File.Exists(app))return app;
                }
            }
            throw new IOException("未找到商店版 OpenAI.Codex 的 app\\ChatGPT.exe，请检查是否已安装。");
        }
        public static ProcessStartInfo LaunchInfo(string app,string proxy)
        {
            var info=new ProcessStartInfo(app,"--proxy-server="+proxy+" --disable-quic --proxy-bypass-list=\"localhost;127.0.0.1;[::1]\"");
            info.UseShellExecute=false; info.WorkingDirectory=Path.GetDirectoryName(app);
            info.EnvironmentVariables["HTTP_PROXY"]=proxy;
            info.EnvironmentVariables["HTTPS_PROXY"]=proxy;
            info.EnvironmentVariables["ALL_PROXY"]=proxy;
            info.EnvironmentVariables["NO_PROXY"]="localhost,127.0.0.1,::1,[::1]";
            return info;
        }
        // Optional, explicit one-time action. Only an internally validated GUID enters the command.
        // Never run user-supplied paths, script files or values with elevation.
        public static void ChangeMetric(string id,bool reset)
        {
            string check=Id(id);
            if(check.Length!=36)throw new InvalidOperationException("USB 网卡无效。");
            string command="$ErrorActionPreference='Stop'; try { "+
                "$u=@(Get-CimInstance Win32_NetworkAdapter | Where-Object { $_.GUID -eq '{"+check+"}' -and $_.PNPDeviceID -like 'USB\\*' -and $_.NetEnabled }); "+
                "if ($u.Count -ne 1) {exit 11}; "+
                "$a=@(Get-NetIPInterface -InterfaceIndex $u[0].InterfaceIndex | Where-Object { $_.AddressFamily -in @('IPv4','IPv6') }); "+
                "if ($a.Count -eq 0) { exit 12 }; "+
                (reset ?
                "foreach ($i in $a) {if ($i.AutomaticMetric -eq 'Disabled' -and $i.InterfaceMetric -eq 5000) {Set-NetIPInterface -InterfaceIndex $i.InterfaceIndex -AddressFamily $i.AddressFamily -AutomaticMetric Enabled}}; " :
                "foreach ($i in $a) {if ($i.AutomaticMetric -ne 'Enabled' -and $i.InterfaceMetric -ne 5000) {exit 13}}; "+
                "foreach ($i in $a) {if ($i.AutomaticMetric -eq 'Enabled') {Set-NetIPInterface -InterfaceIndex $i.InterfaceIndex -AddressFamily $i.AddressFamily -InterfaceMetric 5000}}; ")+
                "exit 0 } catch {exit 14}";
            var info=new ProcessStartInfo(powershell,"-NoLogo -NoProfile -NonInteractive -Command \""+command+"\"");
            info.Verb="runas";info.UseShellExecute=true;info.WorkingDirectory=Environment.SystemDirectory;
            using(var p=Process.Start(info))
            {
                if(!p.WaitForExit(45000))throw new IOException("等待系统超时，请核对网络设置。");
                if(p.ExitCode==13)throw new IOException("这块网卡已有手动跃点数。为保留原配置，未进行修改。");
                if(p.ExitCode!=0)throw new IOException("请检查 USB 连接及系统权限。若部分生效，可点“恢复自动”。代码 "+p.ExitCode);
            }
        }
    }
}




