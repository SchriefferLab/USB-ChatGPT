using System;
using System.Net;
using System.Net.Sockets;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using System.Threading;
using System.Linq;

namespace PhoneLinkApp
{
    // Offline. No device, real proxy, administrator rights or Internet needed.
    static class Tests
    {
        public static int Checks=0;
        static void Pass(bool result,string what)
        {
            if(!result)throw new Exception("自检失败 / "+what);
            Interlocked.Increment(ref Checks);
        }
        static string Request(string name)
        {return "CONNECT "+name+" HTTP/1.1\r\nHost: "+name+"\r\n\r\n";}
        static Task Send(Stream s,string data)
        {
            var bytes=Encoding.ASCII.GetBytes(data);return s.WriteAsync(bytes,0,bytes.Length);
        }
        static async Task<TcpClient> Local(int port)
        {
            var s=new TcpClient(AddressFamily.InterNetwork);
            await s.ConnectAsync(IPAddress.Loopback,port).ConfigureAwait(false);
            return s;
        }
        static async Task<string> Query(int port,string dest)
        {
            using(var test=await Local(port).ConfigureAwait(false))
            {
                var s=test.GetStream();
                await Send(s,Request(dest)).ConfigureAwait(false);
                return await Relay.Header(s).ConfigureAwait(false);
            }
        }
        static async Task TestEcho(TcpListener upstream, int localPort, string marker)
        {
            var accept=upstream.AcceptTcpClientAsync();
            using(var c=await Local(localPort).ConfigureAwait(false))
            {
                var s=c.GetStream();
                await Send(s,Request("chatgpt.com:443")+marker).ConfigureAwait(false);
                using(var u=await accept.ConfigureAwait(false))
                {
                    var us=u.GetStream();
                    string got=await Relay.Header(us).ConfigureAwait(false);
                    Pass(got==Request("chatgpt.com:443"),"CONNECT header");
                    await Send(us,"HTTP/1.1 200 Connection Established\r\n\r\n").ConfigureAwait(false);
                    string reply=await Relay.Header(s).ConfigureAwait(false);
                    Pass(reply.StartsWith("HTTP/1.1 200"),"tunnel established");
                    byte[] b=new byte[marker.Length];
                    int pos=0;
                    while(pos<marker.Length)
                    {
                        int n=await us.ReadAsync(b,pos,b.Length-pos).ConfigureAwait(false);
                        if(n==0)throw new EndOfStreamException();
                        pos+=n;
                    }
                    Pass(Encoding.ASCII.GetString(b)==marker,"pipelined bytes");
                    await Send(us,"response-"+marker+"\r\n\r\n").ConfigureAwait(false);
                    Pass((await Relay.Header(s).ConfigureAwait(false))=="response-"+marker+"\r\n\r\n","return bytes");
                }
            }
        }
        static async Task RoundTrip()
        {
            int dials=0;
            var server=new TcpListener(IPAddress.Loopback,0);
            server.Start();
            int mock=((IPEndPoint)server.LocalEndpoint).Port;
            var ph=new Phone(8,"usb","mock",IPAddress.Parse("192.168.41.90"),IPAddress.Parse("192.168.41.237"),27890);
            var ph2=new Phone(9,"usb","mock",IPAddress.Parse("192.168.42.60"),IPAddress.Parse("192.168.42.1"),27890);
            string key="";
            try
            {
                using(var relay=new Relay(p=>{Interlocked.Increment(ref dials);key=p.Key;return Local(mock);},c=>true))
                {
                    relay.Start();
                    var uri=new Uri(relay.Url);
                    Pass(uri.Host=="127.0.0.1" && uri.Port>0,"loopback only");
                    Pass((await Query(uri.Port,"chatgpt.com:443").ConfigureAwait(false)).Contains("503"),"offline");
                    relay.Switch(ph);
                    Pass((await Query(uri.Port,"another.example:443").ConfigureAwait(false)).Contains("403"),"unrelated host");
                    Pass(dials==0,"no fallback");
                    await TestEcho(server,uri.Port,"before").ConfigureAwait(false);
                    Pass(key==ph.Key,"initial gateway");
                    using(var old=await Local(uri.Port).ConfigureAwait(false))
                    {
                        var oldStream=old.GetStream();
                        await Send(oldStream,Request("ws.chatgpt.com:443")).ConfigureAwait(false);
                        using(var remote=await server.AcceptTcpClientAsync().ConfigureAwait(false))
                        {
                            var rs=remote.GetStream();
                            Pass((await Relay.Header(rs).ConfigureAwait(false))==Request("ws.chatgpt.com:443"),"ws destination");
                            await Send(rs,"HTTP/1.1 200 OK\r\n\r\n").ConfigureAwait(false);
                            Pass((await Relay.Header(oldStream).ConfigureAwait(false)).Contains("200"),"live connection");
                            relay.Switch(null);
                            bool lost=false;
                            try {lost=await oldStream.ReadAsync(new byte[1],0,1).ConfigureAwait(false)==0;}
                            catch(IOException){lost=true;}
                            Pass(lost,"existing connections close");
                        }
                    }
                    Pass((await Query(uri.Port,"chatgpt.com:443").ConfigureAwait(false)).Contains("503"),"disconnect");
                    Pass(dials==2,"no network while disconnected");
                    relay.Switch(ph2);
                    await TestEcho(server,uri.Port,"after").ConfigureAwait(false);
                    Pass(key==ph2.Key && relay.Served==3 && dials==3,"gateway update");
                }
            }
            finally{server.Stop();}
        }
        static async Task IsolationTest()
        {
            var a=IPAddress.Parse("192.168.1.2");
            var g=IPAddress.Parse("192.168.1.1");
            var m=IPAddress.Parse("255.255.255.0");
            var p=new Phone(22,"test","usb",a,g,27890);
            Guard.Reset();
            bool blocked=false;try{Guard.Require(p);}catch(IOException){blocked=true;}
            Pass(blocked,"no audit no dial");
            Pass(Guard.Matches(p,22,"test",a,g,m,"Remote NDIS"),"correct USB");
            Pass(!Guard.Matches(p,22,"test",a,g,m,"Realtek"),"wrong device type");
            Pass(!Guard.Matches(p,22,"test",a,IPAddress.Parse("192.168.1.5"),m,"RNDIS"),"gateway changed");
            Pass(!Guard.Matches(p,22,"other",a,g,m,"RNDIS"),"GUID reused");
            Pass(!Guard.Matches(p,23,"test",a,g,m,"RNDIS"),"index changed");
            string report="APP|C:\\Apps\\ChatGPT.exe\nUSB|test|22\nRELAY|C:\\relay.exe\nNIC|Ethernet\nAudit";
            Pass(Guard.Parse(report,p,@"C:\relay.exe").Length==1,"read verified scope");
            foreach(var s in new[]{report.Replace("Audit","Preview"),report.Replace("test","other"),report.Replace("22","3"),report.Replace("ChatGPT","other"),report.Replace("relay","wrong")}){
                bool rejected=false;try{Guard.Parse(s,p,@"C:\relay.exe");}catch(IOException){rejected=true;}
                Pass(rejected,"reject different plan");
            }
            Pass(!Firewall.SameAddresses("0.0.0.0-126.255.255.255,128.0.0.0-255.255.255.255"),"IPv6 required");
            Pass(!Firewall.SameAddresses("*"),"loopback must remain available");
            int count=0;
            using(var r=new Relay(x=>{count++;return Local(1);},c=>false)){
                r.Start();r.Switch(p);
                Pass((await Query(new Uri(r.Url).Port,"chatgpt.com:443").ConfigureAwait(false)).Contains("403") && count==0,"unapproved local client rejected before dial");
            }
        }
        internal static void CheckOwner(){
            var listener=new TcpListener(IPAddress.Loopback,0);
            listener.Start();
            try{
                using(var c=new TcpClient()){
                    c.Connect((IPEndPoint)listener.LocalEndpoint);
                    using(var other=listener.AcceptTcpClient()){
                        Pass(Guard.Owner(other)==System.Diagnostics.Process.GetCurrentProcess().Id,"TCP owner");
                        Pass(Guard.Client(other,true),"in-process probe");
                        Pass(!Guard.Client(other,false),"no automatic localhost trust");
                    }
                }
            }finally{listener.Stop();}
        }
        public static async Task Run()
        {
            Checks=0;
            await Relay.Limit(IsolationTest(),9000).ConfigureAwait(false);
            var fixture=new Links{Manual=true,Server="192.168.1.1:27890",Bypass="192.168.*"};
            fixture.Phones.Add(new Phone(9,"test","test",System.Net.IPAddress.Parse("192.168.1.2"),System.Net.IPAddress.Parse("192.168.1.1"),27890));
            Pass(fixture.Notice("").Contains("例外列表"),"custom exceptions");
            Pass(fixture.Notice("other").Contains("未匹配"),"other interface");
            fixture.Bypass="localhost;127.*;172.28.*;172.29.*;*.local;<local>";
            Pass(fixture.Notice("test").Contains("其他应用"),"old script");
            fixture.Server="192.168.1.1:27891";
            Pass(fixture.Notice("").Contains("未匹配"),"other port");
            fixture.Manual=false;
            Pass(fixture.Notice("").Contains("已关"),"disabled");
            foreach(var host in new[]{"chatgpt.com:443","WS.ChatGPT.com:443","api.openai.com:443","files.oaiusercontent.com:443","cdn.oaistatic.com:443"})
                Pass(Relay.Destination(Request(host))==host.ToLowerInvariant(),"allow "+host);
            foreach(var host in new[]{"127.0.0.1:443","chatgpt.com:80","fakechatgpt.com:443","chatgpt.com.invalid:443","user@chatgpt.com:443",".chatgpt.com:443","a..openai.com:443","chatgpt.com:443 extra","localhost:443","[::1]:443"})
                Pass(Relay.Destination(Request(host))==null,"deny "+host);
            Pass(Relay.Destination("GET / HTTP/1.1\r\n\r\n")==null,"CONNECT only");
            var ip=IPAddress.Parse("192.168.41.16");var mask=IPAddress.Parse("255.255.255.0");
            Pass(Phone.IsPhoneSubnet(ip,IPAddress.Parse("192.168.41.237"),mask),"phone gateway");
            Pass(!Phone.IsPhoneSubnet(ip,IPAddress.Parse("192.168.42.1"),mask),"other subnet");
            Pass(!Phone.IsPhoneSubnet(ip,ip,mask),"self");
            Pass(!Phone.IsPhoneSubnet(ip,IPAddress.Parse("8.8.8.8"),mask),"public gateway");
            var info=WindowsInfo.LaunchInfo(Path.Combine(Environment.CurrentDirectory,"ChatGPT.exe"),"http://127.0.0.1:34567");
            Pass(!info.UseShellExecute && info.EnvironmentVariables["HTTPS_PROXY"]=="http://127.0.0.1:34567","environment");
            Pass(info.Arguments.Contains("--proxy-server=http://127.0.0.1:34567") && info.EnvironmentVariables["NO_PROXY"].Contains("localhost"),"local addresses");
            await Relay.Limit(RoundTrip(),12000).ConfigureAwait(false);
        }
    }
}


