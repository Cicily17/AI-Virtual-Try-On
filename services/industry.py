"""行业知识版本。平台审核后发布，商户只选编号；制作保留使用时的快照。"""
import datetime
import json
import re
from urllib.parse import urlparse

from . import content, store
from .erp import ROOT

BUILTIN = ROOT / "assets/industries"
KEY = re.compile(r"[a-z0-9][a-z0-9._-]{0,47}")
TIERS = ("样本线索", "待验证", "待补资料", "访谈线索")
TYPES = (
    "公开资料",
    "内容样本",
    "监督抽查",
    "评论检索",
    "店铺盘点",
    "外部问卷",
    "真人访谈",
    "AI 模拟",
    "账号复盘",
)


def check(ok, message="请核对研究包格式"):
    if not ok:
        raise ValueError(message)


def validate(p):
    """限制公开字段和来源，拒绝上传额外内部数据。"""

    def fields(x, names, others=""):
        check(
            isinstance(x, dict) and set(x) == set((names + " " + others).split()),
            "字段不完整或有多余字段，请按下载的研究包填写",
        )
        for k in names.split():
            check(
                isinstance(x[k], str) and 0 < len(x[k].strip()) <= 1200, f"请检查 {k}"
            )
            if k in ("id", "version"):
                check(
                    KEY.fullmatch(x[k]),
                    "编号和版本只用小写字母、数字、点、横线或下划线",
                )
            if k == "date":
                datetime.date.fromisoformat(x[k])

    def many(xs, n=100, empty=False):
        check(
            isinstance(xs, list) and (empty or xs) and len(xs) <= n, "列表长度不合要求"
        )
        return xs

    def strings(xs):
        check(all(isinstance(x, str) and 0 < len(x.strip()) <= 48 for x in many(xs)))
        check(len(xs) == len(set(xs)), "列表中有重复项")

    fields(
        p,
        "id name version date region author title summary method",
        "stats sources segments topics cases",
    )
    check(len(content.dump(p).encode()) < 240000, "研究包过大")
    for pair in many(p["stats"], 6):
        strings(pair)
        check(len(pair) == 2)
    for x in many(p["cases"], 20, True):
        fields(x, "title lens finding change")
    for x in many(p["sources"]):
        fields(x, "id title date type summary", "url videos")
        check(x["type"] in TYPES, "请区分证据类型")
        check(isinstance(x["url"], str))
        if x["url"]:
            u = urlparse(x["url"])
            check(
                u.scheme == "https"
                and u.hostname
                and not u.username
                and len(x["url"]) < 1200,
                "只允许公开 HTTPS 资料链接",
            )
        check(all(type(i) is int and i > 0 for i in many(x["videos"], 200, True)))
    for x in many(p["segments"], 30):
        fields(x, "id name goal question")
    for x in many(p["topics"]):
        fields(
            x, "id title why idea risk measure level", "kinds segments sources needs"
        )
        check(x["level"] in TIERS, "请标明选题依据")
        for k in ("kinds", "needs", "segments", "sources"):
            strings(x[k])
        for k in ("segments", "sources"):
            check(set(x[k]) <= {r["id"] for r in p[k]}, "选题引用了不存在的人群或来源")
        types = {s["type"] for s in p["sources"] if s["id"] in x["sources"]}
        if x["level"] == "访谈线索":
            check("真人访谈" in types, "真人访谈需有访谈资料")
        if x["level"] == "样本线索":
            check(
                types.intersection(
                    {"内容样本", "评论检索", "外部问卷", "账号复盘", "监督抽查"}
                ),
                "模拟不能充当真实样本",
            )
    for k in ("segments", "sources", "topics"):
        strings([x["id"] for x in p[k]])
    return p


def init(db):
    db.executescript(
        """
        create table if not exists industry_packs(
          industry text, version text, body text, primary key(industry,version));
        create table if not exists industry_releases(
          seq integer primary key, industry text, version text, at text);
    """
    )
    for path in sorted(BUILTIN.glob("*.json")):
        p = validate(json.loads(path.read_text()))
        db.execute(
            "insert or ignore into industry_packs values(?,?,?)",
            (p["id"], p["version"], content.dump(p)),
        )
        db.execute(
            """insert into industry_releases(industry,version,at)
                      select ?,?,? where not exists(select 1 from industry_releases where industry=?)""",
            (p["id"], p["version"], p["date"], p["id"]),
        )


def release(data):
    """仅组织者可发布或切回旧版，保留历史，每次上线可追溯。"""
    with store.db() as db:
        init(db)
        if "pack" in data:
            p = validate(data["pack"])
            key = p["id"], p["version"]
            check(
                not db.execute(
                    "select 1 from industry_packs where industry=? and version=?", key
                ).fetchone(),
                "这个版本已存在，请更换版本号",
            )
            db.execute(
                "insert into industry_packs values(?,?,?)", (*key, content.dump(p))
            )
        else:
            key = data["id"], data["version"]
            check(
                db.execute(
                    "select 1 from industry_packs where industry=? and version=?", key
                ).fetchone(),
                "找不到这个版本",
            )
        db.execute(
            "insert into industry_releases(industry,version,at) values(?,?,?)",
            (*key, content.now()),
        )
    return dict(id=key[0], version=key[1])


def packs(history=False):
    with store.db() as db:
        init(db)
        active = dict(
            db.execute("select industry,version from industry_releases order by seq")
        )
        if history:
            return dict(
                versions=[
                    dict(
                        id=i,
                        version=v,
                        name=json.loads(body)["name"],
                        active=active.get(i) == v,
                    )
                    for i, v, body in db.execute(
                        "select * from industry_packs order by rowid desc"
                    )
                ]
            )
        return [
            json.loads(
                db.execute(
                    "select body from industry_packs where industry=? and version=?",
                    (i, v),
                ).fetchone()[0]
            )
            for i, v in active.items()
        ]


def get(rows, ident):
    row = next((x for x in rows if x["id"] == ident), None)
    check(row, "调研已更新，请重新选择")
    return row


def snapshot(ref, kind, facts):
    if not ref:
        return None
    check(isinstance(ref, dict))
    p = get(packs(), ref.get("id"))
    check(ref.get("version") == p["version"], "调研版本已更新，请刷新后再选择")
    t = get(p["topics"], ref.get("topic"))
    check(kind in t["kinds"], "选题与商品品类不符")
    seg = get(p["segments"], ref.get("segment"))
    check(seg["id"] in t["segments"], "这个选题不适用于所选人群")
    have = {x["id"] for x in facts if x["fact"].partition("：")[2].strip()}
    missing = [k for k in t["needs"] if not set(k.split("/")) & have]
    return dict(
        id=p["id"],
        version=p["version"],
        name=p["name"],
        date=p["date"],
        topic=t,
        segment=seg,
        sources=[x for x in p["sources"] if x["id"] in t["sources"]],
        missing=missing,
    )


def direction(x):
    t, a = x["topic"], x["segment"]
    return dict(
        目标人群=a["name"],
        待验证的处境=a["goal"],
        选题=t["title"],
        依据类型=t["level"],
        拍法建议=t["idea"],
        禁止推断=t["risk"],
        缺少资料=x["missing"],
    )


def outcomes():
    """按制作时的版本与人群关联自有作品，每件只取最新快照，未关联数据不计。"""
    content.init()
    with store.db() as db:
        rows = db.execute(
            """
          with last as (
            select episode, views, actions, at, lag(views) over w as old, lag(at) over w as prev,
                   row_number() over(partition by channel,account,post order by at desc) rn
            from signals window w as (partition by channel,account,post order by at))
          select json_extract(e.body,'$.research'), l.views, l.actions, l.at, l.old, l.prev
          from last l join episodes e on e.id=l.episode
          where l.rn=1 and json_extract(e.body,'$.research') is not null order by l.at desc"""
        )
        out = []
        for raw, views, actions, at, old, prev in rows:
            x = json.loads(raw)
            out.append(
                dict(
                    id=x["id"],
                    version=x["version"],
                    topic=x["topic"]["id"],
                    segment=x["segment"]["id"],
                    views=views,
                    actions=actions,
                    at=at,
                    prev=prev,
                    delta=None if old is None else views - old,
                )
            )
        return out
