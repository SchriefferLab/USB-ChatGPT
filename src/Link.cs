using System;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Net.Security;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Collections.Generic;
using System.Security.Authentication;
using System.Text.RegularExpressions;

namespace PhoneLinkApp
{
    sealed class Phone
    {
        public readonly int IfIndex, Port;
        public readonly IPAddress Source, Gateway;
        public readonly string Guid, Label;
        public Phone(int idx, string id, string label, IPAddress source, IPAddress gateway, int port)
        { IfIndex=idx; Guid=id; Label=label; Source=source; Gateway=gateway; Port=port; }
        public string Key {get {return Guid+"|"+IfIndex+"|"+Source+"|"+Gateway+"|"+Port;}}
        public override string ToString() {return Gateway+"    "+(Label.Length>40? Label.Substring(0,38)+"…":Label);}
        public static bool IsPhoneSubnet(IPAddress source, IPAddress gateway, IPAddress mask)
        {
            if (source==null || gateway==null || mask==null || source.Equals(gateway)) return false;
            byte[] s=source.GetAddressBytes(), g=gateway.GetAddressBytes(), m=mask.GetAddressBytes();
            if(s.Length!=4||g.Length!=4||m.Length!=4||m[0]!=255) return false;
            if(!(g[0]==10 || (g[0]==172 && g[1]>=16 && g[1]<=31) || (g[0]==192 && g[1]==168))) return false;
            for(int i=0;i<4;i++) if ((s[i]&m[i])!=(g[i]&m[i])) return false;
            return true;
        }
        public async Task<TcpClient> Open()
        {
            var t=new TcpClient(AddressFamily.InterNetwork);
            try
            {
                Guard.Require(this);
                if(IfIndex<=0) throw new IOException("Invalid interface");
                // Winsock IP_UNICAST_IF = 31. DWORD is in network byte order on IPv4.
                t.Client.SetSocketOption(SocketOptionLevel.IP,(SocketOptionName)31,IPAddress.HostToNetworkOrder(IfIndex));
                t.Client.Bind(new IPEndPoint(Source,0));
                t.NoDelay=true;
                await Relay.Limit(t.ConnectAsync(Gateway,Port),4500).ConfigureAwait(false);
                Guard.Require(this);
                if(!((IPEndPoint)t.Client.LocalEndPoint).Address.Equals(Source)) throw new IOException("USB 源地址异常。");
                return t;
            }
            catch { t.Close(); throw; }
        }
        public async Task Check()
        {
            using(var t=await Open().ConfigureAwait(false))
            {
                var stream=t.GetStream();
                await Relay.Limit(Relay.ConnectTo(stream,"chatgpt.com:443"),8000).ConfigureAwait(false);
                using(var tls=new SslStream(stream,false))
                    await Relay.Limit(tls.AuthenticateAsClientAsync("chatgpt.com",null,SslProtocols.Tls12,false),9000).ConfigureAwait(false);
            }
        }
    }

    // Only local CONNECT to a restricted list of HTTPS destinations.
    // Never handles origin credentials, proxy passwords or TLS plaintext.
    sealed class Relay : IDisposable
    {
        readonly Func<Phone,Task<TcpClient>> open;
        readonly Func<TcpClient,bool> allow;
        public Relay(bool diagnostic=false):this(p=>p.Open(),c=>Guard.Client(c,diagnostic)){}
        internal Relay(Func<Phone,Task<TcpClient>> dial,Func<TcpClient,bool> authorize) {open=dial;allow=authorize;}
        readonly TcpListener listener=new TcpListener(IPAddress.Loopback,0);
        readonly object gate=new object();
        readonly HashSet<TcpClient> current=new HashSet<TcpClient>();
        readonly SemaphoreSlim slots=new SemaphoreSlim(96);
        volatile bool stopped;
        Phone target;
        public int Served,Denied,Failures;
        public string Url {get; private set;}
        public string LastDenied="";
        static readonly string[] allowed = {
            "chatgpt.com","openai.com","oaistatic.com","oaiusercontent.com",
            "oaistatsig.com","cdn.openaimerge.com","challenges.cloudflare.com",
            "intercom.io","intercomcdn.com","ct.sendgrid.net","js.stripe.com",
            "cdn.workos.com","forwarder.workos.com","setup.workos.com",
            "frontend-apps-multi-region.workos.com","images.workoscdn.com","workos.imgix.net",
            "humb.apple.com","o207216.ingest.sentry.io","o33249.ingest.sentry.io",
            "rum.browser-intake-datadoghq.com","chatgpt.site"
        };
        public static string Destination(string header)
        {
            int end=header.IndexOf("\r\n",StringComparison.Ordinal);
            if(end<=0 || end>340) return null;
            var m=Regex.Match(header.Substring(0,end),@"\ACONNECT ([a-zA-Z0-9.-]{1,253}):443 HTTP/1\.[01]\z",RegexOptions.CultureInvariant);
            if(!m.Success) return null;
            string host=m.Groups[1].Value.ToLowerInvariant();
            foreach(string part in host.Split('.'))
                if(part.Length==0 || part.Length>63 || part[0]=='-' || part[part.Length-1]=='-') return null;
            foreach(string suffix in allowed)
                if(host==suffix||host.EndsWith("."+suffix,StringComparison.Ordinal)) return host+":443";
            return null;
        }
        public static async Task Limit(Task op,int ms)
        {
            using(var timer = new CancellationTokenSource())
            {
                if(await Task.WhenAny(op,Task.Delay(ms,timer.Token)).ConfigureAwait(false)!=op)
                { Observe(op); throw new TimeoutException("连接超时"); }
                timer.Cancel();
                await op.ConfigureAwait(false);
            }
        }
        static async void Observe(Task t) {try {await t.ConfigureAwait(false);}catch{}}
        public static async Task<string> Header(Stream s)
        {
            // Keep the stream exactly at the start of TLS, even when client data is pipelined.
            var data=new byte[16384];
            for(int n=0;n<data.Length;n++)
            {
                if(await s.ReadAsync(data,n,1).ConfigureAwait(false)!=1) throw new EndOfStreamException();
                if(n>=3 && data[n]==10 && data[n-1]==13 && data[n-2]==10 && data[n-3]==13)
                    return Encoding.ASCII.GetString(data,0,n+1);
            }
            throw new InvalidDataException();
        }
        static Task Send(Stream s,string text)
        {
            var b=Encoding.ASCII.GetBytes(text);
            return s.WriteAsync(b,0,b.Length);
        }
        public static async Task ConnectTo(Stream s,string destination)
        {
            await Send(s,"CONNECT "+destination+" HTTP/1.1\r\nHost: "+destination+"\r\n\r\n").ConfigureAwait(false);
            var reply=await Header(s).ConfigureAwait(false);
            var status=Regex.Match(reply,@"\AHTTP/1\.[01] ([0-9]{3})(?: |\r\n)");
            if(!status.Success || status.Groups[1].Value!="200")
                throw new IOException(status.Success ? "手机代理返回 "+status.Groups[1].Value : "请确认端口支持 HTTP 代理");
        }
        public void Start()
        {
            listener.ExclusiveAddressUse=true;
            listener.Start(48);
            Url="http://127.0.0.1:"+((IPEndPoint)listener.LocalEndpoint).Port;
            AcceptLoop();
        }
        public void Switch(Phone phone)
        {
            TcpClient[] closing;
            lock(gate)
            {
                if(target==phone || (target!=null && phone!=null && target.Key==phone.Key)) return;
                target=phone;
                closing=new TcpClient[current.Count];current.CopyTo(closing);
                current.Clear();
            }
            foreach(var c in closing) try {c.Close();} catch{}
        }
        public bool HasTarget {get {lock(gate) return target!=null;}}
        async void AcceptLoop()
        {
            while(!stopped)
            {
                try
                {
                    var c=await listener.AcceptTcpClientAsync().ConfigureAwait(false);
                    if(stopped || !slots.Wait(0)) {c.Close();continue;}
                    Handle(c);
                }
                catch {if(!stopped) Thread.Sleep(200);}
            }
        }
        async void Handle(TcpClient c)
        {
            TcpClient remote=null;
            bool tunnel=false;
            try
            {
                c.NoDelay=true;
                var client=c.GetStream();
                var read=Header(client);
                await Limit(read,9000).ConfigureAwait(false);
                string requested=Destination(read.Result);
                if(requested==null || !allow(c))
                {
                    Interlocked.Increment(ref Denied);
                    var m=Regex.Match(read.Result,@"\ACONNECT ([a-zA-Z0-9.-]{1,253}):");
                    if(m.Success) LastDenied=m.Groups[1].Value;
                    await Send(client,"HTTP/1.1 403 Forbidden\r\nConnection: close\r\nContent-Length: 0\r\n\r\n").ConfigureAwait(false);
                    return;
                }
                Phone p;
                lock(gate){p=target;if(p!=null) current.Add(c);}
                if(p==null) throw new IOException();
                remote=await open(p).ConfigureAwait(false);
                lock(gate)
                {
                    if(target!=p) throw new IOException();
                    current.Add(remote);
                }
                var server=remote.GetStream();
                await Limit(ConnectTo(server,requested),12000).ConfigureAwait(false);
                await Send(client,"HTTP/1.1 200 Connection Established\r\n\r\n").ConfigureAwait(false);
                tunnel=true;
                Interlocked.Increment(ref Served);
                var up=client.CopyToAsync(server,32768);
                var down=server.CopyToAsync(client,32768);
                await Task.WhenAny(up,down).ConfigureAwait(false);
                Observe(up); Observe(down);
            }
            catch
            {
                if(!tunnel)
                {
                    Interlocked.Increment(ref Failures);
                    try {c.SendTimeout=800;var err=Encoding.ASCII.GetBytes("HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\nContent-Length: 0\r\n\r\n");c.GetStream().Write(err,0,err.Length);}catch{}
                }
            }
            finally
            {
                lock(gate){current.Remove(c);if(remote!=null) current.Remove(remote);}
                try{c.Close();if(remote!=null) remote.Close();}catch{}
                slots.Release();
            }
        }
        public void Dispose(){stopped=true;listener.Stop();Switch(null);}
    }
}

