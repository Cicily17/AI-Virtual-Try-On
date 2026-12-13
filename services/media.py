import json, subprocess, sqlite3, sys, os
from pathlib import Path
from .erp import ROOT

DATA = ROOT / "var" / "research"
WB = ROOT.parent / "viral-video-watch/scripts/wb.py"
NICHE = "绒序·羊绒"


def wb(*args):
    p = subprocess.run(
        [sys.executable, "-B", str(WB), "--data", str(DATA), *args],
        capture_output=True,
        text=True,
        timeout=600,
    )
    if p.returncode:
        raise RuntimeError("媒体任务失败，请检查预算和配置：" + args[0])
    return json.loads(p.stdout or "{}")


def init():
    DATA.mkdir(parents=True, exist_ok=True)
    if (
        not (DATA / "workbench.db").exists()
        or not sqlite3.connect(DATA / "workbench.db")
        .execute("select id from niches where name=?", (NICHE,))
        .fetchone()
    ):
        wb(
            "niche",
            "add",
            "--name",
            NICHE,
            "--core",
            "羊绒衫,羊绒,鄂尔多斯",
            "--budget",
            "0.50",
        )
    with sqlite3.connect(DATA / "workbench.db") as con:
        if not con.execute("select count(*) from keywords").fetchone()[0]:
            wb(
                "kw",
                "add",
                "--niche",
                NICHE,
                "羊绒衫",
                "羊绒通勤",
                "鄂尔多斯羊绒",
                "羊绒叠穿",
            )


def research(stage="线索", vid=0, live=False):
    if stage == "线索":
        raw = json.loads((ROOT / "assets/羊绒素材线索.json").read_text())
        return dict(
            来源="视频号历史素材，仅有文案、无互动和销量",
            线索=[
                dict(编号=i + 1, 作者=r["author"], 日期=r["date"], 文案=r["text"][:140])
                for i, r in enumerate(raw)
            ],
        )
    if stage == "拆解":
        if vid < 1:
            raise ValueError("请给出素材编号")
        item = next((x for x in snapshot()["videos"] if x["vid"] == vid), None)
        if not item or not item.get("analysis"):
            return {"编号": vid, "状态": "暂无实采拆解，不能用模板替代"}
        return item
    init()
    if stage in ("video", "account", "angle", "product", "patterns"):
        return wb(
            "board",
            "--niche",
            NICHE,
            "--type",
            stage,
            "--limit",
            "10",
            "--no-save",
            "--json",
        )
    if stage in ("估价", "更新"):
        if live and os.getenv("ORDOS_MEDIA_LIVE") != "1":
            raise ValueError("未授权计费")
        return wb(
            "auto",
            "--niche",
            NICHE,
            "--json",
            "--max-spend",
            "0.50",
            *(() if live else ("--dry-run",)),
        )
    if stage == "深拆队列":
        return wb("teardown", "queue", "--niche", NICHE, "--json")
    raise ValueError("未知调研环节")


def snapshot():
    """Use the upstream judge directly, scoped to the competition DB. Never trigger a purchase."""
    import contextlib

    if str(WB.parent) not in sys.path:
        sys.path.insert(0, str(WB.parent))
    from workbench import judge, teardown

    init()
    with contextlib.closing(
        sqlite3.connect((DATA / "workbench.db").as_uri() + "?mode=ro", uri=True)
    ) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")
        niche = conn.execute("select * from niches where name=?", (NICHE,)).fetchone()
        n = niche["id"]
        result = judge.compute(conn, niche)
        videos = judge.board_videos(result, limit=50)
        for v in videos:
            for k in ("cover_url", "account_id", "share_url", "wx_id"):
                v.pop(k, None)
            deep = teardown.get_card(conn, n, v["vid"])
            if deep and deep["card"]:
                data = deep["materials"]
                v["analysis"] = deep["card"]
                v["transcript"] = data["transcript"] or []
                v["responses"] = [
                    dict(text=c["text"], likes=c["likes"]) for c in data["comments"]
                ]
        accounts = judge.board_accounts(conn, niche, result)
        for account in accounts:
            account.pop("account_id", None)
        total = conn.execute(
            "select count(*) from niche_videos where niche_id=?", (n,)
        ).fetchone()[0]
        at, cost = conn.execute(
            "select max(ts),sum(amount) from api_calls where niche_id=?", (n,)
        ).fetchone()
        return dict(
            total=total,
            at=at,
            amount=round(cost or 0, 4),
            videos=videos,
            accounts=accounts,
            products=judge.board_products(result)[:8],
            angles=judge.board_angles(result)[:8],
            patterns=teardown.patterns(conn, niche, result),
        )
