using System;
using System.IO;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Diagnostics;
using System.Linq;
using System.Collections.Generic;
using System.Text;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using System.Security.Cryptography;

namespace PhoneLinkApp
{
    static class Guard
    {
        static readonly int Session=Process.GetCurrentProcess().SessionId;
        static readonly int Self=Process.GetCurrentProcess().Id;
        static readonly object sync=new object();
        static HashSet<string> trusted;
        static string key="";
        static readonly Stopwatch clock=Stopwatch.StartNew();
        static long since=-90000;
        static string lastError="";
        public static string MainPath{get;private set;}
        public static void Reset(){
            lock(sync){trusted=null;key="";since=-90000;lastError="";MainPath=null;}
        }
        public static bool Configure(bool remove){
            var start=new ProcessStartInfo(Application.ExecutablePath,remove?"/admin-remove":"/admin-install"){
                WorkingDirectory=Environment.SystemDirectory,UseShellExecute=true,Verb="runas"};
            using(var p=Process.Start(start)){
                p.WaitForExit(); Reset();return p.ExitCode==0;
            }
        }
        public static string Image(int pid){
            IntPtr h=OpenProcess(0x1000,false,pid);
            if(h==IntPtr.Zero)return "";
            try{int n=32768;var path=new StringBuilder(n);return QueryFullProcessImageName(h,0,path,ref n)?path.ToString():"";}
            finally{CloseHandle(h);}
        }
        internal static string[] Parse(string report,Phone p,string exe){
            var rows=report.Split(new[]{'\n','\r'},StringSplitOptions.RemoveEmptyEntries);
            string id="USB|"+p.Guid+"|"+p.IfIndex;
            if(rows.LastOrDefault()!="Audit" || !rows.Contains(id,StringComparer.OrdinalIgnoreCase) ||
                !rows.Contains("RELAY|"+exe,StringComparer.OrdinalIgnoreCase) ||
                !rows.Any(s=>s.StartsWith("NIC|")))throw new IOException("隔离报告与手机或启动器不符。");
            var apps=rows.Where(s=>s.StartsWith("APP|")).Select(s=>s.Substring(4)).ToArray();
            if(apps.Length==0 || Path.GetFileName(apps[0])!="ChatGPT.exe" || apps.Any(s=>!Path.IsPathRooted(s) ||
              !(Path.GetFileName(s).Equals("ChatGPT.exe",StringComparison.OrdinalIgnoreCase)||Path.GetFileName(s).Equals("codex.exe",StringComparison.OrdinalIgnoreCase))))
                throw new IOException("受保护程序列表异常。");
            return apps;
        }
        public static void Audit(Phone p,bool force){
            lock(sync){
                if(!force && key==p.Key && clock.ElapsedMilliseconds-since<(trusted==null?15000:45000)){
                    if(trusted==null)throw new IOException(lastError);
                    return;
                }
            }
            try{
                var apps=Parse(Firewall.Read("Audit",p),p,Application.ExecutablePath);
                if(!Current(p))throw new IOException("USB 接口已变化，请重新检查。");
                lock(sync){key=p.Key;since=clock.ElapsedMilliseconds;trusted=new HashSet<string>(apps,StringComparer.OrdinalIgnoreCase);MainPath=apps[0];lastError="";}
            }catch(Exception ex){
                lock(sync){trusted=null;MainPath=null;key=p.Key;since=clock.ElapsedMilliseconds;lastError=ex.GetBaseException().Message;}
                throw;
            }
        }
        internal static bool Matches(Phone p,int index,string guid,IPAddress source,IPAddress gateway,IPAddress mask,string description){
            return index==p.IfIndex && String.Equals(p.Guid,guid,StringComparison.OrdinalIgnoreCase) &&
                p.Source.Equals(source) && p.Gateway.Equals(gateway) && Phone.IsPhoneSubnet(source,gateway,mask) &&
                (description.IndexOf("RNDIS",StringComparison.OrdinalIgnoreCase)>=0 || description.IndexOf("Remote NDIS",StringComparison.OrdinalIgnoreCase)>=0);
        }
        public static bool Current(Phone p){
            foreach(var card in NetworkInterface.GetAllNetworkInterfaces()){
                Guid id;
                if(card.OperationalStatus!=OperationalStatus.Up || !Guid.TryParse(card.Id,out id) || !id.ToString("D").Equals(p.Guid,StringComparison.OrdinalIgnoreCase))continue;
                var n=card.GetIPProperties();
                var cfg=n.GetIPv4Properties();
                if(cfg==null)return false;
                var gw=n.GatewayAddresses.Where(g=>g.Address.AddressFamily==AddressFamily.InterNetwork).ToList();
                if(gw.Count!=1)return false;
                foreach(var u in n.UnicastAddresses)
                    if(u.Address.AddressFamily==AddressFamily.InterNetwork && Matches(p,cfg.Index,id.ToString("D"),u.Address,gw[0].Address,u.IPv4Mask,card.Description))return true;
            }
            return false;
        }
        public static void Require(Phone p){
            lock(sync){
                if(trusted==null || key!=p.Key || clock.ElapsedMilliseconds-since>80000)throw new IOException("隔离检查未通过或已过期。");
            }
            if(!Current(p))throw new IOException("已选 USB 网卡、源地址或网关变化，拒绝转发。");
        }

        [DllImport("iphlpapi.dll")] static extern uint GetExtendedTcpTable(IntPtr data,ref int size,bool sort,int family,int table,int reserved);
        [DllImport("kernel32.dll",SetLastError=true)] static extern IntPtr OpenProcess(int access,bool inherit,int pid);
        [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)] static extern bool QueryFullProcessImageName(IntPtr process,int flags,StringBuilder path,ref int length);
        [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
        [DllImport("kernel32.dll")] static extern bool ProcessIdToSessionId(int pid,out int session);
        static int Port(IntPtr data,int offset){return 256*Marshal.ReadByte(data,offset)+Marshal.ReadByte(data,offset+1);}
        // Match the client side of this specific loopback TCP connection, not the listener.
        internal static int Owner(TcpClient c){
            var client=(IPEndPoint)c.Client.RemoteEndPoint;var local=(IPEndPoint)c.Client.LocalEndPoint;
            if(!client.Address.Equals(IPAddress.Loopback)||!local.Address.Equals(IPAddress.Loopback))return 0;
            int bytes=0;
            if(GetExtendedTcpTable(IntPtr.Zero,ref bytes,false,2,4,0)!=122)return 0;
            for(int attempt=0;attempt<3;attempt++){
                if(bytes<4 || bytes>32*1024*1024)return 0;
                int capacity=bytes;
                IntPtr table=Marshal.AllocHGlobal(capacity);
                try{
                    uint rc=GetExtendedTcpTable(table,ref bytes,false,2,4,0);
                    if(rc==122)continue;
                    if(rc!=0)return 0;
                    int count=Marshal.ReadInt32(table);
                    if(count<0 || count>(capacity-4)/24)return 0;
                    for(int i=0;i<count;i++){
                        int row=4+i*24;
                        if(Marshal.ReadInt32(table,row)==5 && Marshal.ReadInt32(table,row+4)==0x0100007f &&
                           Marshal.ReadInt32(table,row+12)==0x0100007f && Port(table,row+8)==client.Port && Port(table,row+16)==local.Port)
                            return Marshal.ReadInt32(table,row+20);
                    }
                    return 0;
                }finally{Marshal.FreeHGlobal(table);}
            }return 0;
        }
        public static bool Client(TcpClient c,bool diagnostic){
            try{
                int pid=Owner(c),session;
                if(pid<=0 || !ProcessIdToSessionId(pid,out session) || session!=Session)return false;
                if(diagnostic)return pid==Self;
                IntPtr h=OpenProcess(0x1000,false,pid);
                if(h==IntPtr.Zero)return false;
                try{
                    int n=32768;var path=new StringBuilder(n);
                    if(!QueryFullProcessImageName(h,0,path,ref n))return false;
                    lock(sync){return trusted!=null && trusted.Contains(path.ToString()) && clock.ElapsedMilliseconds-since<80000;}
                }finally{CloseHandle(h);}
            }catch{return false;}
        }
    }
}
