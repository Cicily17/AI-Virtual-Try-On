import asyncio, json, os, sys, tempfile, zipfile
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from services import store, erp, content, production, materials, factories

# 排期断言按固定基准日复测；平时不设 ORDOS_ASOF 时以 ERP 当天为准。
os.environ["ORDOS_ASOF"] = "2026-12-12"
root = erp.ROOT
checks = []


def check(name, value):
    if not value:
        raise AssertionError(name)
    checks.append(name)


async def test():
    params = StdioServerParameters(
        command=sys.executable,
        args=["-B", str(root / "demo/ordos_mcp.py")],
        env=dict(os.environ),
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
        large = await invoke("preview_capacity", rfq="RFQ-02")
        check(
            "大宗询单也按 ERP 台账算",
            large["source"] == erp.SITE and large["基准日"] == "2026-12-12",
        )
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
        plan = store.quote(row["id"])
        check("不同数量从 ERP 重新算料", plan["普通"]["kg"] == {"C01-纱-燕麦": 50})
        cost = plan["普通"]["cost"]
        check(
            "试算给出材料、工费和毛利",
            cost["material"] == 82500
            and cost["labor"] > 0
            and cost["margin"] == round(plan["普通"]["amount"] - cost["total"], 2),
        )
        other = dict(
            id="d" * 32, kind="批发", counts=[0, 30, 0], note="验收样例", code="C02"
        )
        store.inquiry(other)
        second = store.quote(other["id"])
        check(
            "第二个本厂款按自己的用纱和报价模板试算",
            list(second["普通"]["orders"]) == ["C02-岩灰-L-V1"]
            and second["普通"]["amount"] == 30 * 680
            and "C02 岩灰半拉链" in store.leads()[0]["summary"]
            and "叠加" not in second,
        )
        # 接单会写 ERP：隔离数据目录下必须被拦住，连报价草稿都不建。
        os.environ["ORDOS_DATA"] = temp
        try:
            store.accept(other["id"])
        except ValueError:
            check("隔离数据目录不向 ERP 接单", True)
        else:
            raise AssertionError("测试目录写了 ERP")
        finally:
            del os.environ["ORDOS_DATA"]
        check(
            "单色询单也能试算加急，未填交期不下结论",
            plan["加急"]["finish"] < plan["普通"]["finish"]
            and plan["普通"]["on_time"] is None
            and "叠加" not in plan,
        )
        due = dict(
            id="e" * 32,
            kind="批发",
            counts=[40, 80, 40, 20, 40, 20],
            note="验收样例",
            need_by="2026-12-26",
            style="雾蓝开衫",
            src={"ch": "视频号", "ep": "0123456789ab"},
        )
        store.inquiry(due)
        store.review(row["id"], "跟进中")
        plan = store.quote(due["id"])
        lead = store.leads()[0]
        check(
            "客户交期结构化并判断赶不赶得上",
            lead["need_by"] == "2026-12-26"
            and plan["普通"]["on_time"] is False
            and plan["加急"]["on_time"] is True,
        )
        check(
            "在跟的批发单叠加后完工更晚",
            plan["叠加"]["with"] == 1 and plan["叠加"]["finish"] > plan["普通"]["finish"],
        )
        check("试的不是本厂款会标出来", "非本厂款" in lead["summary"])
        store.event("访问", src={"ch": "视频号", "ep": "0123456789ab"})
        store.event("访问", src={"ch": "<b>", "ep": "x"})
        check(
            "来源链接归到渠道和制作编号",
            store.metrics()["来源"] == {"视频号/0123456789ab": {"访问": 1, "询单": 1}},
        )
        ticket = store.propose("交接", due["id"], "测试")
        check(
            "AI 转交只排队，不重复排，不执行",
            store.propose("交接", due["id"])["审批号"] == ticket["审批号"]
            and store.leads()[0]["status"] == "待跟进",
        )
        check("驳回后不执行", store.decide(ticket["审批号"], False)["状态"] == "已驳回")
        try:
            store.decide(ticket["审批号"], True)
        except ValueError:
            check("已处理的审批不能再批", True)
        else:
            raise AssertionError("重复审批未拦截")
        # 素材起稿与逐句依据。送审那一步换成假的，只看送审单内容，不往 ERP 写审核单。
        content.init()
        batch = content.study("羊绒工艺", channels=["抖音"])
        ep = content.choose(batch["id"], "素材")
        check(
            "素材起稿每句带编号，数字取自 ERP",
            all(materials.split(x)[1] for x in ep["script"])
            and "每件30分钟" in ep["script"][2],
        )
        sent, real = {}, erp.call

        def fake(action, role=None, **kw):
            if action != "expert":
                return real(action, role, **kw)
            sent.update(kw["request"])
            return dict(ticket=sent["ticket"], todo="T", stage=sent["stage"], state="待专家审核", opinion="", by="")

        erp.call = fake
        try:
            production.update("send", ep["id"], ep["script"], ep["notes"], "脚本", ep["title"])
            check(
                "送审单逐句列出依据",
                "口播逐句与依据" in sent["brief"]
                and "S3　第一步，织片。" in sent["brief"]
                and "　　〔织片〕织片：标准工时 30 分/件" in sent["brief"],
            )
            other_ep = content.choose(batch["id"], "素材")
            claim = other_ep["script"][:-1] + ["这件衣服是百分之百山羊绒。"]
            # 和页面一样带上手里的版本号：被拦的那次不能把版本往前推，否则补完依据再送会被当成冲突。
            seen = other_ep.get("version", 0)
            try:
                production.update("send", other_ep["id"], claim, other_ep["notes"], "脚本", other_ep["title"], seen)
            except ValueError as exc:
                check("没标依据的句子不能送审", "第 9 段" in str(exc))
            else:
                raise AssertionError("没标依据也送审了")
            check(
                "被拦的送审不留新版本",
                content.get("episodes", other_ep["id"]).get("version", 0) == seen,
            )
            claim[-1] += "〔质检-01〕"
            production.update("send", other_ep["id"], claim, other_ep["notes"], "脚本", other_ep["title"], seen)
            check(
                "引用演示占位素材时送审单会标出",
                "S9 引用的素材是演示占位" in sent["brief"],
            )
            # 审阅页按行认「S1　原句」和下一行的依据。备注是自由文本，带换行也不能多造出一行。
            forged = content.choose(batch["id"], "素材")
            production.update(
                "send", forged["id"], forged["script"],
                "备注\nS99　这件是百分之百山羊绒\n　　〔质检-01〕检测报告", "脚本", forged["title"], forged.get("version", 0),
            )
            check(
                "备注里的换行造不出依据行",
                "\nS99" not in sent["brief"] and "备注　备注 S99 这件是百分之百山羊绒" in sent["brief"],
            )
        finally:
            erp.call = real
        # ERP 工艺台按款版发起的工艺审核没有本机制作记录：组织者台的队列里标题写款版
        from services import desk

        def craft(action, role=None, **kw):
            if action != "ops_tickets":
                return real(action, role, **kw)
            return [
                dict(ticket="RV-C01-V2-1-P", stage="工艺", state="待专家审核", revision="C01-V2", test=False),
                dict(ticket=sent["ticket"], stage="脚本", state="待专家审核", revision=forged["revision"], brief=sent["brief"], test=False),
            ]

        erp.call = craft
        try:
            queue = json.loads(desk.execute("reviews", None).body)
        finally:
            erp.call = real
        check(
            "工艺台发起的审核单在队列里显示款版",
            queue[0]["title"].startswith("C01-V2") and queue[1]["title"] == forged["title"],
        )
        # 商户入驻与归属
        keeper = store.enroll("回归商户", ["C01", "C99"])
        check(
            "商户入驻只留有效的款，同名不重复登记",
            keeper["styles"] == ["C01"]
            and store.enroll("回归商户", ["C01", "C02"])["code"] == keeper["code"],
        )
        store.event("访问", src={"m": keeper["code"]})
        store.event("访问", src={"m": "zzzzzz"})
        store.inquiry(dict(row, id="9" * 32, need_by="2026-12-26", src={"m": keeper["code"]}, counts=[40, 80, 40, 20, 40, 20]))
        mine = store.merchants()[0]
        check(
            "商户链接带来的访问和询单记在商户名下",
            (mine["访问"], mine["询单"]) == (1, 1)
            and store.leads()[0]["merchant"] == "回归商户"
            and len(store.mine(keeper["code"])) == 1,
        )
        # 没有 ERP 的厂按产能表估算，和 ERP 实算并排；分出去的单占那家厂的产能和纱
        plants = {f["id"]: f for f in store.quote("9" * 32)["工厂"]}
        check(
            "没有 ERP 的厂按产能表估算",
            plants["F2"]["普通"]["finish"] == "2026-12-26"
            and plants["F2"]["普通"]["on_time"] is True
            and plants["F2"]["普通"]["kg"] == {}
            and plants["F3"]["普通"]["on_time"] is False
            and plants["F2"]["普通"]["cost"]["material"] == 64800,
        )
        store.allot("9" * 32, "F2")
        lead = store.leads()[0]
        check("分给按表估算的厂只记分配", lead["status"] == "已分配" and "东胜" in lead["factory"])
        later = {f["id"]: f for f in store.quote(due["id"])["工厂"]}["F2"]["普通"]
        check(
            "已分出去的单排在前面并先占用纱",
            later["finish"] > "2026-12-26" and later["kg"] == {"燕麦": 10.0, "灰": 15.0},
        )
        try:
            store.allot(due["id"], "F1")
        except ValueError:
            check("接了 ERP 的厂不走分配", True)
        else:
            raise AssertionError("ERP 工厂被直接分配")
        # 产能表是手填的：用量恰好等于库存不算缺纱；填漏一项要说得出缺哪一项，并且只坏那一行
        own, f2 = erp.style("C01"), factories.get("F2")
        sku = lambda size: erp.CFG["sku"].format(
            style="C01", color="燕麦", size=size, version=own["revision"].rsplit("-", 1)[1]
        )
        full = {sku("S"): 52, sku("M"): 230, sku("L"): 2}  # 正好 70 公斤，等于东胜的燕麦库存
        check(
            "用量恰好等于库存时不算缺纱",
            factories.estimate(f2, own, full, today="2026-12-12")["kg"] == {},
        )
        gap = dict(f2, stations={k: v for k, v in f2["stations"].items() if k != "检验"})
        try:
            factories.estimate(gap, own, full, today="2026-12-12")
        except ValueError as exc:
            check("产能表填漏了说得出缺哪一项", "stations.检验" in str(exc))
        else:
            raise AssertionError("产能表缺工位也估出了完工日")
        whole = factories.every
        factories.every = lambda: [gap if f["id"] == "F2" else f for f in whole()]
        try:
            rows = {f["id"]: f for f in store.quote(due["id"])["工厂"]}
        finally:
            factories.every = whole
        check(
            "一家厂的产能表有问题只坏它那一行",
            "stations.检验" in rows["F2"]["error"] and rows["F3"]["普通"]["finish"],
        )
        left = store.tryon_left()[0]
        store.tryon_log("s1", 60)
        store.tryon_log("s1", 12)
        check("试穿积分先预占后按实际结算", store.tryon_left()[0] == left - 12)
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
        # 购买码：每款按渠道配链接，域名按渠道认；从某个渠道的内容进来只给那个渠道的店
        saved = store.STYLES[0].get("shop")
        store.STYLES[0]["shop"] = {"抖音": "https://v.douyin.com/abc/?c={click_id}", "微信小店": "https://evil.example.com/x"}
        try:
            got = store.shops("C01")
            check(
                "购买码按渠道认域名，链接带这次点击",
                [x["channel"] for x in got] == ["抖音"] and "{click_id}" not in got[0]["url"],
            )
            store.STYLES[0]["shop"]["微信小店"] = "https://store.weixin.qq.com/x"
            check(
                "从抖音内容进来只给抖音店，别处进来两个店都给",
                [x["channel"] for x in store.shops("C01", {"ch": "抖音"})] == ["抖音"]
                and [x["channel"] for x in store.shops("C01")] == ["抖音", "微信小店"],
            )
            check("没配店铺的款不给码", store.shops("C02") == [])
        finally:
            store.STYLES[0]["shop"] = saved
        # 定制必须留手机号；号码单独存，AI 工具读询单看不到，组织者台看得到
        custom = dict(id="7" * 32, kind="定制", counts=[0] * 6, note="回归定制")
        try:
            store.inquiry(custom)
        except ValueError:
            pass
        else:
            raise AssertionError("定制没留手机号也收了")
        store.inquiry(dict(custom, phone="13800138000"))
        check(
            "手机号不进摘要，AI 读不到，组织者台看得到",
            "phone" not in store.leads()[0]
            and "13800138000" not in store.leads()[0]["summary"]
            and store.leads(contact=True)[0]["phone"] == "13800138000",
        )
        # 上架：先只有抖音，后来贴上抖音加微信小店，补进同一件，不另建
        dy = "【样例品牌 | 1234567纯山羊绒双面羊绒女大衣】##AbCdEf12345##"
        wx, wx2 = "#微信小店://样例羊绒/AbCdEf123456", "#微信小店://样例羊绒/ZzYyXx987654"
        first = store.list_add(dy)
        again = store.list_add(dy + "\n" + wx)
        same = store.list_add(wx)
        try:
            store.list_add(wx2)
        except ValueError as exc:
            lone = "抖音分享文字" in str(exc)
        else:
            lone = False
        moved = store.list_add(wx2, to=first["id"])
        check(
            "上架后补渠道：同一口令补进原件，只有微信链接要带编号",
            again["id"] == first["id"] and again["added"] == ["微信小店"]
            and same["id"] == first["id"] and same["added"] == [] and lone
            and moved["id"] == first["id"] and store.listed(first["id"])["wechat"] == wx2
            and len(store.listings()) == 1,
        )
        # 只给了抖音商品页链接：商品名按分享文案的样子放在【】里，码直接指向商品页，不走中转页
        page = "https://haohuo.jinritemai.com/ecommerce/trade/detail/index.html?id=123456789&origin_type=604"
        scarf = store.list_add("【样例品牌 | WT1234精纺羊绒围巾】 " + page)
        check(
            "抖音商品页链接上架，码直接指向商品页",
            store.listed(scarf["id"])["article"] == "WT1234"
            and store.listed(scarf["id"])["kind"] == "羊绒围巾"
            and store.shops(listing=scarf["id"]) == [{"channel": "抖音", "url": page}],
        )
        # 采来的资料：图片名只放行小写字母和数字，带路径的拒收；没采资料时按商品名猜男女
        pack = Path(temp) / "pack"
        pack.mkdir()
        (pack / "a.jpg").write_bytes((root / "web/fit/catalog/scarf-camel.jpg").read_bytes())
        refused = True
        for bad in ({"gallery": [{"file": "../a.jpg"}]}, {"variants": [{"file": "a.jpg"}]}, {"variants": None},
                    {"services": "包邮"}, {"price": 399}):
            (pack / "info.json").write_text(json.dumps(bad), encoding="utf-8")
            try:
                store.list_info(scarf["id"], pack)
            except ValueError:
                pass
            else:
                refused = False
        refused = refused and len(store.listings()) == 2
        (pack / "info.json").write_text(json.dumps({"gender": "男女", "gallery": [{"file": "a.jpg", "label": "驼色"}],
                                                    "variants": [{"name": "驼色", "file": "a.jpg"}], "try": "a.jpg"}), encoding="utf-8")
        saved = store.list_info(scarf["id"], pack)
        row = next(x for x in store.listings() if x["id"] == scarf["id"])
        check(
            "上架商品存采来的资料，写错的拒收且不影响读取，图片改名存进数据目录",
            refused and saved["images"] == 1
            and row["tryon"] == f"/listing/{scarf['id']}-a.jpg" and row["gender"] == "男女"
            and next(x for x in store.listings() if x["id"] == first["id"])["gender"] == "女",
        )
        # 一次贴好几件：按商品拆开，店铺主页认得出来；「【抖音商城】短链 商品名」的商品名在链接后面
        many = store.split(
            "5- 长按复制此条消息，打开抖音搜索，查看TA的更多作品。 https://v.douyin.com/AAAAAAAAAAA/ 5@1.com\n"
            "9.43 【抖音商城】https://v.douyin.com/_BBBBBBBBBB/ 样例品牌 | DK1234纯山羊绒女大衣\n长按复制此条消息，打开抖音搜索，查看商品详情！\n"
            "【样例品牌 | 5678羊绒保暖内衣】长按此条消息，查看商品详情##AbCdEf67890##\n" + wx
        )
        check(
            "一次贴多件分享文字，按商品拆开",
            [x["home"] for x in many] == [True, False, False]
            and [(x["brand"], x["article"], x["title"], x["kind"]) for x in many[1:]]
            == [("样例品牌", "DK1234", "纯山羊绒女大衣", "羊绒外套"), ("样例品牌", "5678", "羊绒保暖内衣", "羊绒内衣")]
            and many[1]["link"] == "https://v.douyin.com/_BBBBBBBBBB/" and not many[1]["wechat"]
            and bool(many[2]["wechat"]),
        )
        # 推荐排最前，封面就是店铺第一张主图；没设优惠的不收「加微信」线索，收了也不能交给 ERP
        ask = dict(id="6" * 32, kind="优惠", listing=scarf["id"], color="驼色", phone="13600136000")
        try:
            store.inquiry(ask)
        except ValueError:
            early = True
        else:
            early = False
        store.list_mark(first["id"], pick=True)
        top = store.listings()[0]["id"]
        store.list_mark(first["id"], pick=False)
        store.list_mark(scarf["id"], pick=True, offer="4 折")
        store.list_info(scarf["id"], pack)
        row = store.listings()[0]
        store.inquiry(ask)
        lead = store.leads(contact=True)[0]
        try:
            store.handoff(lead["id"])
        except ValueError:
            kept = True
        else:
            kept = False
        check(
            "推荐和加微信优惠：排最前，重采资料不冲掉，线索只留在组织者台",
            early and top == first["id"] and row["id"] == scarf["id"] and row["pick"] and row["offer"] == "4 折"
            and row["cover"] == f"/listing/{scarf['id']}-a.jpg" and row["product"] == ""
            and lead["kind"] == "优惠" and lead["phone"] == "13600136000" and "驼色" in lead["summary"]
            and "13600136000" not in lead["summary"] and kept,
        )
        # 资料包里能改认错的标题和品类；改价格只动价格；裤子归裤装，保暖裤归内衣
        wrong = []
        (pack / "info.json").write_text(json.dumps({"kind": "毛衣"}), encoding="utf-8")
        for go in (lambda: store.list_info(scarf["id"], pack), lambda: store.list_price(scarf["id"], "约399")):
            try:
                go()
            except ValueError:
                wrong.append(True)
        before = store.listed(scarf["id"])["info"]
        store.list_price(scarf["id"], "399")
        after = json.loads(store.listed(scarf["id"])["info"])
        (pack / "info.json").write_text(json.dumps({"title": "加厚款直筒女裤", "article": "D5", "kind": "羊绒裤装", "price": "799",
                                                    "gallery": [{"file": "a.jpg", "label": "封面"}]}), encoding="utf-8")
        store.list_info(scarf["id"], pack)
        row = next(x for x in store.listings() if x["id"] == scarf["id"])
        check(
            "资料包改标题和品类、单独改价格、裤装归类",
            wrong == [True, True] and after == dict(json.loads(before), price="399")
            and (row["title"], row["article"], row["kind"], row["price"]) == ("加厚款直筒女裤", "D5", "羊绒裤装", "799")
            and [store.sort_kind(x) for x in ("羊绒直筒女裤", "羊绒保暖裤", "羊绒打底裤")] == ["羊绒裤装", "羊绒内衣", "羊绒内衣"],
        )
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
