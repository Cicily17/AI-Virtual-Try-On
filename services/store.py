from .erp import ROOT, call
from pathlib import Path
import sqlite3, os, uuid, json, csv, re, subprocess
from urllib.parse import urlsplit
from contextlib import contextmanager

DATA = Path(os.getenv("ORDOS_DATA", ROOT / "var/store"))


@contextmanager
def db():
    DATA.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DATA / "shop.db", timeout=10)
    try:
        c.executescript(
            """create table if not exists events(id text primary key,kind text,channel text,created text default current_timestamp);
        create table if not exists leads(id text primary key,kind text,summary text,status text,created text default current_timestamp);
        create table if not exists sales(channel text,order_id text,click text,paid integer,refund integer,primary key(channel,order_id));"""
        )
        with c:
            yield c
    finally:
        c.close()


def shop(channel):
    url = os.environ.get(
        {"抖音": "ORDOS_DOUYIN_URL", "微信小店": "ORDOS_WECHAT_URL"}[channel], ""
    )
    parsed = urlsplit(url)
    domains = (
        ("douyin.com", "jinritemai.com")
        if channel == "抖音"
        else ("weixin.qq.com", "weixinbridge.com", "wxaurl.cn")
    )
    if (
        parsed.scheme == "https"
        and parsed.hostname
        and any(
            parsed.hostname == d or parsed.hostname.endswith("." + d) for d in domains
        )
    ):
        return url
    return ""


def event(kind, channel="试衣间"):
    if kind not in ("访问", "回放", "试穿完成", "商品点击"):
        raise ValueError()
    ident = uuid.uuid4().hex
    with db() as c:
        c.execute(
            "insert into events(id,kind,channel) values(?,?,?)", (ident, kind, channel)
        )
    return ident


def inquiry(data):
    ident = data["id"]
    if not re.fullmatch("[a-f0-9]{32}", ident):
        raise ValueError()
    kind = data["kind"]
    note = data["note"].strip()
    if not 1 <= len(note) <= 140:
        raise ValueError()
    counts = data["counts"]
    if len(counts) != 6 or any(type(n) != int or not 0 <= n <= 9999 for n in counts):
        raise ValueError()
    if kind == "批发" and sum(counts):
        summary = (
            f"批发 {sum(counts)} 件，S/M/L 燕麦 {counts[:3]} 灰 {counts[3:]}，" + note
        )
    elif kind == "定制":
        summary = "待版师复核，定制意向 " + note
    else:
        raise ValueError()
    with db() as c:
        c.execute(
            "insert or ignore into leads(id,kind,summary,status) values(?,?,?,?)",
            (ident, kind, summary, "待跟进"),
        )
        if (
            c.execute("select summary from leads where id=?", (ident,)).fetchone()[0]
            != summary
        ):
            raise ValueError()
        c.execute("create table if not exists demand(id text primary key, counts text)")
        if kind == "批发":
            c.execute(
                "insert or ignore into demand values(?,?)", (ident, json.dumps(counts))
            )
    return ident


def quote(ident):
    with db() as c:
        c.execute("create table if not exists demand(id text primary key, counts text)")
        data = c.execute("select counts from demand where id=?", (ident,)).fetchone()
        if not data:
            raise ValueError("仅支持有数量矩阵的新版批发询单")
    return {
        key: call("capacity", request=json.loads(data[0]), early=early)
        for key, early in [("普通", []), ("加急", ["燕麦", "灰"])]
    }


def review(ident, status):
    if status not in ("跟进中", "已处理"):
        raise ValueError()
    with db() as c:
        if not c.execute(
            "update leads set status=? where id=?", (status, ident)
        ).rowcount:
            raise ValueError()
    return {"状态": status}


def leads():
    with db() as c:
        return [
            dict(zip(["id", "kind", "summary", "status", "created"], r))
            for r in c.execute("select * from leads order by rowid desc limit 25")
        ]


def handoff(ident):
    with db() as c:
        summary = c.execute("select summary from leads where id=?", (ident,)).fetchone()
        if not summary:
            raise ValueError()
    result = call("lead", role="sales", request={"id": ident, "summary": summary[0]})
    review(ident, "跟进中")
    return result


def ingest(path):
    with db() as c, open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            ch = r["channel"]
            pay, refund = int(r["paid_fen"]), int(r["refund_fen"])
            if (
                ch not in ("抖音", "微信小店")
                or not 0 <= refund <= pay
                or not r["order_id"]
                or r["style"] != "C01-V1"
            ):
                raise ValueError("无效订单")
            c.execute(
                "insert or replace into sales values(?,?,?,?,?)",
                (ch, r["order_id"], r["click_id"], pay, refund),
            )


def metrics():
    with db() as c:
        revenue, n = c.execute(
            "select coalesce(sum(paid-refund),0),count(*) from sales"
        ).fetchone()
        linked = c.execute(
            "select count(*) from sales s join events e on s.click=e.id and s.channel=e.channel where e.kind='商品点击'"
        ).fetchone()[0]
        return dict(
            款版="C01-V1",
            事件次数=dict(c.execute("select kind,count(*) from events group by kind")),
            询单=dict(c.execute("select kind,count(*) from leads group by kind")),
            已导入订单=n,
            已归因=linked,
            未归因=n - linked,
            净成交元=revenue / 100,
        )


def report():
    base = call("capacity")
    fast = call("capacity", early=["燕麦", "灰"])
    m = metrics()
    lines = [
        "绒序    /    经营与交期复核",
        "C01-V1    ·    青川样厂模拟订单    ·    内部草稿",
        "",
        "一    销售复核    RFQ-01",
        f"数量 {sum(base['orders'].values())} 件。补购纱线 "
        + "、".join(f"{k} {v} kg" for k, v in base["kg"].items()),
        f"正常完工 {base['finish']}，两色加急 {fast['finish']}。不含打样和运输。",
        "封样状态    " + ("已封样" if base["sealed"] else "未封样，禁止放行"),
        "",
        "二    试衣与渠道",
        "本机累计，试穿回放、商品点击均不计作支付。",
        *[str(k) + "    " + str(v) for k, v in m.items()],
        "",
        "三    待办",
        "采购核实两色到料。版师核实样衣。销售另行确认到货时间。",
    ]
    DATA.mkdir(parents=True, exist_ok=True)
    dest = DATA / "绒序经营简报.docx"
    subprocess.run(
        [
            "textutil",
            "-convert",
            "docx",
            "-stdin",
            "-format",
            "txt",
            "-encoding",
            "UTF-8",
            "-output",
            str(dest),
        ],
        input="\n".join(lines),
        text=True,
        check=True,
    )
    return dest
