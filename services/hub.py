"""暖城多味：鄂尔多斯企业 AI 能力平台（端口 18768）。

两个对外入口：/ 提供 AI 工具、大模型资源、入驻企业和 AI 成果，/community 是贡献者社区（需求大厅、贡献者）。
/admin 是暖城多味运营后台：审入驻、审贡献者、发需求、选人、推进状态、把交付的成果发布到展示平台。

公开提交的东西（入驻申请、贡献者申请、企业需求、接单报名、邀请对接）一律先进待审，运营通过后才公开；
联系方式只在后台看得到。数据在 var/hub/hub.db，ORDOS_HUB_DATA 可指到别处（回归用临时目录）。
初始数据里 sample=1 的条目是示例，页面上挂「示例」标，后台「清掉示例」一键删除。
"""
from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route, Mount
from starlette.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pathlib import Path
from contextlib import contextmanager
from urllib.parse import urlsplit
import base64
import datetime
import json
import os
import re
import secrets
import sqlite3
import threading
import time

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web/hub"
DATA = Path(os.getenv("ORDOS_HUB_DATA", ROOT / "var/hub"))
PORT = int(os.getenv("ORDOS_HUB_PORT", "18768"))
BIND = os.getenv("ORDOS_BIND", "127.0.0.1")
PUBLIC = os.getenv("ORDOS_HUB_HOST", "")

# 流程总图第 05 步的六类标准套餐，需求和成果都按它分类。
KINDS = ("品牌数字人", "内容营销包", "视频运营包", "AI 试穿选品", "工厂 ERP 包", "定制化项目")
# 流程总图第 04 步创建者社区里的四类角色。
ROLES = ("AI 开发者", "内容创作者", "技术服务商", "行业专家")
INDUSTRIES = ("羊绒纺织", "文旅", "农牧食品", "能源化工", "其他")
# 需求的状态：待审 → 征集中 → 对接中（选定贡献者）→ 实施中 → 待验收 → 已完成；退回不公开。
STEPS = ("待审", "征集中", "对接中", "实施中", "待验收", "已完成")
SHOWN = STEPS[1:]

SCHEMA = """
create table if not exists orgs(id text primary key, name text, industry text, region text, intro text,
  site text, logo text, tags text default '[]', status text default '待审', featured integer default 0,
  sample integer default 0, contact text default '{}', created text);
create table if not exists people(id text primary key, name text, role text, city text, skills text default '[]',
  intro text, cases text, avatar text, status text default '待审', sample integer default 0,
  contact text default '{}', created text);
create table if not exists needs(id text primary key, title text, org_id text, org_name text, kind text,
  budget text, due text, background text, deliver text, status text default '待审', person_id text,
  sample integer default 0, contact text default '{}', created text, updated text);
create table if not exists works(id text primary key, title text, org_id text, person_id text, need_id text,
  kind text, summary text, points text default '[]', link text, cover text, state text, published integer default 1,
  featured integer default 0, sample integer default 0, created text);
create table if not exists bids(id text primary key, need_id text, person_id text, kind text, name text,
  message text, quote text, days text, status text default '待处理', contact text default '{}', created text);
create table if not exists tools(id text primary key, title text, summary text, tags text default '[]',
  link text, author text, person_id text, status text default '待审', contact text default '{}', created text);
"""
JSON_FIELDS = ("tags", "skills", "points", "contact")
lock = threading.Lock()


def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def new_id():
    return secrets.token_hex(5)


@contextmanager
def db():
    DATA.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DATA / "hub.db", timeout=10)
    try:
        c.row_factory = sqlite3.Row
        with lock, c:
            fresh = not c.execute("select 1 from sqlite_master where type='table' and name='orgs'").fetchone()
            c.executescript(SCHEMA)
            if fresh:
                seed(c)
            # 老库也补一次工具，之后尊重运营的编辑和下线。原来的样厂项目仍是独立示例。
            if c.execute("pragma user_version").fetchone()[0] < 1:
                put(c, "tools", dict(
                    id="content-factory", title="羊绒口播内容工厂", person_id="rongxu",
                    author="绒序团队", status="已发布", created=now(),
                    summary="把工艺单、质检记录和实拍素材写成短视频口播稿。逐句标出来源，方便专家核对。",
                    tags=["口播脚本", "短视频", "素材溯源"], link="",
                ))
                c.execute("pragma user_version=1")
        with c:
            yield c
    finally:
        c.close()


def row(r):
    d = dict(r)
    for k in JSON_FIELDS:
        if k in d:
            d[k] = json.loads(d[k] or ("{}" if k == "contact" else "[]"))
    return d


def rows(c, sql, *args):
    return [row(r) for r in c.execute(sql, args)]


def put(c, table, d):
    d = {k: (json.dumps(v, ensure_ascii=False) if k in JSON_FIELDS else v) for k, v in d.items()}
    c.execute(
        f"insert into {table}({','.join(d)}) values({','.join('?' * len(d))})", list(d.values())
    )


def seed(c):
    """真实的只有帕阑蒂、帕阑蒂 AI 试衣间、绒序团队和这次的帕阑蒂项目；其余 sample=1，页面挂「示例」。"""
    t = "2026-12-16 18:00"
    put(c, "orgs", dict(
        id="palandi", name="帕阑蒂 PALANDI", industry="羊绒纺织", region="鄂尔多斯",
        intro="鄂尔多斯羊绒服饰品牌，2002 年创立。已上线 AI 试衣间：顾客在手机上实时看羊绒衫上身效果，还能一句话做出自己的设计。",
        site="http://www.palandiyr.com", logo="/img/palandi-mark.png", tags=["羊绒服饰", "AI 试穿", "首批入驻"],
        status="已入驻", featured=1, created=t,
    ))
    put(c, "orgs", dict(
        id="qingchuan", name="青川样厂", industry="羊绒纺织", region="鄂尔多斯",
        intro="演示用的虚构羊绒针织厂，用来展示询单试算、排产与交期测算怎么接进工厂 ERP。",
        tags=["针织工厂", "ERP"], status="已入驻", sample=1, created=t,
    ))
    put(c, "orgs", dict(
        id="caoyuan", name="草原文旅", industry="文旅", region="鄂尔多斯",
        intro="示例企业：景区想做一个会讲当地故事的数字人讲解员，放在游客中心和视频号。",
        tags=["景区", "数字人"], status="已入驻", sample=1, created=t,
    ))
    put(c, "people", dict(
        id="rongxu", name="绒序团队", role="技术服务商", city="鄂尔多斯",
        skills=["AI 试穿", "智能体", "内容生成", "工厂 ERP"],
        intro="2026 EAD 黑客松鄂尔多斯站参赛团队。为帕阑蒂做了 AI 试衣间（实时试穿、AI 定制），也做了羊绒口播内容工厂和工厂询单交期测算。",
        cases="帕阑蒂 AI 试衣间（已上线）", status="已认证", created=t,
    ))
    for pid, name, role, skills, intro in (
        ("p-video", "草原影像工作室", "内容创作者", ["短视频拍摄", "口播脚本", "剪辑"], "示例贡献者：拍过牧场、工厂车间和门店，擅长把工艺讲清楚的短视频。"),
        ("p-expert", "羊绒工艺顾问", "行业专家", ["羊绒分级", "针织工艺", "质检"], "示例贡献者：多年羊绒针织工艺经验，负责审核内容里的工艺说法和数字。"),
        ("p-dev", "数字人开发者", "AI 开发者", ["数字人", "语音合成", "小程序"], "示例贡献者：做过企业数字人讲解员和小程序接入。"),
    ):
        put(c, "people", dict(id=pid, name=name, role=role, city="鄂尔多斯", skills=skills, intro=intro,
                              status="已认证", sample=1, created=t))
    put(c, "needs", dict(
        id="n-palandi", title="AI 试穿与 AI 定制上线", org_id="palandi", org_name="帕阑蒂 PALANDI",
        kind="AI 试穿选品", budget="已结项", due="2026-12-17",
        background="品牌想让顾客在手机上就能看到羊绒衫上身效果，并能按自己的想法定制。",
        deliver="① 顾客用手机打开就能实时试穿在售商品；② 一句话出定制设计并能上身看；③ 上线公网、挂帕阑蒂品牌。",
        status="已完成", person_id="rongxu", created=t, updated=t,
    ))
    for nid, org, name, title, kind, budget, due, status, person, bg, deliver in (
        ("n-video", "qingchuan", "青川样厂", "新品口播短视频 20 条", "视频运营包", "面议", "2027-01-15", "征集中", None,
         "冬季新品上市，需要一批讲清楚绒感和工艺的口播短视频，发抖音和视频号。",
         "① 20 条 30–60 秒竖屏成片；② 每句口播都有出处（工艺单、质检报告或实拍）；③ 交付前经行业专家审核。"),
        ("n-avatar", "caoyuan", "草原文旅", "景区数字人讲解员", "品牌数字人", "3–5 万元", "2027-02-28", "征集中", None,
         "游客中心想放一个会讲当地故事的数字人，同时剪成短视频发视频号。",
         "① 数字人形象与声音授权清楚；② 能回答 50 个常见问题；③ 每月产出 8 条讲解短视频。"),
        ("n-erp", "qingchuan", "青川样厂", "询单交期测算接入 ERP", "工厂 ERP 包", "面议", "2027-01-31", "实施中", "rongxu",
         "接到询单时，想当场算出补纱量和完工日期，不再靠老师傅估。",
         "① 输入数量、颜色、要货日，给出补纱量与完工日期；② 封样状态从 ERP 读；③ 结果只作建议，由人确认后下单。"),
    ):
        put(c, "needs", dict(id=nid, title=title, org_id=org, org_name=name, kind=kind, budget=budget, due=due,
                             background=bg, deliver=deliver, status=status, person_id=person, sample=1,
                             created=t, updated=t))
    put(c, "works", dict(
        id="w-tryon", title="帕阑蒂 AI 试衣间", org_id="palandi", person_id="rongxu", need_id="n-palandi",
        kind="AI 试穿选品", state="已上线", link="https://tryon.palandiyr.com", cover="/img/work-tryon.jpg",
        summary="顾客用手机打开就能实时试穿帕阑蒂在售的羊绒单品；说一句想要什么，AI 出设计图，再直接上身看。",
        points=["实时 AI 试穿，手机和电脑都能用", "AI 定制：一句话出设计，可连续修改", "推荐款与加微信优惠，接到店铺购买"],
        featured=1, created=t,
    ))
    put(c, "works", dict(
        id="w-content", title="羊绒口播内容工厂", org_id="qingchuan", person_id="rongxu",
        kind="内容营销包", state="演示版", sample=1,
        summary="把工厂的工艺单、质检报告、实拍素材写成口播脚本，每句都标出处，专家审核后再出片。",
        points=["每句口播句尾带素材编号", "没有依据的句子不能送审", "专家审核、人来批准"], created=t,
    ))


# ---------- 公开数据 ----------

PUBLIC_ORG = ("id", "name", "industry", "region", "intro", "site", "logo", "tags", "featured", "sample", "created")
PUBLIC_PERSON = ("id", "name", "role", "city", "skills", "intro", "cases", "avatar", "sample", "created")
PUBLIC_TOOL = ("id", "title", "summary", "tags", "link", "person_id", "created")
PUBLIC_NEED = ("id", "title", "org_id", "org_name", "kind", "budget", "due", "background", "deliver", "status",
               "person_id", "sample", "created", "updated")


def pick(d, keys):
    return {k: d[k] for k in keys}


def site():
    with db() as c:
        orgs = [pick(o, PUBLIC_ORG) for o in rows(c, "select * from orgs where status='已入驻' order by featured desc, sample, created")]
        people = [pick(p, PUBLIC_PERSON) for p in rows(c, "select * from people where status='已认证' order by sample, created")]
        marks = ",".join("?" * len(SHOWN))
        needs = [pick(n, PUBLIC_NEED) for n in rows(c, f"select * from needs where status in ({marks}) order by sample, created desc", *SHOWN)]
        works = rows(c, "select * from works where published=1 order by featured desc, sample, created desc")
        tools = [pick(x, PUBLIC_TOOL) for x in rows(c, """
            select t.* from tools t join people p on p.id=t.person_id
            where t.status='已发布' and p.status='已认证' and p.sample=0
            order by t.created desc, t.id
        """)]
        # 报名人数公开（不公开是谁），让贡献者知道竞争情况。
        counts = dict(c.execute("select need_id, count(*) from bids where kind='接单' group by need_id").fetchall())
    for n in needs:
        n["bids"] = counts.get(n["id"], 0)
    return dict(orgs=orgs, people=people, needs=needs, works=works, tools=tools, kinds=KINDS, roles=ROLES,
                industries=INDUSTRIES, steps=SHOWN)


# ---------- 公开提交：一律进待审 ----------

def text(data, key, limit, need=True, label=None):
    label = label or LABELS.get(key, key)
    v = str(data.get(key) or "").strip()
    if need and not v:
        raise ValueError(f"请填写{label}")
    if len(v) > limit:
        raise ValueError(f"{label}太长了（最多 {limit} 字）")
    return v


def choice(data, key, options):
    v = str(data.get(key) or "")
    if v not in options:
        raise ValueError(f"请选择{LABELS.get(key, key)}")
    return v


def contact(data):
    person = text(data, "person", 30)
    phone = text(data, "phone", 30)
    if not re.fullmatch(r"[0-9+\- ]{6,20}", phone):
        raise ValueError("手机号格式不对")
    return dict(person=person, phone=phone, wechat=text(data, "wechat", 40, False))


def tags(data, key, limit=8, size=16):
    """逗号、顿号、分号或换行隔开的一串词。不按空格切：「AI 试穿」是一个词。成果的要点（points）一行一条。"""
    raw = data.get(key) or []
    if isinstance(raw, str):
        raw = re.split(r"\n+" if key == "points" else r"[,，、;；\n]+", raw)
    out = [str(x).strip()[:size] for x in raw if str(x).strip()]
    return out[:limit]


LABELS = dict(
    name="名称", industry="行业", region="所在地", intro="介绍", person="联系人", phone="手机号",
    wechat="微信", role="角色", skills="擅长", cases="做过的项目", title="需求标题", kind="需求类型",
    budget="预算", due="期望完成时间", background="需求背景", deliver="交付要求", message="方案说明",
    quote="报价", days="工期", org_name="企业名称", need_id="需求", person_id="贡献者",
    author="贡献者名称", summary="工具介绍", link="体验链接",
)


def tool_fields(data):
    title = text(data, "title", 40, label="工具名称")
    if not isinstance(data.get("tags", ""), (str, list)):
        raise ValueError("关键词格式不对")
    link = text(data, "link", 500, False)
    if link:
        try:
            url = urlsplit(link)
            valid = (url.scheme == "https" and url.hostname and "@" not in url.netloc
                     and url.port != 0 and not re.search(r"[\\\s\x00-\x1f]", link))
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("请填写有效的 HTTPS 体验链接")
    return dict(title=title, summary=text(data, "summary", 400), tags=tags(data, "tags", 5), link=link)


def apply(kind, data):
    if data.get("website"):  # 隐藏字段，人看不见，机器人会填。
        return dict(ok=True)
    t = now()
    with db() as c:
        if kind == "org":
            rid = new_id()
            put(c, "orgs", dict(
                id=rid, name=text(data, "name", 40), industry=choice(data, "industry", INDUSTRIES),
                region=text(data, "region", 20, False) or "鄂尔多斯", intro=text(data, "intro", 600),
                site=text(data, "site", 120, False), tags=tags(data, "tags"), contact=contact(data), created=t,
            ))
        elif kind == "person":
            rid = new_id()
            put(c, "people", dict(
                id=rid, name=text(data, "name", 40), role=choice(data, "role", ROLES),
                city=text(data, "city", 20, False), skills=tags(data, "skills"), intro=text(data, "intro", 600),
                cases=text(data, "cases", 600, False), contact=contact(data), created=t,
            ))
        elif kind == "tool":
            # 公开投稿没有登录态。署名仅供核实，只有运营能把工具挂到认证主页。
            rid = new_id()
            put(c, "tools", dict(id=rid, **tool_fields(data), author=text(data, "author", 40),
                                 contact=contact(data), created=t))
        elif kind == "need":
            rid = new_id()
            put(c, "needs", dict(
                id=rid, title=text(data, "title", 40), org_name=text(data, "org_name", 40),
                kind=choice(data, "kind", KINDS), budget=text(data, "budget", 30, False) or "面议",
                due=text(data, "due", 20, False), background=text(data, "background", 800),
                deliver=text(data, "deliver", 800, False), contact=contact(data), created=t, updated=t,
            ))
        elif kind in ("bid", "invite"):
            rid = new_id()
            if kind == "bid":
                need = c.execute("select status from needs where id=?", (str(data.get("need_id")),)).fetchone()
                if not need or need[0] != "征集中":
                    raise ValueError("这个需求现在不在征集中")
                put(c, "bids", dict(
                    id=rid, need_id=data["need_id"], kind="接单", name=text(data, "name", 40),
                    message=text(data, "message", 800), quote=text(data, "quote", 30, False),
                    days=text(data, "days", 30, False), contact=contact(data), created=t,
                ))
            else:
                who = c.execute("select status from people where id=?", (str(data.get("person_id")),)).fetchone()
                if not who or who[0] != "已认证":
                    raise ValueError("找不到这位贡献者")
                put(c, "bids", dict(
                    id=rid, person_id=data["person_id"], kind="邀请", name=text(data, "org_name", 40),
                    message=text(data, "message", 800), quote=text(data, "budget", 30, False),
                    days=text(data, "due", 30, False), contact=contact(data), created=t,
                ))
        else:
            raise LookupError
    return dict(ok=True, id=rid)


# ---------- 运营后台 ----------

EDITABLE = dict(
    orgs=("name", "industry", "region", "intro", "site", "tags", "featured"),
    people=("name", "role", "city", "skills", "intro", "cases"),
    needs=("title", "org_id", "org_name", "kind", "budget", "due", "background", "deliver"),
    works=("title", "org_id", "person_id", "kind", "summary", "points", "link", "state", "featured", "published"),
)


def everything():
    with db() as c:
        return dict(
            orgs=rows(c, "select * from orgs order by created desc"),
            people=rows(c, "select * from people order by created desc"),
            needs=rows(c, "select * from needs order by created desc"),
            works=rows(c, "select * from works order by created desc"),
            tools=rows(c, "select * from tools order by created desc, id"),
            bids=rows(c, "select * from bids order by created desc"),
            kinds=KINDS, roles=ROLES, industries=INDUSTRIES, steps=STEPS,
        )


def act(data):
    """后台的动作。每个动作只改它该改的字段，返回改后的全量数据。"""
    what, rid = data.get("do"), str(data.get("id") or "")
    t = now()
    with db() as c:
        def one(table):
            r = c.execute(f"select * from {table} where id=?", (rid,)).fetchone()
            if not r:
                raise ValueError("找不到这一条")
            return row(r)

        if what == "org_status":
            one("orgs")
            c.execute("update orgs set status=? where id=?", (choice(data, "status", ("已入驻", "退回", "待审")), rid))
        elif what == "person_status":
            one("people")
            status = choice(data, "status", ("已认证", "退回", "待审"))
            c.execute("update people set status=? where id=?", (status, rid))
            if status != "已认证":
                c.execute("update tools set status='已下线' where person_id=? and status='已发布'", (rid,))
        elif what == "review_tool":
            tool = one("tools")
            status = choice(data, "status", ("待审", "退回", "已发布", "已下线"))
            if not isinstance(data.get("fields", {}), dict):
                raise ValueError("工具资料格式不对")
            fields = {**tool, **data.get("fields", {})}
            pid = str(fields.get("person_id") or "")
            if status == "已发布" and not c.execute(
                "select 1 from people where id=? and status='已认证' and sample=0", (pid,)
            ).fetchone():
                raise ValueError("发布前请关联已认证的贡献者")
            values = tool_fields(fields)
            c.execute("update tools set title=?, summary=?, tags=?, link=?, person_id=?, status=? where id=?",
                      (values["title"], values["summary"], json.dumps(values["tags"], ensure_ascii=False),
                       values["link"], pid, status, rid))
        elif what == "need_status":
            need = one("needs")
            status = choice(data, "status", STEPS + ("退回",))
            if status in ("对接中", "实施中", "待验收", "已完成") and not need["person_id"]:
                raise ValueError("先选定贡献者")
            c.execute("update needs set status=?, updated=? where id=?", (status, t, rid))
        elif what == "choose":
            # 选定一份报名：需求进入对接中，其余报名标为未选中。报名人还不是认证贡献者时，按报名资料建一个待审档案。
            bid = one("bids")
            if bid["kind"] != "接单":
                raise ValueError("这是邀请，不是接单报名")
            state = c.execute("select status from needs where id=?", (bid["need_id"],)).fetchone()
            if not state or state[0] != "征集中":
                raise ValueError("这个需求已经不在征集中")
            pid = bid["person_id"]
            if not pid:
                pid = new_id()
                put(c, "people", dict(id=pid, name=bid["name"], role="技术服务商", intro=bid["message"][:600],
                                      contact=bid["contact"], status="待审", created=t))
                c.execute("update bids set person_id=? where id=?", (pid, rid))
            c.execute("update bids set status='未选中' where need_id=? and id<>? and status='待处理'", (bid["need_id"], rid))
            c.execute("update bids set status='已选定' where id=?", (rid,))
            c.execute("update needs set person_id=?, status='对接中', updated=? where id=?", (pid, t, bid["need_id"]))
        elif what == "bid_status":
            one("bids")
            c.execute("update bids set status=? where id=?", (choice(data, "status", ("待处理", "已联系", "未选中")), rid))
        elif what == "assign":
            one("needs")
            pid = str(data.get("person_id") or "")
            if not c.execute("select 1 from people where id=? and status='已认证'", (pid,)).fetchone():
                raise ValueError("只能指派已认证的贡献者")
            c.execute("update needs set person_id=?, status=case when status in ('待审','征集中') then '对接中' else status end, updated=? where id=?", (pid, t, rid))
        elif what == "publish":
            # 已完成的需求一键生成展示平台上的 AI 成果。
            need = one("needs")
            if need["status"] != "已完成":
                raise ValueError("需求验收完成后才能发布成果")
            if c.execute("select 1 from works where need_id=?", (rid,)).fetchone():
                raise ValueError("这个需求的成果已经发布过")
            wid = new_id()
            put(c, "works", dict(
                id=wid, title=text(data, "title", 40, False) or need["title"], org_id=need["org_id"],
                person_id=need["person_id"], need_id=rid, kind=need["kind"],
                summary=text(data, "summary", 400, False) or need["background"], link=text(data, "link", 200, False),
                state="已上线", points=[], sample=need["sample"], created=t,
            ))
            if not need["org_id"]:
                # 企业还没入驻时，成果先不公开，等关联上企业再发。
                c.execute("update works set published=0 where id=?", (wid,))
            rid = wid
        elif what in ("save", "create"):
            table = data.get("table")
            if table not in EDITABLE:
                raise ValueError("不能改这一类")
            fields = data.get("fields") or {}
            clean = {}
            for k in EDITABLE[table]:
                if k not in fields:
                    continue
                v = fields[k]
                if k in JSON_FIELDS:
                    clean[k] = json.dumps(tags(fields, k, 12, 60 if k == "points" else 16), ensure_ascii=False)
                elif k in ("featured", "published"):
                    clean[k] = 1 if v in (1, True, "1", "on") else 0
                else:
                    clean[k] = str(v or "").strip()[:800]
            if table == "needs" and "org_id" in clean and clean["org_id"]:
                o = c.execute("select name from orgs where id=?", (clean["org_id"],)).fetchone()
                if not o:
                    raise ValueError("找不到这家企业")
                clean["org_name"] = o[0]
            if what == "create":
                head = clean.get("title" if table in ("needs", "works") else "name")
                if not head:
                    raise ValueError("请填写" + ("标题" if table in ("needs", "works") else "名称"))
                if table == "needs" and not clean.get("org_name"):
                    raise ValueError("请选择入驻企业或填写企业名称")
                rid = new_id()
                base = dict(id=rid, created=t)
                if table == "needs":
                    base.update(status="征集中", updated=t)  # 运营直接发的需求，已经拆解审核过。
                if table == "orgs":
                    base.update(status="已入驻")
                if table == "people":
                    base.update(status="已认证")
                base.update({k: (json.loads(v) if k in JSON_FIELDS else v) for k, v in clean.items()})
                put(c, table, base)
            else:
                one(table)
                if clean:
                    c.execute(f"update {table} set {','.join(k + '=?' for k in clean)} where id=?", (*clean.values(), rid))
        elif what == "clear_samples":
            for table in ("orgs", "people", "needs", "works"):
                c.execute(f"delete from {table} where sample=1")
            c.execute("delete from bids where (kind='接单' and need_id not in (select id from needs)) or (kind='邀请' and person_id not in (select id from people))")
        else:
            raise ValueError("不认识的动作")
    return dict(ok=True, id=rid, data=everything())


IMAGE = {b"\xff\xd8\xff": "jpg", b"\x89PNG": "png", b"RIFF": "webp"}


def upload(data):
    """后台给企业换标志、给成果换封面。页面先缩图，这里只认 jpg、png、webp。"""
    table = {"org": "orgs", "work": "works", "person": "people"}.get(data.get("kind"))
    column = {"orgs": "logo", "works": "cover", "people": "avatar"}.get(table)
    rid = str(data.get("id") or "")
    if not table or not re.fullmatch(r"[a-z0-9-]{3,20}", rid):
        raise ValueError("参数不对")
    raw = base64.b64decode(str(data.get("data", "")).split(",")[-1])
    ext = next((e for head, e in IMAGE.items() if raw.startswith(head)), None)
    if not ext or len(raw) > 2_000_000:
        raise ValueError("只收 2 MB 以内的 jpg、png、webp")
    (DATA / "media").mkdir(parents=True, exist_ok=True)
    name = f"{table[:-1]}-{rid}-{int(time.time())}.{ext}"
    (DATA / "media" / name).write_bytes(raw)
    with db() as c:
        if not c.execute(f"select 1 from {table} where id=?", (rid,)).fetchone():
            raise ValueError("找不到这一条")
        c.execute(f"update {table} set {column}=? where id=?", ("/media/" + name, rid))
    return dict(ok=True, data=everything())


# ---------- 路由 ----------

recent = {}


def same_origin(req):
    origin, host = req.headers.get("origin"), req.headers.get("host", "")
    return origin == "http://" + host or bool(PUBLIC and origin == "https://" + PUBLIC)


def throttle(req, limit=20):
    """同一来源一小时最多交 20 份公开申请，防刷。"""
    ip = req.client.host if req.client else "-"
    # 服务器上经 nginx 转发，直连的总是本机；这时取 nginx 追加在 X-Forwarded-For 最后的那个地址。
    if ip in ("127.0.0.1", "::1"):
        ip = req.headers.get("x-forwarded-for", ip).split(",")[-1].strip() or ip
    hour = int(time.time() // 3600)
    key = (ip, hour)
    recent[key] = recent.get(key, 0) + 1
    for k in [k for k in recent if k[1] != hour]:
        del recent[k]
    return recent[key] <= limit


async def body(req, limit):
    if not same_origin(req):
        return None, Response(status_code=403)
    if not 0 < int(req.headers.get("content-length", "0")) <= limit:
        return None, Response(status_code=413)
    try:
        data = await req.json()
    except ValueError:
        return None, Response(status_code=400)
    if not isinstance(data, dict):
        return None, Response(status_code=400)
    return data, None


def page(name):
    async def handler(req):
        return FileResponse(WEB / name, headers={"Cache-Control": "no-cache"})
    return handler


async def site_api(req):
    return JSONResponse(site(), headers={"Cache-Control": "no-store"})


async def apply_api(req):
    data, bad = await body(req, 20000)
    if bad:
        return bad
    if not throttle(req):
        return JSONResponse({"error": "提交太频繁了，请过一会再试"}, 429)
    try:
        return JSONResponse(apply(req.path_params["kind"], data))
    except LookupError:
        return Response(status_code=404)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, 400)


async def admin_all(req):
    return JSONResponse(everything(), headers={"Cache-Control": "no-store"})


async def admin_act(req):
    data, bad = await body(req, 3_000_000 if req.url.path.endswith("upload") else 50000)
    if bad:
        return bad
    try:
        return JSONResponse(upload(data) if req.url.path.endswith("upload") else act(data))
    except (ValueError, KeyError) as exc:
        return JSONResponse({"error": str(exc)}, 400)


async def media(req):
    name = req.path_params["name"]
    path = DATA / "media" / name
    if not re.fullmatch(r"[a-z]+-[a-z0-9-]+-\d+\.(jpg|png|webp)", name) or not path.is_file():
        return Response(status_code=404)
    return FileResponse(path, headers={"Cache-Control": "public, max-age=86400"})


class Gate:
    """/admin 和 /api/admin/* 要口令（ORDOS_HUB_PASSWORD，浏览器弹框，用户名随意）。本机不设就不拦。"""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        word = os.getenv("ORDOS_HUB_PASSWORD", "")
        path = scope.get("path", "")
        if scope["type"] == "http" and word and (path == "/admin" or path.startswith("/api/admin")):
            given = dict(scope["headers"]).get(b"authorization", b"").decode("latin-1")
            try:
                ok = given.startswith("Basic ") and secrets.compare_digest(
                    base64.b64decode(given[6:]).decode().partition(":")[2].encode(), word.encode()
                )
            except ValueError:
                ok = False
            if not ok:
                await Response("需要口令", 401, {"WWW-Authenticate": 'Basic realm="nuancheng", charset="UTF-8"'})(scope, receive, send)
                return
        await self.app(scope, receive, send)


app = Starlette(routes=[
    Route("/", page("index.html")),
    Route("/community", page("index.html")),
    Route("/admin", page("admin.html")),
    Route("/api/site", site_api),
    Route("/api/apply/{kind}", apply_api, methods=["POST"]),
    Route("/api/admin/all", admin_all),
    Route("/api/admin/act", admin_act, methods=["POST"]),
    Route("/api/admin/upload", admin_act, methods=["POST"]),
    Route("/media/{name}", media),
    Mount("/img", app=StaticFiles(directory=WEB / "img")),
])
app.add_middleware(Gate)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"] + [h for h in [PUBLIC, os.getenv("ORDOS_EXTRA_HOST", "")] if h])

if __name__ == "__main__":
    import uvicorn

    # 直接对外监听，或者经 nginx 转发（设了 ORDOS_HUB_HOST / ORDOS_EXTRA_HOST）都算对外，必须有后台口令。
    if (BIND != "127.0.0.1" or PUBLIC or os.getenv("ORDOS_EXTRA_HOST")) and not os.getenv("ORDOS_HUB_PASSWORD"):
        raise SystemExit("对外开放前必须设置 ORDOS_HUB_PASSWORD（运营后台口令）")
    uvicorn.run(app, host=BIND, port=PORT)
