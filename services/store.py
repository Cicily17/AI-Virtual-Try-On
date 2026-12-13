from .erp import ROOT, CFG, call, plan, matrix, asof, skus
from pathlib import Path
import sqlite3, os, uuid, json, csv, re, subprocess, datetime, threading, time
from urllib.parse import urlsplit
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor

DATA = Path(os.getenv("ORDOS_DATA", ROOT / "var/store"))
# 可归因的来源渠道。链接形如 /?ch=视频号&ep=<制作编号>。
PLATFORMS = ("视频号", "抖音", "小红书", "B站", "微博", "知乎", "微信小店", "线下")
SCHEMA = """create table if not exists events(id text primary key,kind text,channel text,created text default current_timestamp);
create table if not exists leads(id text primary key,kind text,summary text,status text,created text default current_timestamp);
create table if not exists sales(channel text,order_id text,click text,paid integer,refund integer,primary key(channel,order_id));
create table if not exists demand(id text primary key, counts text);
create table if not exists approvals(id integer primary key autoincrement,action text,target text,note text,status text default '待批',result text,created text default current_timestamp);
create table if not exists tryon(session text primary key,day text,points integer);"""
# 只在表尾加列，旧进程按列名写入不受影响。
COLUMNS = (("events", "source"), ("leads", "source"), ("leads", "need_by"))
ready = set()
opening = threading.Lock()
# 审批执行超过这么久仍未结束，视为进程中断，允许重新处理（ERP 调用自身 55 秒超时）。
STALE = 120


@contextmanager
def db():
    DATA.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DATA / "shop.db", timeout=10)
    try:
        if DATA not in ready:
            with opening:
                c.executescript(SCHEMA)
                for table, column in COLUMNS:
                    if column not in [r[1] for r in c.execute(f"pragma table_info({table})")]:
                        try:
                            c.execute(f"alter table {table} add column {column} text")
                        except sqlite3.OperationalError as exc:
                            # 另一个进程刚好同时加了这一列。
                            if "duplicate column" not in str(exc):
                                raise
                ready.add(DATA)
        with c:
            yield c
    finally:
        c.close()


def clock():
    """样厂所在时区的真实日期，不跟本机时区走。"""
    zone = datetime.timezone(datetime.timedelta(hours=8))
    return datetime.datetime.now(zone).date().isoformat()


def today():
    """业务基准日：复测时可用 ORDOS_ASOF 固定，否则就是样厂当天。"""
    return asof() or clock()


def source(src):
    """来源只认白名单渠道和制作编号，其余一律当作没有来源。"""
    if not isinstance(src, dict) or src.get("ch") not in PLATFORMS:
        return ""
    ep = src.get("ep") or ""
    return src["ch"] + ("/" + ep if re.fullmatch("[a-f0-9]{12}", str(ep)) else "")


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


def event(kind, channel="试衣间", src=None):
    if kind not in ("访问", "回放", "试穿完成", "商品点击"):
        raise ValueError()
    ident = uuid.uuid4().hex
    with db() as c:
        c.execute(
            "insert into events(id,kind,channel,source) values(?,?,?,?)",
            (ident, kind, channel, source(src)),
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
    colors, sizes = CFG["colors"], CFG["sizes"]
    if len(counts) != len(colors) * len(sizes) or any(
        type(n) != int or not 0 <= n <= 9999 for n in counts
    ):
        raise ValueError()
    need_by = data.get("need_by") or ""
    if need_by and (
        len(need_by) != 10 or datetime.date.fromisoformat(need_by).isoformat() != need_by
    ):
        raise ValueError()
    # 顾客当时选中的衣服不是本厂款时如实记下，避免把别的款当成本厂款报价。
    style = str(data.get("style") or "").strip()[:20]
    other = (
        f"【试衣时选的是「{style}」，非本厂款，仅作参考】"
        if style and CFG["style"] not in style and CFG["style_name"] not in style
        else ""
    )
    if kind == "批发" and sum(counts):
        n = len(sizes)
        rows = " ".join(f"{c} {counts[i * n:(i + 1) * n]}" for i, c in enumerate(colors))
        summary = (
            f"批发 {sum(counts)} 件，{'/'.join(sizes)} {rows}，"
            + (f"期望交期 {need_by}，" if need_by else "")
            + note
            + other
        )
    elif kind == "定制":
        summary = "待版师复核，定制意向 " + note + other
    else:
        raise ValueError()
    with db() as c:
        c.execute(
            "insert or ignore into leads(id,kind,summary,status,source,need_by) values(?,?,?,?,?,?)",
            (ident, kind, summary, "待跟进", source(data.get("src")), need_by),
        )
        if (
            c.execute("select summary from leads where id=?", (ident,)).fetchone()[0]
            != summary
        ):
            raise ValueError()
        if kind == "批发":
            c.execute(
                "insert or ignore into demand(id,counts) values(?,?)",
                (ident, json.dumps({k: v for k, v in matrix(counts).items() if v})),
            )
    return ident


def codes(raw):
    """旧询单存的是六个数，新询单存 {成品料号: 件数}。"""
    data = json.loads(raw)
    return data if isinstance(data, dict) else {k: v for k, v in matrix(data).items() if v}


def quote(ident):
    with db() as c:
        row = c.execute(
            "select d.counts,l.need_by from demand d join leads l on l.id=d.id where d.id=?",
            (ident,),
        ).fetchone()
        if not row:
            raise ValueError("仅支持有数量矩阵的新版批发询单")
        rows = c.execute(
            "select d.counts from demand d join leads l on l.id=d.id where l.status='跟进中' and l.id<>?",
            (ident,),
        ).fetchall()
    mine, need_by = codes(row[0]), row[1] or None
    # 换款之前留下的旧单料号对不上当前款，不参与叠加，也不拖垮这次试算。
    current, others = set(skus()), []
    for r in rows:
        try:
            other = codes(r[0])
        except ValueError:
            continue
        if set(other) <= current:
            others.append(other)
    jobs = {"普通": (mine, ()), "加急": (mine, CFG["colors"])}
    if others:
        # 已交给销售在跟的批发单会一起占产能，叠起来再算一遍这张单排在最后的完工日。
        total = dict(mine)
        for other in others:
            for code, n in other.items():
                total[code] = total.get(code, 0) + n
        jobs["叠加"] = (total, ())
    with ThreadPoolExecutor(len(jobs)) as pool:
        futures = {
            key: pool.submit(plan, counts, early, need_by)
            for key, (counts, early) in jobs.items()
        }
        result = {key: f.result() for key, f in futures.items()}
    if others:
        result["叠加"]["with"] = len(others)
    return result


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
    keys = ["id", "kind", "summary", "status", "created", "source", "need_by"]
    with db() as c:
        return [
            dict(zip(keys, r))
            for r in c.execute(
                f"select {','.join(keys)} from leads order by rowid desc limit 25"
            )
        ]


def handoff(ident):
    """批发交销售并在 ERP 建报价草稿，定制交版师。重复转交返回原待办。"""
    with db() as c:
        row = c.execute(
            "select kind,summary,need_by from leads where id=?", (ident,)
        ).fetchone()
        if not row:
            raise ValueError("没有这条询单")
        demand = c.execute("select counts from demand where id=?", (ident,)).fetchone()
    kind, summary, need_by = row
    request = {"id": ident, "summary": summary, "kind": kind}
    if demand:
        request.update(matrix=codes(demand[0]), need_by=need_by or "")
    desk = "版师" if kind == "定制" else "销售"
    result = call(
        "lead",
        role="designer" if kind == "定制" else "sales",
        revision=CFG["revision"],
        quotation=CFG["quotation"],
        request=request,
    )
    with db() as c:
        # 只把待跟进的往前推，已处理的不被重复转交打回。
        c.execute("update leads set status='跟进中' where id=? and status='待跟进'", (ident,))
    return dict(result, 岗位=desk)


def propose(action, target="", note=""):
    """AI 只能把写操作排进待批队列，由人在经营工作台批准后才执行。"""
    if action not in ("交接", "跟催"):
        raise ValueError()
    with db() as c:
        if action == "交接" and not c.execute(
            "select 1 from leads where id=?", (target,)
        ).fetchone():
            raise ValueError("没有这条询单")
        row = c.execute(
            "select id from approvals where action=? and target=? and status='待批'",
            (action, target),
        ).fetchone()
        ident = (
            row[0]
            if row
            else c.execute(
                "insert into approvals(action,target,note) values(?,?,?)",
                (action, target, str(note)[:140]),
            ).lastrowid
        )
    return {
        "状态": "已排入人工待批，批准前不会执行",
        "审批号": ident,
        "去处": "经营工作台 · 待批事项",
    }


def approvals():
    keys = ["id", "action", "target", "note", "status", "result", "created"]
    with db() as c:
        rows = [
            dict(zip(keys, r))
            for r in c.execute(
                "select id,action,target,note,status,result,datetime(created,'+8 hours') from approvals order by id desc limit 20"
            )
        ]
    for r in rows:
        # 执行到一半进程被中断的，重新放回待批，可以再批或驳回。
        if r["status"] == "执行中" and stale(r["result"]):
            r.update(status="待批", result="")
    return rows


def stale(started):
    try:
        return time.time() - float(started) > STALE
    except (TypeError, ValueError):
        return True


def decide(ident, ok):
    def mark(status, result=""):
        with db() as c:
            c.execute(
                "update approvals set status=?,result=? where id=?",
                (status, result, ident),
            )

    with db() as c:
        row = c.execute(
            "select action,target,status,result from approvals where id=?", (ident,)
        ).fetchone()
        # 先占位并记下开始时间，避免连点两次重复执行。
        if (
            not row
            or not (row[2] == "待批" or (row[2] == "执行中" and stale(row[3])))
            or not c.execute(
                "update approvals set status='执行中',result=? where id=? and status=?",
                (str(time.time()), ident, row[2]),
            ).rowcount
        ):
            raise ValueError("这条审批已处理或不存在")
    if not ok:
        mark("已驳回")
        return {"状态": "已驳回"}
    try:
        result = handoff(row[1]) if row[0] == "交接" else call("chase")
    except Exception:
        mark("待批")
        raise
    mark("已批准", json.dumps(result, ensure_ascii=False, default=str)[:400])
    return {"状态": "已批准", "结果": result}


def tryon_budget():
    return int(os.getenv("ORDOS_TRYON_BUDGET") or CFG.get("tryon_budget", 600))


def tryon_left():
    """当天还能开通的实时试穿积分。只按真实日期算，不跟复测基准日走。"""
    day = clock()
    with db() as c:
        used = c.execute(
            "select coalesce(sum(points),0) from tryon where day=?", (day,)
        ).fetchone()[0]
    return tryon_budget() - used, day


def tryon_log(session, points):
    """开通时按上限预占，结束后按平台回报的实际消耗改写。"""
    day = tryon_left()[1]
    with db() as c:
        c.execute(
            "insert into tryon(session,day,points) values(?,?,?) on conflict(session) do update set points=excluded.points",
            (session, day, int(points)),
        )


def ingest(path):
    with db() as c, open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            ch = r["channel"]
            pay, refund = int(r["paid_fen"]), int(r["refund_fen"])
            if (
                ch not in ("抖音", "微信小店")
                or not 0 <= refund <= pay
                or not r["order_id"]
                or r["style"] != CFG["revision"]
            ):
                raise ValueError("无效订单")
            c.execute(
                "insert or replace into sales values(?,?,?,?,?)",
                (ch, r["order_id"], r["click_id"], pay, refund),
            )


def metrics():
    left = tryon_left()[0]
    with db() as c:
        revenue, n = c.execute(
            "select coalesce(sum(paid-refund),0),count(*) from sales"
        ).fetchone()
        linked = c.execute(
            "select count(*) from sales s join events e on s.click=e.id and s.channel=e.channel where e.kind='商品点击'"
        ).fetchone()[0]
        # 按来源链接分开数：哪条内容带来了访问、试穿和询单。
        origin = {}
        for src, kind, count in c.execute(
            "select source,kind,count(*) from events where coalesce(source,'')<>'' group by 1,2"
        ):
            origin.setdefault(src, {})[kind] = count
        for src, count in c.execute(
            "select source,count(*) from leads where coalesce(source,'')<>'' group by 1"
        ):
            origin.setdefault(src, {})["询单"] = count
        return dict(
            款版=CFG["revision"],
            基准日=today(),
            事件次数=dict(c.execute("select kind,count(*) from events group by kind")),
            询单=dict(c.execute("select kind,count(*) from leads group by kind")),
            来源=origin,
            今日试穿积分余量=left,
            已导入订单=n,
            已归因=linked,
            未归因=n - linked,
            净成交元=revenue / 100,
        )


def report():
    with ThreadPoolExecutor(2) as pool:
        jobs = [
            pool.submit(plan, None, early, CFG["need_by"])
            for early in ((), CFG["colors"])
        ]
        base, fast = [j.result() for j in jobs]
    m = metrics()
    lines = [
        "绒序    /    经营与交期复核",
        f"{CFG['revision']}    ·    {CFG['factory']}模拟订单    ·    内部草稿",
        "",
        "一    销售复核    RFQ-01",
        f"基准日 {base['as_of']}，客户期望 {CFG['need_by']}。数量 {sum(base['orders'].values())} 件。补购纱线 "
        + "、".join(f"{k} {v} kg" for k, v in base["kg"].items()),
        f"正常完工 {base['finish']}，{len(CFG['colors'])} 色加急 {fast['finish']}。不含打样和运输。",
        "封样状态    " + ("已封样" if base["sealed"] else "未封样，禁止放行"),
        "",
        "二    试衣与渠道",
        "本机累计，试穿回放、商品点击均不计作支付。",
        *[str(k) + "    " + str(v) for k, v in m.items()],
        "",
        "三    待办",
        "采购核实各色到料。版师核实样衣。销售另行确认到货时间。",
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
