import asyncio, json, os, sys, tempfile, zipfile
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from services import store, erp

root = erp.ROOT
checks = []


def check(name, value):
    if not value:
        raise AssertionError(name)
    checks.append(name)


async def test():
    params = StdioServerParameters(
        command=sys.executable, args=["-B", str(root / "demo/ordos_mcp.py")]
    )
    async with stdio_client(params) as pipes, ClientSession(*pipes) as c:
        await c.initialize()
        tools = [t.name for t in (await c.list_tools()).tools]

        async def invoke(tool, **args):
            r = await c.call_tool(tool, args)
            if r.isError:
                raise AssertionError(r.content[0].text)
            return json.loads(r.content[0].text)

        check("工具发现", len(tools) >= 17)
        check("审批前不发起跟催", "等待" in (await invoke("flow_chase"))["状态"])
        check(
            "审批前不写待办",
            "等待" in (await invoke("assign_sales", lead_id="test"))["状态"],
        )
        board = (await invoke("flow_board"))["tasks"]
        flow = next(t for t in board if t["task"] == "AIT-00001")
        check(
            "Flow 读取真实在途并保留复核",
            flow["changed"] == 0
            and "PO-26-00001" in flow["report"]
            and "2026-12-14" in flow["report"],
        )
        check(
            "V2 无商品图", not (await invoke("erp_revision", version="C01-V2"))["image"]
        )
        check(
            "V2 不套旧版报价",
            (
                await c.call_tool(
                    "erp_schedule", {"version": "C01-V2", "early_colors": []}
                )
            ).isError,
        )
        check(
            "仅燕麦加急",
            (await invoke("erp_schedule", early_colors=["燕麦"]))["finish"]
            == "2026-12-30",
        )
        check("MCP 查两套媒体库", len((await invoke("media_evidence"))["已检查"]) == 2)
        check("历史线索", len((await invoke("market_research"))["结果"]["线索"]) == 15)
        check(
            "按编号拆解",
            (await invoke("market_research", stage="拆解", vid=1))["结果"]["analysis"][
                "structure"
            ][0]["part"]
            == "钩子",
        )
        check("采集预算预演", (await invoke("market_refresh"))["result"]["dry"])
        for kind in ["video", "account", "product", "angle", "patterns", "深拆队列"]:
            check("媒体 " + kind, "结果" in await invoke("market_research", stage=kind))
        check(
            "即梦参数校验",
            (await invoke("creative_job", kind="即梦"))["data"]["dryRun"],
        )
        check(
            "Xmax 本地轨",
            "Offline OK" in (await invoke("creative_job", kind="Xmax"))["local"],
        )
        check(
            "Valentina 双版独立生成", len(await invoke("creative_job", kind="CAD")) == 2
        )
        check(
            "试衣询单读取",
            any(i["id"] == "c01a" * 8 for i in (await invoke("sales_inbox"))["leads"]),
        )
        check(
            "真实矩阵排期",
            (await invoke("inquiry_plan", lead_id="c01a" * 8))["加急"]["finish"]
            == "2026-12-26",
        )
        check("查看汇总", "净成交元" in await invoke("business_metrics"))
        check(
            "Word 文件生成", zipfile.is_zipfile((await invoke("export_brief"))["file"])
        )
    for role, action in [("buyer", "capacity"), ("sales", "chase"), ("review", "lead")]:
        try:
            erp.call(action, role=role)
        except RuntimeError as exc:
            check(
                role + "拒绝" + action,
                "PermissionError" in str(exc) or "仅" in str(exc),
            )
        else:
            raise AssertionError("未拦截")
    with tempfile.TemporaryDirectory() as temp:
        store.DATA = Path(temp)
        row = dict(
            id="f" * 32, kind="批发", counts=[0, 300, 0, 0, 0, 0], note="验收样例"
        )
        store.inquiry(row)
        store.inquiry(row)
        check("重复询价去重", len(store.leads()) == 1)
        check(
            "不同数量从 ERP 重新算料",
            store.quote(row["id"])["普通"]["kg"] == {"C01-纱-燕麦": 50},
        )
        for _ in range(2):
            store.ingest(root / "tests/orders.csv")
        m = store.metrics()
        check("导入去重与退款", m["净成交元"] == 840 and m["未归因"] == 2)
        click = store.event("商品点击", "抖音")
        path = Path(temp) / "linked.csv"
        path.write_text(
            (root / "tests/orders.csv")
            .read_text()
            .replace("V1,,48000,0", "V1," + click + ",48000,0")
        )
        store.ingest(path)
        check("跨渠道点击不冒充全部成交", store.metrics()["已归因"] == 1)
        os.environ["ORDOS_DOUYIN_URL"] = "https://example.com"
        check("未验证域名回退", not store.shop("抖音"))
    data = dict(
        passed=checks,
        tools=tools,
        flow={
            k: flow[k]
            for k in (
                "task",
                "status",
                "changed",
                "seconds",
                "tool_calls",
                "tool_errors",
            )
        },
    )
    (root / "docs/联合验收.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2)
    )
    print(len(checks), "checks OK")


asyncio.run(test())
