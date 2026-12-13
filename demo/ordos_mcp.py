from mcp.server.fastmcp import FastMCP
from cashmere import topics, route, simulate, root, sample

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
    rev = erp.call("revision")
    return {
        "款版": rev["revision"],
        "ERP": rev,
        "M码文件": [f.name for f in sorted((root / "C01").glob("C01-M.*"))],
        "模拟状态": "已封样" if rev["sealed"] else "未封样，禁止下达生产",
    }


@server.tool()
def preview_capacity(rfq: str, expedited: bool = False) -> dict:
    """RFQ-01 补货，RFQ-02 大宗。加急假设采购从5天缩至2天。仅模拟完工，未含运输、打样。"""
    if rfq == "RFQ-01":
        row = erp.call("capacity", early=["燕麦", "灰"] if expedited else [])
        return {
            **row,
            "询单": rfq,
            "款版": row["revision"],
            "模拟": True,
            "建议工单": [{"物料": k, "数量": v} for k, v in row["orders"].items()],
            "结论": (
                "赶得上检验日期，" if row["finish"] <= "2026-12-26" else "赶不上，"
            )
            + row["finish"]
            + " 完工，不含打样、运输",
            "新购kg": {k.removeprefix("C01-纱-"): v for k, v in row["kg"].items()},
        }
    return simulate(rfq, expedited)


@server.tool()
def media_evidence() -> dict:
    """只读本机 viral-video-watch 羊绒赛道，返回近七天角度与视频编号。未采集时明确缺数。"""
    import sqlite3
    from contextlib import closing
    from workbench import judge

    from services.media import DATA

    out = {"来源": "viral-video-watch/workbench.db", "近七天": [], "已检查": []}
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
                result["videos"] = [
                    v
                    for v in result["videos"]
                    if v["has_metrics"] and v["age_h"] <= 168
                ]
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
        out, 状态="有互动样本，非销量" if out["近七天"] else "近七天缺少有效样本"
    )


tools.register(server)

if __name__ == "__main__":
    server.run()
