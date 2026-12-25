# Amazon MCP · 小红书 @MaxMax · 请保留署名，未经许可请勿转售
import sys,json,subprocess,unittest,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import server as s
import prepare
class Offline(unittest.TestCase):
    def test_tutorial(self):
        for channels in (["sp"],["ads"],["sp","ads"]):
            hint=s.tutorial(channels)
            self.assertIn("MaxMax",hint)
            self.assertEqual("SP-API" in hint,"sp" in channels)
            self.assertEqual("Ads API" in hint,"ads" in channels)
    def test_stdio(self):
        dates=dict(start="2025-03-08",end="2025-03-09")
        requests=[("initialize",{}),("notifications/initialized",{}),("tools/list",{}),("ping",{})]
        requests += [("tools/call",dict(name=n,arguments=a)) for n,a in [
            ("check_connection",{"channel":"ads"}),("sales",dates),("inventory",{}),("inventory",{"cursor":"page2"}),
            ("ads_create",dict(dates,kind="search")),("ads_result",dict(reportId="demo-search-2025-03-08-2025-03-09")),("write",{})]]
        payload=[dict(jsonrpc="2.0",method=m,params=p,**({} if i==1 else {"id":i})) for i,(m,p) in enumerate(requests)]
        out=subprocess.check_output([sys.executable,"-I","-B",str(root/"server.py"),"--demo"],input="".join(json.dumps(m)+"\n" for m in payload).encode(),timeout=10)
        r={m["id"]:m["result"] for m in map(json.loads,out.splitlines())}
        self.assertEqual(len(r),10)
        self.assertIn("MaxMax",r[0]["serverInfo"]["title"])
        self.assertIn("MaxMax",r[4]["content"][0]["text"])
        self.assertNotIn("MaxMax",r[5]["content"][0]["text"])
        self.assertEqual(len(r[2]["tools"]),8)
        data=lambda n:json.loads(r[n]["content"][0]["text"])
        self.assertEqual(data(4)["verified"],"ads")
        self.assertEqual(len(data(5)["days"]),2)
        self.assertEqual(data(6)["nextCursor"],"page2")
        self.assertIsNone(data(7)["nextCursor"])
        self.assertTrue(data(8)["reportId"].startswith("demo-"))
        self.assertEqual(data(9)["rows"][0]["searchTerm"],"blue mug")
        self.assertTrue(r[10]["isError"])
    def test_stop(self):
        calls=[]
        def mock(url,*args):
            calls.append(url)
            return b"1.1.1.1"
        c=json.loads((root/"config.example.json").read_text())
        with self.assertRaises(s.Stop):s.Client(c,"sp",mock)
        self.assertFalse(calls)
        c["route"]=dict(registered_full_tunnel=True,expected_ipv4="8.8.8.8")
        c["sp"].update(enabled=True,client_id="a",client_secret="b",store_name="s",refresh_token="c")
        with self.assertRaises(s.Stop):s.Client(c,"sp",mock)
        self.assertEqual(calls,["https://api.ipify.org"])
        def wrong(url,*args):
            calls.append(url)
            if url.endswith("org"):return b"8.8.8.8"
            if url.endswith("token"):return b'{"access_token":"mock"}'
            return b'{"payload":[]}'
        with self.assertRaises(s.Stop):s.Client(c,"sp",wrong)
        self.assertTrue(calls[-1].endswith("Participations"))
    def test_single_store(self):
        c=json.loads((root/"config.example.json").read_text())
        self.assertNotIn("route",c)
        c["sp"].update(enabled=True,client_id="a",client_secret="b",store_name="s",refresh_token="c")
        c["ads"].update(enabled=True,client_id="d",client_secret="e",profile_id="12",seller_id="X",refresh_token="f")
        def mock(url,*args):
            if url.endswith("/token"):return b'{"access_token":"test"}'
            if url.endswith("/profiles"):return b'[{"profileId":12,"countryCode":"US","accountInfo":{"id":"X","type":"seller"}}]'
            if url.endswith("/marketplaceParticipations"):
                return json.dumps(dict(payload=[dict(marketplace=dict(id=s.MARKET),storeName="s",participation=dict(isParticipating=True))])).encode()
            self.fail("Unexpected URL")
        for channel in ("sp","ads"):
            self.assertIsNone(s.Client(c,channel,mock).ip)
        c["route"]=dict(registered_full_tunnel=False,expected_ipv4="")
        self.assertIsNone(s.Client(c,"sp",mock).ip)
        c["route"]["expected_ipv4"]="8.8.8.8"
        with self.assertRaises(s.Stop):s.Client(c,"sp",mock)
        c["route"]["registered_full_tunnel"]=True
        calls=[]
        def changed(url,*args):
            if url.endswith("org"):
                calls.append(url)
                return b"8.8.8.8" if len(calls)==1 else b"1.1.1.1"
            return mock(url,*args)
        with self.assertRaises(s.Stop):s.Client(c,"sp",changed)
        self.assertEqual(len(calls),2)
    def test_summaries(self):
        dates=dict(start="2025-03-01",end="2025-03-07")
        r=s.call("sales",dates,True)
        self.assertIn("$910.00 · 77 单 · 91 件",r["summary"])
        r["days"].pop()
        self.assertIn("暂不合计",s.summary("sales",dates,r))
        self.assertIn("可售 20 件",s.call("inventory",{},True)["summary"])
        for k in s.REPORTS:
            rid=s.call("ads_create",dict(dates,kind=k),True)["reportId"]
            r=s.call("ads_result",dict(reportId=rid),True)
            self.assertIn("ACOS 20.0%",r["summary"])
            r["rows"][0]["sales7d"]=0
            r["totalRows"]=51
            self.assertIn("本页",s.summary("ads_result",{},r))
            self.assertIn("不适用",s.summary("ads_result",{},r))
    def test_invalid(self):
        for n,a in [("sales",dict(start="2025-01-01",end="2025-02-01")),("ads_result",dict(reportId="../")),("inventory",dict(url="x"))]:
            with self.assertRaises(s.Stop):s.call(n,a,True)
    def test_install(self):
        with tempfile.TemporaryDirectory() as t:
            prepare.CONFIG=Path(t)/"中文 路径"/"config.json"
            prepare.prepare()
            self.assertFalse(prepare.CONFIG.exists())
            prepare.CONFIG.parent.mkdir()
            prepare.CONFIG.write_text("keep")
            prepare.prepare()
            self.assertEqual(prepare.CONFIG.read_text(),"keep")
    def test_channels(self):
        with tempfile.TemporaryDirectory() as t:
            prepare.CONFIG=Path(t)/"config.json"
            prepare.configure(["ads"])
            c=s.load(prepare.CONFIG)
            self.assertEqual(set(c),{"ads"})
            with self.assertRaisesRegex(s.Stop,"ads.client_id"):s.validate(c,"ads")
            c["ads"].update(client_id="id",client_secret="secret",refresh_token="token",profile_id="42",seller_id="Demo")
            c["route"]={"expected_ipv4":"8.8.8.8","registered_full_tunnel":True}
            prepare.CONFIG.write_text(json.dumps(c))
            prepare.configure(["sp"])
            updated=s.load(prepare.CONFIG)
            self.assertEqual(updated["route"],c["route"])
            self.assertEqual(updated["ads"],c["ads"])
            s.validate(updated,"ads")
            with self.assertRaisesRegex(s.Stop,"sp.client_id"):s.validate(updated,"sp")
    def test_legacy(self):
        with tempfile.TemporaryDirectory() as t:
            prepare.CONFIG=Path(t)/"config.json"
            prepare.configure(["sp","ads"])
            c=s.load(prepare.CONFIG)
            self.assertEqual(set(c),{"sp","ads"})
            for section in c.values():
                section.update({k:False if k=="enabled" else "" for k in section})
            prepare.CONFIG.write_text(json.dumps(c))
            prepare.configure(["sp"])
            self.assertEqual(set(s.load(prepare.CONFIG)),{"sp"})
            prepare.CONFIG.write_text('{"sp":{"client_secret":"hidden",}}')
            with self.assertRaises(s.Stop) as e:prepare.configure(["ads"])
            self.assertNotIn("hidden",str(e.exception))
            self.assertIn("hidden",prepare.CONFIG.read_text())
            prepare.CONFIG.write_text('{"sp":{},"sp":{}}')
            with self.assertRaisesRegex(s.Stop,"重复"):s.load(prepare.CONFIG)
    def test_validation(self):
        p=dict(enabled=True,client_id="id",client_secret="secret",refresh_token="refresh",profile_id="52",seller_id="DEMO")
        for k,v in [("profile_id","x"),("refresh_token","Atza|abc"),("client_secret","abc "),("seller_id","请填写卖家编号")]:
            with self.assertRaisesRegex(s.Stop,k) as e:s.validate({"ads":{**p,k:v}},"ads")
            self.assertNotIn(v,str(e.exception))
    def test_prefixes(self):
        fields={k:v+"FAKE_VALUE" for k,v in s.PREFIXES.items()}
        for ch in ("sp","ads"):
            row=dict(enabled=True,store_name="Sample",profile_id="42",seller_id="SAMPLE",**fields)
            notes=[]
            s.validate({ch:row},ch,notes)
            self.assertFalse(notes)
            for k,prefix in s.PREFIXES.items():
                for bad in [prefix,prefix+"...", "Atza|FAKE_VALUE"]+[v for key,v in fields.items() if key!=k]:
                    with self.assertRaisesRegex(s.Stop,k) as error:
                        s.validate({ch:{**row,k:bad}},ch)
                    self.assertNotIn("FAKE_VALUE",str(error.exception))
                notes=[]
                s.validate({ch:{**row,k:"NEW_FORMAT_FAKE_VALUE"}},ch,notes)
                self.assertEqual(len(notes),1)
                self.assertIn(prefix,notes[0])
                self.assertNotIn("FAKE_VALUE",notes[0])
    def test_sales_today(self):
        from unittest.mock import patch
        import datetime
        from urllib.parse import parse_qs,urlsplit
        class Now(datetime.datetime):
            @classmethod
            def now(cls,tz=None):
                return cls(2026,3,8,15,24,13,tzinfo=s.TZ).astimezone(tz)
        with patch.object(s.dt,"datetime",Now):
            r=s.call("sales_today",{"sku":"S + 1"},True)
            self.assertTrue(r["partial"])
            self.assertIn("15:24",r["summary"])
            a={"start":"2026-03-07","end":"2026-03-08","sku":"S + 1","fulfillmentNetwork":"AFN"}
            api=s.demo_client("sp",a)
            captured=[]
            def fake(url,h):
                captured.append(parse_qs(urlsplit(url).query))
                return {"payload":[]}
            api.request=fake
            api.run("sales",a)
            self.assertEqual(captured[0]["interval"],["2026-03-07T00:00:00-08:00--2026-03-08T15:24:13-07:00"])
            self.assertEqual(captured[0]["sku"],["S + 1"])
            for key,arg in [("sales",dict(a,end="2026-03-09")),("sales",dict(a,asin="B000000001")),("ads_create",dict(start=a["start"],end=a["end"],kind="search"))]:
                with self.assertRaises(s.Stop):s.call(key,arg,True)
    def test_stock_and_setup(self):
        row=s.call("inventory",{"cursor":"page2"},True)
        self.assertIn("自己的美国站",row["onboarding"])
        self.assertIn("SAMPLE-2",row["summary"])
        self.assertEqual(row["items"][0]["reserved"],2)
    def test_finance(self):
        a={"start":"2025-02-01","end":"2025-02-05"}
        rows=s.call("finance_transactions",a,True)
        self.assertEqual(rows["pageTotals"][1]["amount"],"-12")
        b=s.call("finance_balances",{},True)
        self.assertEqual([x["level"] for x in b["balances"]],[0,1,1])
        api=s.demo_client("sp",a)
        api.request=lambda *args:{"payload":{"transactions":[{},{"marketplaceDetails":{"marketplaceId":"other"},"totalAmount":{"currencyAmount":99}}],"nextToken":"n"}}
        r=api.run("finance_transactions",a)
        self.assertEqual((r["transactions"],r["unclassified"],r["nextCursor"]),([],1,"n"))
    def test_ads_callback(self):
        from ads_setup import callback
        self.assertEqual(callback("/callback?code=test%2Bcode&state=ok","ok"),(True,"test+code"))
        for path in ("/callback?code=demo","/callback?state=bad&code=demo","/other?state=ok&code=demo","/callback?state=ok&state=ok&code=demo"):
            self.assertEqual(callback(path,"ok"),(False,None))
        self.assertEqual(callback("/callback?state=ok&error=cancel","ok"),(True,None))
    def test_ads_link(self):
        import ads_setup as ads
        p=dict(seller_id="EXAMPLE",enabled=True,client_id="amzn1.application-oa2-client.DEMO",
            client_secret="amzn1.oa2-cs.DEMO",profile_id="请填写",refresh_token="请粘贴")
        ads.credentials({"ads":p},"grant")
        api=s.Route({})
        profiles=[{"countryCode":"US","profileId":123,"accountInfo":{"type":"seller","id":"EXAMPLE"}}]
        def request(url,*args):
            if url.endswith("/token"):
                self.assertIn(b"authorization_code",args[1])
                from urllib.parse import parse_qs
                self.assertEqual(parse_qs(args[1].decode())["redirect_uri"],["https://localhost:8080/callback"])
                return {"access_token":"offline","refresh_token":"Atzr|sample"}
            return profiles
        api.request=request
        saved=ads.exchange(api,p,"offline")
        self.assertEqual(saved["profile_id"],"123")
        with self.assertRaises(s.Stop):ads.credentials({"ads":saved},"grant")
        profiles.extend(profiles)
        with self.assertRaises(s.Stop):ads.exchange(api,p,"offline")
        profiles.clear()
        with self.assertRaises(s.Stop):ads.exchange(api,p,"offline")
if __name__=="__main__":unittest.main()
