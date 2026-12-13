from mcp.server.fastmcp import FastMCP
from cashmere import topics, route, root, sample

import sys

sys.path.insert(0, str(root.parent))
from services import tools, erp

server = FastMCP("ordos-mock")


@server.tool()
def discover_topics() -> dict:
    """模拟视频号选题，按同款有指标的独立账号覆盖排序。互动不代表销量。"""
    return {"款版": sample["style"], "模拟榜": topics()}


@server.tool()
def tryon_next(kind: str, channel: str) -> dict:
    """模拟试穿后的下一步。类型取零售、批发、商家定制，渠道取微信小店或抖音。不会创建单据。"""
    return {"款版": sample["style"], "模拟路径": route(kind, channel)}


@server.tool()
def pattern_status() -> dict:
    """检查样版文件是否存在，不推断已通过生产审核。"""
    rev = erp.call("revision", revision=erp.CFG["revision"])
    return {
        "款版": rev["revision"],
        "ERP": rev,
        "M码文件": [f.name for f in sorted((root / "C01").glob("C01-M.*"))],
        "模拟状态": "已封样" if rev["sealed"] else "未封样，禁止下达生产",
        "下一步": rev.get("next", ""),
    }


@server.tool()
def preview_capacity(rfq: str, expedited: bool = False) -> dict:
    """RFQ-01 补货，RFQ-02 大宗，都按 ERP 当前台账试算。加急假设采购从5天缩至2天。仅模拟完工，未含运输、打样。"""
    if rfq not in erp.CFG["rfq"]:
        raise ValueError("未知询单")
    need_by = erp.CFG["need_by"]
    row = erp.plan(
        erp.CFG["rfq"][rfq], erp.CFG["colors"] if expedited else (), need_by
    )
    return {
        **row,
        "询单": rfq,
        "款版": row["revision"],
        "模拟": True,
        "基准日": row["as_of"],
        "要货日": need_by,
        "建议工单": [{"物料": k, "数量": v} for k, v in row["orders"].items()],
        "结论": ("赶得上检验日期，" if row["on_time"] else "赶不上，")
        + row["finish"]
        + " 完工，不含打样、运输",
        "新购kg": {k.split("-纱-")[-1]: v for k, v in row["kg"].items()},
    }


@server.tool()
def media_evidence() -> dict:
    """只读本机 viral-video-watch 羊绒赛道，返回近七天角度与视频编号。近七天没有样本时改给最近一次采集并注明日期。未采集时明确缺数。"""
    import sqlite3
    from contextlib import closing
    from workbench import judge

    from services.media import DATA

    out = {
        "来源": "viral-video-watch/workbench.db",
        "近七天": [],
        "最近一次采集": [],
        "已检查": [],
    }
    for source, path in [
        ("原库", root.parents[1] / "viral-video-watch/data/workbench.db"),
        ("比赛库", DATA / "workbench.db"),
    ]:
        if not path.exists():
            continue
        out["已检查"].append(source)
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as c:
            c.row_factory = sqlite3.Row
            niches = c.execute(
                "SELECT * FROM niches WHERE name LIKE '%羊绒%'"
            ).fetchall()

            for niche in niches:
                result = judge.compute(c, niche)
                measured = [v for v in result["videos"] if v["has_metrics"]]
                result["videos"] = [v for v in measured if v["age_h"] <= 168]
                if measured and not result["videos"]:
                    # 样本已超过七天：照实给出最近一次采集，不冒充近七天。
                    groups = {}
                    for v in measured:
                        if v.get("angle") and v["selling"] != "否":
                            groups.setdefault(v["angle"], []).append(v)
                    for name, vs in sorted(
                        groups.items(),
                        key=lambda kv: -len({v["account_key"] for v in kv[1]}),
                    )[:5]:
                        out["最近一次采集"].append(
                            dict(
                                库=source,
                                赛道=niche["name"],
                                角度=name,
                                账号数=len({v["account_key"] for v in vs}),
                                视频编号=[v["vid"] for v in vs][:8],
                                发布日期=min(v["published_at"] for v in vs)[:10]
                                + " 至 "
                                + max(v["published_at"] for v in vs)[:10],
                                指标采集于=max(v["taken_at"] for v in vs)[:10],
                            )
                        )
                for row in judge.board_angles(result)[:5]:
                    ids = [
                        v["vid"]
                        for v in result["videos"]
                        if v["angle"] == row["name"] and v["selling"] != "否"
                    ]
                    out["近七天"].append(
                        dict(
                            库=source,
                            赛道=niche["name"],
                            角度=row["name"],
                            账号数=row["accounts_7d"],
                            视频编号=ids[:8],
                        )
                    )
    return dict(
        out,
        状态="有互动样本，非销量"
        if out["近七天"]
        else "近七天缺少有效样本；下列为更早的采集，只有单次快照，非销量、非趋势"
        if out["最近一次采集"]
        else "近七天缺少有效样本",
    )


tools.register(server)

if __name__ == "__main__":
    server.run()
