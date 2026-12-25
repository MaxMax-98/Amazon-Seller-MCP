# Amazon MCP · 小红书 @MaxMax · 请保留署名，未经许可请勿转售
"""Local setup for the installing agent. No network, no secret values in output."""
import json, os, sys, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import server

CONFIG=server.CONFIG
def configure(channels):
    CONFIG.parent.mkdir(mode=0o700,exist_ok=True)
    server.require(not CONFIG.parent.is_symlink() and not CONFIG.is_symlink(),"请使用本机个人目录，不能使用链接。")
    old=CONFIG.stat() if CONFIG.exists() else None
    c=server.load(CONFIG) if old else {}
    template=json.loads((ROOT/"config.example.json").read_text(encoding="utf-8"))
    changed=False
    for key,fields in template.items():
        existing=c.get(key,{})
        server.require(isinstance(existing,dict),"已有渠道格式异常，未更改配置。")
        if key not in channels:
            # Remove only the exact empty section shipped in v0.1/0.2.
            if existing=={k:False if k=="enabled" else "" for k in fields}:
                del c[key]
                changed=True
            continue
        if existing.get("enabled") is False and any(v for k,v in existing.items() if k!="enabled"):
            raise server.Stop(key+" 已有停用配置，请确认所属店铺后由本人启用。")
        updated={**existing,"enabled":True}
        for k,v in fields.items():
            if k not in updated or updated[k]=="":
                updated[k]=v
        if updated!=existing:
            c[key]=updated
            changed=True
    if not changed:
        return
    save(c,old)

def save(c,old):
    text=json.dumps(c,ensure_ascii=False,indent=2,allow_nan=False)+"\n"
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=CONFIG.parent,delete=False) as f:
            temp=Path(f.name)
            f.write(text)
        if old:
            now=CONFIG.stat()
            server.require(os.path.samestat(old,now) and old.st_mtime_ns==now.st_mtime_ns,"配置已变化，请关闭编辑器后重试。")
            os.replace(temp,CONFIG)
        else:
            os.link(temp,CONFIG)
    finally:
        if temp:
            temp.unlink(missing_ok=True)

def prepare():
    if sys.version_info < (3,10):
        raise SystemExit("需要 Python 3.10+")
    server.ZoneInfo("America/Los_Angeles")
    for demo in (True,False):
        key="shop-demo" if demo else "shop-us"
        args=["-I","-B",str(ROOT/"server.py")]+(["--demo"] if demo else [])
        print(json.dumps({"mcpServers":{key:{"command":sys.executable,"args":args}}},ensure_ascii=False))

def main(args):
    if len(args)==2 and args[0]=="--probe-version":
        info=server.dispatch({"method":"initialize"},True)["serverInfo"]
        server.require(info["version"]==args[1],"发布版本与服务版本不一致。")
        return
    if not args:
        return prepare()
    server.require(len(args)==2 and args[0] in ("init","check") and args[1] in ("sp","ads","both"),"请选择 init 或 check，以及 sp、ads 或 both。")
    channels=["sp","ads"] if args[1]=="both" else [args[1]]
    if args[0]=="init":
        configure(channels)
        print("配置位置",CONFIG)
        print(server.tutorial(channels))
    else:
        c=server.load(CONFIG)
        warnings=[]
        for key in channels:
            server.validate(c,key,warnings)
        if warnings:
            print("发现不常见的格式，未联网。前缀仅供参考，不要手动补前缀。")
            print(*warnings,sep="\n")
        else:
            print("本地格式符合常见写法，未联网，不能确认凭证有效或属于同一应用。")

if __name__=="__main__":
    try:
        main(sys.argv[1:])
    except server.Stop as e:
        sys.exit(str(e))
    except Exception:
        sys.exit("初始化失败，请检查时区、文件权限和编码。")
