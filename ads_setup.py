# Amazon MCP · 小红书 @MaxMax · 请保留署名，未经许可请勿转售
"""Optional US seller Ads setup. No browser automation. No token output."""
import html, secrets, sys, time
from pathlib import Path
from http.server import HTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlencode,urlsplit,parse_qs
sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare,server
from server import require,Stop

CALLBACK="https://localhost:8080/callback"
def pending(value):
    return value in ("",None) or (isinstance(value,str) and value.startswith(("请填写","请粘贴")))

def credentials(c,action):
    p=c.get("ads",{})
    require(action in ("grant","profile"),"请选择 grant 或 profile。")
    require(p.get("enabled") is True,"请先初始化广告配置。")
    test=dict(p)
    if pending(p.get("profile_id")):
        test["profile_id"]="1"
    if action=="grant":
        require(pending(p.get("refresh_token")),"本地已有刷新令牌，请用 profile 核对，避免覆盖。")
        test["refresh_token"]="Atzr|not-sent"
    warnings=[]
    server.validate({"ads":test},"ads",warnings)
    require(not warnings,"请核对广告应用凭证格式，助手仅支持常见格式。")
    return p

def exchange(api,p,code=None):
    form=dict(client_id=p["client_id"],client_secret=p["client_secret"])
    if code is not None:
        require(code,"未收到授权码。")
        form.update(grant_type="authorization_code",code=code,redirect_uri=CALLBACK)
    else:
        form.update(grant_type="refresh_token",refresh_token=p["refresh_token"])
    data=api.request("https://api.amazon.com/auth/o2/token",{"Content-Type":"application/x-www-form-urlencoded"},urlencode(form).encode())
    require(data.get("access_token"),"换取授权失败，请核对回调地址和应用。")
    profiles=api.request(server.ADS+"/v2/profiles",{"Authorization":"Bearer "+data["access_token"],"Amazon-Advertising-API-ClientId":p["client_id"]})
    matches=[str(x["profileId"]) for x in profiles if x.get("countryCode")=="US" and
             (x.get("accountInfo") or {}).get("type")=="seller" and x["accountInfo"].get("id")==p["seller_id"]
             and (pending(p.get("profile_id")) or p["profile_id"]==str(x["profileId"]))]
    require(len(matches)==1,"未唯一匹配美国站 Seller ID 和广告账户，未保存。请核对账号和应用授权。")
    out=dict(p,profile_id=matches[0])
    if code is not None:
        require(data.get("refresh_token"),"没有收到刷新令牌，未保存。")
        out["refresh_token"]=data["refresh_token"]
    server.validate({"ads":out},"ads")
    return out

def callback(path,state):
    url=urlsplit(path)
    if url.path!="/callback":
        return False,None
    args=parse_qs(url.query,keep_blank_values=True)
    if args.get("state")!=[state]:
        return False,None
    return True,args["code"][0] if len(args.get("code",[]))==1 and "error" not in args else None

def consent(client_id):
    import ssl, socket
    from contextlib import ExitStack
    state=secrets.token_urlsafe(32)
    entry="/"+secrets.token_urlsafe(24)
    link="https://www.amazon.com/ap/oa?"+urlencode(dict(client_id=client_id,scope="advertising::campaign_management",
            response_type="code",redirect_uri=CALLBACK,state=state))
    folder=server.CONFIG.parent
    cert,key=folder/"localhost.pem",folder/"localhost-key.pem"
    automatic=cert.is_file() and key.is_file()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def page(self,body,status=200):
            self.send_response(status)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Content-Security-Policy","default-src 'none'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(("<!doctype html><meta charset=utf-8><title>MaxMax · 广告授权</title>"+body).encode())
        def finish_grant(self,path):
            try:
                valid,code=callback(path,state)
            except ValueError:
                valid,code=False,None
            if not valid:
                return self.page("地址与本次授权不符。请返回原页，核对后重试。",403)
            self.server.done=True
            self.server.code=code
            self.page("已收到回调。请关闭授权页面，回到 Agent 查看核验结果。" if code else "未完成授权，未保存。")
        def do_GET(self):
            if self.headers.get("Host")!=host:
                return self.page("地址不符。",403)
            if self.path==entry:
                body='<h2>美国站广告授权 · MaxMax</h2><p>先确认使用的是目标店铺账号。请勿分享本页、授权码或回调链接。</p>'
                body+='<p><a target="_blank" rel="noopener noreferrer" href="'+html.escape(link)+'">第一步，前往 Amazon 确认授权</a></p>'
                if not automatic:
                    body+='<p>第二步，授权完成后，新标签页可能提示无法连接。仅当地址以 <b>'+CALLBACK+'?</b> 开头时，复制地址栏完整网址，回到本页粘贴。不要发给 AI。若出现证书警告，请停止。</p>'
                    body+='<form method="post" autocomplete="off"><input type="password" autocomplete="off" name="returned" size="48" required placeholder="在本机粘贴本次完整回调网址"><button>核对并保存授权</button></form><p>完成后请清空剪贴板。</p>'
                else:
                    body+="<p>授权完成后自动返回，请回到 Agent 核实结果。</p>"
                return self.page(body)
            if automatic and self.path.startswith("/callback?"):
                return self.finish_grant(self.path)
            self.page("没有此页面。",404)
        def do_POST(self):
            if automatic or self.path!=entry or self.headers.get("Host")!=host or self.headers.get("Origin")!=origin:
                return self.page("请求来源不符。",403)
            n=self.headers.get("Content-Length","")
            if not n.isdecimal() or not 0<int(n)<=16384:
                return self.page("请核对回调地址。",400)
            values=parse_qs(self.rfile.read(int(n)).decode("utf-8","replace")).get("returned",[])
            if len(values)!=1 or not values[0].strip().startswith(CALLBACK+"?"):
                return self.page("请粘贴本次完整回调网址。",400)
            self.finish_grant(values[0].strip())
    class Local(HTTPServer):
        allow_reuse_address=False
        def handle_error(self,*args): pass
        def get_request(self):
            sock,address=super().get_request()
            sock.settimeout(4)
            if automatic:
                sock=context.wrap_socket(sock,server_side=True)
            return sock,address
    with ExitStack() as stack:
        if automatic:
            context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert,key,password=lambda:b"")
        try:
            # Never leave another local service listening at the redirect address.
            for family,ip in [(socket.AF_INET6,"::1"),(socket.AF_INET,"127.0.0.1")]:
                if family==socket.AF_INET and automatic:
                    continue
                if family==socket.AF_INET6 and not socket.has_ipv6:
                    continue
                guard=stack.enter_context(socket.socket(family,socket.SOCK_STREAM))
                if hasattr(socket,"SO_EXCLUSIVEADDRUSE"):
                    guard.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
                try:
                    guard.bind((ip,8080))
                except OSError as e:
                    import errno
                    if family!=socket.AF_INET6 or e.errno!=errno.EADDRNOTAVAIL:
                        raise
            local=stack.enter_context(Local(("127.0.0.1",8080 if automatic else 0),Handler))
        except OSError:
            raise Stop("无法独占本机 8080 端口，请核对占用后重试，勿更改回调地址。") from None
        host="localhost:8080" if automatic else "127.0.0.1:"+str(local.server_port)
        origin=("https://" if automatic else "http://")+host
        local.done=False
        local.timeout=1
        end=time.monotonic()+300
        print(("自动回调" if automatic else "本机粘贴回调")+" · 请本人打开 "+origin+entry+" 继续授权。5 分钟后关闭。",flush=True)
        while not local.done and time.monotonic()<end:
            local.handle_request()
        require(local.done and local.code,"授权取消或超时，未保存。")
        return local.code

def main(action):
    old=server.CONFIG.stat()
    c=server.load()
    p=credentials(c,action)
    route=server.Route(c)
    if route.ip:
        require(route.send("https://api.ipify.org").decode().strip()==route.ip,"店铺出口不符，已停止。")
    code=consent(p["client_id"]) if action=="grant" else None
    c["ads"]=exchange(route,p,code)
    prepare.save(c,old)
    print("已匹配美国站广告账户，授权信息已保存到本机。")
if __name__=="__main__":
    try:
        main(sys.argv[1] if len(sys.argv)==2 else "")
    except Stop as e:
        sys.exit(str(e))
    except Exception:
        sys.exit("未完成。请核对本地配置、回调端口、网络权限和授权状态。")
