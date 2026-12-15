using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Security.Principal;
using System.Security.Cryptography;
using System.Management;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Windows.Forms;
using System.Runtime.InteropServices;

namespace PhoneLinkApp {
    static class Firewall {
        const string Group="USB-ChatGPT 1.4 (outbound isolation)";
        const string Prefix="USB-ChatGPT 14 / ";
        const string Mark="USB-ChatGPT local rule 8A7245C7-471F-4253-87BD-8C2260B2181D";
        const string External="0.0.0.0-126.255.255.255,128.0.0.0-255.255.255.255,::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff";
        static readonly StringComparer CI=StringComparer.OrdinalIgnoreCase;
        static dynamic New(string name){return Activator.CreateInstance(Type.GetTypeFromProgID(name,true));}
        static string Tag(string input){
            using(var sha=SHA256.Create())return BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(input.ToLowerInvariant()))).Replace("-","").Substring(0,20);
        }
        public sealed class Scope{
            public readonly string PathName,Name;
            public readonly string[] Adapters;
            public bool IsApp{get{return Adapters==null;}}
            public Scope(string path,string[] adapters){
                PathName=path;Adapters=adapters;
                Name=Prefix+Path.GetFileName(path)+" / "+Tag(path+"|"+(IsApp?"client":String.Join("|",adapters)));
            }
            public object Build(){
                dynamic r=New("HNetCfg.FWRule");
                r.Name=Name;r.Description=Mark;r.Grouping=Group;r.Direction=2;r.Action=0;r.Profiles=Int32.MaxValue;
                r.ApplicationName=PathName;
                if(IsApp)r.RemoteAddresses=External;
                else r.Interfaces=Adapters.Cast<object>().ToArray();
                r.Enabled=true;
                return r;
            }
            public void Validate(object obj){
                dynamic r=obj;
                if(obj==null || (string)r.Name!=Name || (string)r.Grouping!=Group || (string)r.Description!=Mark ||
                    !(bool)r.Enabled || (int)r.Direction!=2 || (int)r.Action!=0 || ((int)r.Profiles&7)!=7 ||
                    (int)r.Protocol!=256 || !CI.Equals(Environment.ExpandEnvironmentVariables((string)r.ApplicationName??""),PathName) ||
                    !String.IsNullOrEmpty((string)r.ServiceName) || !CI.Equals((string)r.InterfaceTypes,"All") ||
                    (string)r.LocalAddresses!="*")throw new IOException("请核对防火墙规则 "+Name);
                var raw=(object)r.Interfaces;
                string[] nics=raw==null?new string[0]:((IEnumerable)raw).Cast<object>().Select(x=>x.ToString()).ToArray();
                string remote=(string)r.RemoteAddresses;
                if(IsApp){
                    if(nics.Length!=0 || !SameAddresses(remote))throw new IOException("客户端范围异常 "+Name);
                }else if(remote!="*" || !new HashSet<string>(nics,CI).SetEquals(Adapters))throw new IOException("网卡范围与规则不匹配，请重新启用。");
            }
        }
        static string Normalize(string range){
            return String.Join("-",range.Split('-').Select(x=>IPAddress.Parse(x.Trim()).ToString()).ToArray());
        }
        internal static bool SameAddresses(string text){
            try{return new HashSet<string>(External.Split(',').Select(Normalize),CI).SetEquals(text.Split(',').Select(Normalize));}
            catch{return false;}
        }
        static bool Own(object obj){
            dynamic r=obj;
            return (string)r.Grouping==Group && (string)r.Description==Mark && ((string)r.Name).StartsWith(Prefix,StringComparison.Ordinal) && (int)r.Direction==2 && (int)r.Action==0;
        }
        static object Lookup(object rules,string name){
            try{return ((dynamic)rules).Item(name);}
            catch(FileNotFoundException){return null;}
            catch(COMException e){if(e.ErrorCode==unchecked((int)0x80070002))return null;throw;}
        }
        static string[] Paths(){
            string main=WindowsInfo.AppPath();
            var files=new List<string>{main};
            var root=Path.GetDirectoryName(main);
            foreach(string sub in new[]{@"Codex.exe",@"resources\codex.exe"}){
                string path=Path.Combine(root,sub);if(File.Exists(path))files.Add(path);
            }
            string bin=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),@"OpenAI\Codex\bin");
            if(Directory.Exists(bin)){
                if((File.GetAttributes(bin)&FileAttributes.ReparsePoint)!=0)throw new IOException("请检查 Codex 安装目录。");
                foreach(var d in new DirectoryInfo(bin).GetDirectories()){
                    if(!System.Text.RegularExpressions.Regex.IsMatch(d.Name,@"\A[a-f0-9A-F]{8,64}\z") || (d.Attributes&FileAttributes.ReparsePoint)!=0)continue;
                    var f=new FileInfo(Path.Combine(d.FullName,"codex.exe"));
                    if(f.Exists && (f.Attributes&FileAttributes.ReparsePoint)==0)files.Add(f.FullName);
                }
            }
            int session=Process.GetCurrentProcess().SessionId;
            foreach(string name in new[]{"ChatGPT","codex"})
                foreach(var proc in Process.GetProcessesByName(name)){
                    using(proc)try{
                        if(proc.SessionId==session && !files.Contains(Guard.Image(proc.Id),CI) && !proc.HasExited)
                            throw new IOException("发现规则未覆盖的 "+name+"，请退出旧版后重试。");
                    }catch(InvalidOperationException){if(!proc.HasExited)throw;}
                }
            return files.ToArray();
        }
        static string[] OtherAdapters(Phone p){
            var names=new HashSet<string>(CI);
            bool confirmed=false;
            using(var q=new ManagementObjectSearcher("SELECT NetConnectionID,GUID,PNPDeviceID,InterfaceIndex FROM Win32_NetworkAdapter WHERE NetConnectionID IS NOT NULL"))
            using(var data=q.Get())
                foreach(ManagementObject a in data){
                    Guid id;
                    if(!Guid.TryParse(Convert.ToString(a["GUID"]),out id))continue;
                    if(CI.Equals(id.ToString("D"),p.Guid)){
                        confirmed=Convert.ToInt32(a["InterfaceIndex"])==p.IfIndex &&
                                  Convert.ToString(a["PNPDeviceID"]).StartsWith("USB\\",StringComparison.OrdinalIgnoreCase);
                    }else{
                        string n=Convert.ToString(a["NetConnectionID"]);
                        if(n.Length>0)names.Add(n);
                    }
                }
            if(!confirmed || names.Count==0 || !Guard.Current(p))throw new IOException("请核对已选的 USB 手机和其他网卡。");
            using(var q=new ManagementObjectSearcher(@"root\StandardCimv2","SELECT Forwarding,WeakHostSend,WeakHostReceive FROM MSFT_NetIPInterface WHERE InterfaceIndex="+p.IfIndex))
            using(var data=q.Get()){
                if(data.Count==0)throw new IOException("找不到接口状态。");
                foreach(ManagementObject a in data)
                    foreach(string n in new[]{"Forwarding","WeakHostSend","WeakHostReceive"})
                        if(Convert.ToInt32(a[n])!=0)throw new IOException("USB 接口转发或弱主机已开启，无法确认隔离。");
            }
            return names.OrderBy(x=>x,CI).ToArray();
        }
        static void Enabled(object policy){
            dynamic p=policy;
            foreach(int profile in new[]{1,2,4})if(!(bool)p.FirewallEnabled[profile])throw new IOException("请先确认三个 Windows 防火墙配置文件均已开启。");
            if((int)p.LocalPolicyModifyState!=0)throw new IOException("本地防火墙规则受策略限制。");
        }
        public static Phone Saved(){
            string id;int port;
            if(!WindowsInfo.Load(out id,out port))throw new IOException("请先在启动器选择手机。");
            var links=WindowsInfo.Detect(port);
            if(links.Manual)throw new IOException("系统手动代理仍已开启，请先核对设置。");
            var p=links.Phones.SingleOrDefault(x=>CI.Equals(x.Guid,id));
            if(p==null)throw new IOException("请先接入保存的 USB 手机。");
            return p;
        }
        static void RemoveOwn(object collection,string name){
            dynamic rules=collection;
            object r=Lookup(collection,name);
            if(r==null)return;
            if(!Own(r))throw new IOException("同名规则归属不符。");
            rules.Remove(name);
            if(Lookup(collection,name)!=null)throw new IOException("移除未完成 "+name);
        }
        public static void Remove(){
            RequireAdmin();
            dynamic policy=New("HNetCfg.FwPolicy2");
            object rules=policy.Rules;
            var names=new List<string>();
            foreach(object r in (IEnumerable)rules)if(Own(r))names.Add((string)((dynamic)r).Name);
            foreach(var n in names)RemoveOwn(rules,n);
        }
        static void RequireAdmin(){
            if(!new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator))throw new IOException("需要管理员授权。");
        }
        public static string Read(string mode,Phone p){
            if(mode!="Install" && mode!="Preview" && mode!="Audit")throw new ArgumentException();
            if(mode=="Install")RequireAdmin();
            dynamic policy=New("HNetCfg.FwPolicy2");
            Enabled((object)policy);
            var paths=Paths();
            var nics=OtherAdapters(p);
            var plan=paths.Select(x=>new Scope(x,null)).ToList();
            plan.Add(new Scope(Application.ExecutablePath,nics));
            object rules=policy.Rules;
            var created=new List<string>();
            try{
                foreach(var item in plan){
                    object rule=Lookup(rules,item.Name);
                    if(mode=="Preview"){
                        item.Validate(item.Build());
                        continue;
                    }
                    if(rule==null){
                        if(mode!="Install")throw new IOException("缺少当前版本或网卡的规则，请点“启用隔离”。");
                        object fresh=item.Build();item.Validate(fresh);
                        ((dynamic)rules).Add((dynamic)fresh);created.Add(item.Name);
                        rule=Lookup(rules,item.Name);
                    }
                    item.Validate(rule);
                }
                Enabled((object)policy);
                var report=new StringBuilder();
                foreach(var s in paths)report.AppendLine("APP|"+s);
                report.AppendLine("USB|"+p.Guid+"|"+p.IfIndex);
                report.AppendLine("RELAY|"+Application.ExecutablePath);
                foreach(var n in nics)report.AppendLine("NIC|"+n);
                return report.Append(mode).ToString();
            }catch(Exception ex){
                bool fail=false;
                foreach(var name in created)try{RemoveOwn(rules,name);}catch{fail=true;}
                if(fail)throw new IOException("部分规则未回滚，请检查或撤销隔离。"+ex.Message);
                throw;
            }
        }
    }
}
