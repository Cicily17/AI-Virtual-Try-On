import asyncio,sys,json,os
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def check():
    # 排期断言按固定基准日复测；平时不设 ORDOS_ASOF 时以 ERP 当天为准。
    params=StdioServerParameters(command=sys.executable,args=["-B",str(Path(__file__).with_name("ordos_mcp.py"))],env=dict(os.environ,ORDOS_ASOF="2026-12-12"))
    async with stdio_client(params) as (r,w), ClientSession(r,w) as client:
        await client.initialize()
        names=[t.name for t in (await client.list_tools()).tools]
        assert set(names)>={"media_evidence","discover_topics","tryon_next","pattern_status","preview_capacity"}
        async def call(name, **args):
            reply=await client.call_tool(name,args)
            assert not reply.isError,reply
            return json.loads(reply.content[0].text)
        data={"工具":names,"内容":await call("discover_topics"),"版师":await call("pattern_status")}
        assert (await call("media_evidence"))["来源"]=="viral-video-watch/workbench.db"
        top,other=data["内容"]["模拟榜"]
        assert top["视频"]==[1,2,3] and top["账号"]==2 and top["复投"]==1 and other["视频"]==[5]
        assert "C01-M.dxf" in data["版师"]["M码文件"] and "未封样" in data["版师"]["模拟状态"] and "工艺审核" in data["版师"]["下一步"]
        for kind,channel,expect in [("零售","微信小店","不发起交易"),("零售","抖音","不发起交易"),("批发","抖音","询价"),("商家定制","微信小店","版师")]:
            obj=await call("tryon_next",kind=kind,channel=channel)
            assert expect in obj["模拟路径"]
            data[kind+channel]=obj
        for key,rfq,fast,n,date,buy in [("补货","RFQ-01",False,6,"12-30",20),("大宗","RFQ-02",False,1,"01-04",50),("加急","RFQ-01",True,6,"12-26",20)]:
            p=await call("preview_capacity",rfq=rfq,expedited=fast)
            assert len(p["建议工单"])==n and date in p["结论"] and sum(p["新购kg"].values())==buy
            data[key]=p
        assert (await client.call_tool("preview_capacity",{"rfq":"RFQ-99"})).isError
        data["未知询单"]="已拒绝"
        print(json.dumps(data,ensure_ascii=False,indent=2))
asyncio.run(check())
