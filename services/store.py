from .erp import ROOT, CFG, STYLES, call, plan, matrix, asof, skus, style, clock, need_by as due
from . import factories
from pathlib import Path
import sqlite3, os, uuid, json, csv, re, datetime, threading, time, base64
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
create table if not exists tryon(session text primary key,day text,points integer);
create table if not exists merchants(code text primary key,name text unique,styles text,created text default current_timestamp);
create table if not exists listings(id text primary key,title text,brand text,article text,kind text,shop text,douyin text,wechat text,image text,off integer default 0,created text default current_timestamp);"""
# 只在表尾加列，旧进程按列名写入不受影响。
COLUMNS = (
    ("events", "source"),
    ("leads", "source"),
    ("leads", "need_by"),
    ("leads", "style"),
    ("events", "merchant"),
    ("leads", "merchant"),
    ("leads", "factory"),
    # 顾客留的手机号单独一列：不进摘要，所以 AI 工具读询单时看不到，只在组织者台显示。
    ("leads", "phone"),
    # 在售商品采来的资料（多张图、颜色款式、参数、服务），整份 JSON，见 list_info。
    ("listings", "info"),
    # 推荐位（'1' 是推荐）和加微信好友的优惠（如「4 折」），运营定的，重采资料不会冲掉，见 list_mark。
    ("listings", "pick"),
    ("listings", "offer"),
)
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


def today():
    """业务基准日：复测时可用 ORDOS_ASOF 固定，否则就是样厂当天。"""
    return asof() or clock()


def source(src):
    """来源只认白名单渠道和制作编号，其余一律当作没有来源。"""
    if not isinstance(src, dict) or src.get("ch") not in PLATFORMS:
        return ""
    ep = src.get("ep") or ""
    return src["ch"] + ("/" + ep if re.fullmatch("[a-f0-9]{12}", str(ep)) else "")


def member(src):
    """链接里的商户代号（/?m=<代号>）只认已入驻的，其余当作没有。"""
    code = src.get("m") if isinstance(src, dict) else None
    if not isinstance(code, str) or not re.fullmatch("[a-f0-9]{6}", code):
        return None
    with db() as c:
        row = c.execute(
            "select code,name,styles from merchants where code=?", (code,)
        ).fetchone()
    return dict(code=row[0], name=row[1], styles=json.loads(row[2])) if row else None


def enroll(name, styles):
    """商户入驻：只登记店名和选的款，货、素材和产能用产区的。同名再登记是改选款。"""
    name = str(name or "").strip()
    picked = [s["style"] for s in STYLES if s["style"] in (styles or [])]
    if not 1 <= len(name) <= 20 or not picked:
        raise ValueError("请填写 20 字以内的店名，并至少选一款")
    with db() as c:
        row = c.execute("select code from merchants where name=?", (name,)).fetchone()
        code = row[0] if row else uuid.uuid4().hex[:6]
        c.execute(
            "insert into merchants(code,name,styles) values(?,?,?) on conflict(code) do update set styles=excluded.styles",
            (code, name, json.dumps(picked)),
        )
    return dict(code=code, name=name, styles=picked)


def merchants():
    """入驻商户和各自名下的访问、试穿、询单数。"""
    with db() as c:
        rows = [
            dict(code=code, name=name, styles=json.loads(picked), created=at)
            for code, name, picked, at in c.execute(
                "select code,name,styles,datetime(created,'+8 hours') from merchants order by rowid"
            )
        ]
        for r in rows:
            for kind in ("访问", "试穿完成"):
                r[kind] = c.execute(
                    "select count(*) from events where merchant=? and kind=?", (r["code"], kind)
                ).fetchone()[0]
            r["询单"] = c.execute(
                "select count(*) from leads where merchant=?", (r["code"],)
            ).fetchone()[0]
    return rows


def mine(code):
    """一个商户名下的询单，给商户台看进度。"""
    names = {f["id"]: f["name"] for f in factories.every()}
    with db() as c:
        return [
            dict(id=i[:8], summary=text, status=status, factory=names.get(f or "", ""), source=src or "", created=at)
            for i, text, status, f, src, at in c.execute(
                "select id,summary,status,factory,source,datetime(created,'+8 hours') from leads where merchant=? order by rowid desc limit 25",
                (str(code),),
            )
        ]


# 购买渠道和各自认的域名。每款在 scenario.json 的 shop 下按渠道名放店铺商品链接，试衣间生成二维码；
# 也可以放一张码图（/fit/shop/ 下的文件，比如微信小店只给了小程序码）。加渠道只在这里加一行，订单导入也跟着认。
SHOPS = {
    "抖音": ("douyin.com", "jinritemai.com"),
    "微信小店": ("weixin.qq.com", "weixinbridge.com", "wxaurl.cn"),
}
# 早先只给主款配的环境变量，仍然认。
LEGACY = {"抖音": "ORDOS_DOUYIN_URL", "微信小店": "ORDOS_WECHAT_URL"}


def picture(path):
    """码图只认 web/fit/shop/ 下真有的图片文件。"""
    path = str(path or "")
    if re.fullmatch(r"/fit/shop/[\w.-]+\.(png|jpe?g|webp)", path) and (ROOT / "web" / path[1:]).is_file():
        return path
    return ""


def shop(channel, code=None):
    """这一款在这个渠道的店铺商品链接或码图；没配、域名不对都返回空。"""
    own = style(code)
    value = str((own.get("shop") or {}).get(channel) or "")
    if not value and own is STYLES[0]:
        value = os.environ.get(LEGACY.get(channel, ""), "")
    if value.startswith("/"):
        return picture(value)
    parsed = urlsplit(value)
    domains = SHOPS.get(channel, ())
    if (
        parsed.scheme == "https"
        and parsed.hostname
        and any(
            parsed.hostname == d or parsed.hostname.endswith("." + d) for d in domains
        )
    ):
        return value
    return ""


def shops(code=None, src=None, listing=None):
    """点「购买」时给顾客看的店铺码：配了的渠道各一个，各记一次商品点击，链接里的 {click_id} 换成这次点击。
    本厂款按 scenario.json 的 shop 给链接或码图；上架的在售商品（listing）给中转页，扫码后一键复制口令再去 App 里打开。
    从某个渠道的内容进来、这一款在那个渠道也有店时，只给那一个。"""
    if listing:
        row = listed(listing)
        found = {}
        for ch, key in (("抖音", "douyin"), ("微信小店", "wechat")):
            if row[key]:
                # 抖音文案里带了 https 短链或商品页链接（haohuo.jinritemai.com）的，码直接指向链接；只有口令的走中转页。
                link = (
                    re.search(r"https://(?:v\.douyin\.com|haohuo\.jinritemai\.com)/[\w./?=&%-]+", row[key])
                    if ch == "抖音" else None
                )
                found[ch] = ("url", link.group(0)) if link else ("go", f"/go/{row['id']}/{ch}")
    else:
        found = {}
        for ch in SHOPS:
            value = shop(ch, code)
            if value:
                found[ch] = ("image", value) if value.startswith("/") else ("url", value)
    came = source(src).split("/")[0]
    if came in found:
        found = {came: found[came]}
    rows = []
    for ch, (how, value) in found.items():
        click = event("商品点击", ch, src)
        rows.append({"channel": ch, how: value.replace("{click_id}", click) if how == "url" else value})
    return rows


# 上架：组织者把抖音、微信小店里「分享 → 复制」得到的文字贴进来，拆出商品名和两个渠道的口令，再配一张商品图，
# 试衣间就摆出这件商品，点「购买」出两个码。在售商品不是本厂款，不进 ERP；批发询价只记件数，不试算。
KINDS = ("羊绒衫", "羊绒外套", "羊绒围巾", "羊绒裤装", "羊绒内衣", "羊绒配饰")
LINK = re.compile(r"https://(?:v\.douyin\.com|haohuo\.jinritemai\.com)/[\w./?=&%-]+")


def sort_kind(words):
    """按商品名猜品类，从上往下先中先得。"""
    for kind, hints in (
        ("羊绒外套", "大衣|外套|风衣|夹克|斗篷"),
        ("羊绒围巾", "围巾|披肩|围脖"),
        ("羊绒配饰", "手套|护膝|护腰|护颈|帽|袜|毯"),
        ("羊绒内衣", "内衣|内裤|内背心|秋裤|打底裤|保暖裤"),
        ("羊绒裤装", "裤"),
    ):
        if re.search(hints, words):
            return kind
    return KINDS[0]


def split(text):
    """一次贴进来的好几段分享文字，按商品拆开：一段抖音分享加上紧跟着的微信小店链接算一件。
    每件给出 parse 的结果，外加 text（这件的原文）和 link（抖音链接，采资料用）；home 为真的是店铺主页，不是商品。"""
    items = []
    for line in str(text or "")[:60000].splitlines():
        line = line.strip()
        wx = "微信小店://" in line
        mark = LINK.search(line) or re.search(r"##[A-Za-z0-9]{6,}##", line)
        if not wx and not mark:
            continue
        if wx and items and not items[-1]["wechat"] and not items[-1]["home"]:
            items[-1].update(wechat=line, text=items[-1]["text"] + "\n" + line)
            continue
        links = LINK.findall(line)
        items.append(dict(text=line, wechat=line if wx else "", link=links[0] if links else "",
                          home=bool(re.search("查看TA的更多作品|/share/user/", line)), crowded=len(links) > 1))
    return [dict(parse(x["text"]), text=x["text"], link=x["link"], home=x["home"], crowded=x["crowded"]) for x in items]


def parse(text):
    """把一件商品的分享文字拆成商品信息。只认得出的部分，其余留空，人在组织者台上补。"""
    out = dict(title="", brand="", article="", kind=KINDS[0], shop="", douyin="", wechat="")
    for line in str(text or "")[:3000].splitlines():
        line = line.strip()
        wx = re.search(r"微信小店://([^/\s]{1,30})/([A-Za-z0-9_-]{6,60})", line)
        if wx:
            out["wechat"] = "#微信小店://" + wx.group(1) + "/" + wx.group(2)
            out["shop"] = wx.group(1)
            continue
        name = re.search(r"【([^】]{2,80})】", line)
        if name or re.search(r"##[A-Za-z0-9]{6,}##|douyin\.com|jinritemai\.com|抖音", line):
            out["douyin"] = out["douyin"] or line[:400]
        # 抖音商城的分享是「【抖音商城】短链 商品名」：商品名在链接后面，括号里的不是。
        mall = name and re.fullmatch(r"抖音(商城)?", name.group(1).strip())
        tail = re.sub(r"\s*长按复制.*$", "", LINK.sub("\n", line).split("\n")[-1]).strip() if mall and LINK.search(line) else ""
        if (tail or (name and not mall)) and not out["title"]:
            title = tail or name.group(1).strip()
            parts = re.split(r"\s*[|｜]\s*", title, maxsplit=1)
            if len(parts) == 2:
                out["brand"], title = parts[0][:20], parts[1]
            art = re.match(r"[A-Za-z0-9-]{4,20}", title)
            if art and art.end() < len(title):
                out["article"], title = art.group(0), title[art.end():]
            out["title"] = title.strip()[:40]
    out["kind"] = sort_kind(out["title"])
    return out


def listed(ident, every=False):
    """一件上架商品；下架了或者没有就报错。"""
    with db() as c:
        c.row_factory = sqlite3.Row
        row = c.execute("select * from listings where id=?", (str(ident),)).fetchone()
    if not row or (row["off"] and not every):
        raise ValueError("没有这件商品")
    return dict(row)


def listings(every=False):
    """上架的商品，推荐的在前，其余新上的在前。every 为真时连下架的一起给（组织者台用）。
    采过资料的（info）多给：封面 cover（店铺里的第一张主图）、主图组 gallery、颜色款式 variants、试穿参考图 tryon、
    性别、价格、参数、服务、抖音商品编号 product（重复上架时认得出是同一件）。"""
    with db() as c:
        c.row_factory = sqlite3.Row
        rows = [dict(r) for r in c.execute("select * from listings order by coalesce(pick,'')='' , rowid desc")]
    media = lambda name: "/listing/" + name if name else ""
    out = []
    for r in rows:
        if r["off"] and not every:
            continue
        info = json.loads(r.get("info") or "{}")
        number = re.search(r"[?&]id=(\d{12,})", info.get("source", "") + " " + (r["douyin"] or ""))
        out.append(dict(
            id=r["id"], title=r["title"], brand=r["brand"], article=r["article"], kind=r["kind"],
            shop=r["shop"] or info.get("shop", ""), image=media(r["image"]), off=bool(r["off"]),
            cover=media(cover(r)), pick=bool(r["pick"]), offer=r["offer"] or "",
            product=info.get("product") or (number.group(1) if number else ""),
            channels=[ch for ch, key in (("抖音", "douyin"), ("微信小店", "wechat")) if r[key]],
            gallery=[dict(src=media(g["file"]), label=g.get("label", ""), model=bool(g.get("model")), detail=bool(g.get("detail")))
                     for g in info.get("gallery", [])],
            variants=[dict(name=v["name"], src=media(v["file"]), photo=media(v.get("photo", ""))) for v in info.get("variants", [])],
            tryon=media(info.get("try", "")),
            # 没采资料时按商品名猜：带「儿童」「男女」「女」「男」的。
            gender=info.get("gender") or wearer(r["title"]),
            price=info.get("price", ""),
            params=info.get("params", []), services=info.get("services", []), collected=info.get("collected", ""),
        ))
    return out


def cover(row):
    """封面图的文件名：店铺里的第一张主图，顾客扫码进店看到的也是它；没采资料时用补的那张商品图。"""
    gallery = json.loads(row.get("info") or "{}").get("gallery") or [{}]
    return gallery[0].get("file") or row["image"] or ""


def wearer(title):
    """按商品名猜给谁穿。"""
    title = title or ""
    if re.search("儿童|童装|宝宝", title):
        return "童"
    return next((g for g in ("男女", "女", "男") if g in title), "")


def list_mark(ident, pick=None, offer=None):
    """设推荐位和加微信好友的优惠。不传的不动；offer 传空串是取消优惠。"""
    row = listed(ident, every=True)
    pick = row["pick"] or "" if pick is None else "1" if pick else ""
    offer = row["offer"] or "" if offer is None else str(offer).strip()
    if len(offer) > 12:
        raise ValueError("优惠写短一点，比如「4 折」")
    with db() as c:
        c.execute("update listings set pick=?, offer=? where id=?", (pick, offer, row["id"]))
    return dict(id=row["id"], title=row["title"], pick=bool(pick), offer=offer)


def photo(ident, image):
    """把页面或命令传来的商品图（data: 地址）存进数据目录，返回文件名。"""
    head, _, body = str(image or "").partition(",")
    kinds = {"data:image/jpeg;base64": "jpg", "data:image/png;base64": "png", "data:image/webp;base64": "webp"}
    if head not in kinds:
        raise ValueError("商品图要 JPG、PNG 或 WebP")
    raw = base64.b64decode(body, validate=True)
    if not (raw[:3] == b"\xff\xd8\xff" or raw[:8] == b"\x89PNG\r\n\x1a\n" or raw[8:12] == b"WEBP") or len(raw) > 3_000_000:
        raise ValueError("商品图要 JPG、PNG 或 WebP，不超过 3 MB")
    name = f"{ident}.{kinds[head]}"
    folder = DATA / "listings"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob(ident + ".*"):
        old.unlink()
    (folder / name).write_bytes(raw)
    return name


def list_add(text, title=None, kind=None, image=None, to=None):
    """上架一件在售商品：分享文字拆出的口令，加上商品名、品类，商品图可以后补。
    同一个口令已经在售时不重复上架，返回原来那件（existed 为真），这次文字里多出的渠道补进去（added）。
    to 是已上架商品的编号：把这段文字里的渠道补到（或换到）那一件上，用于只有微信小店链接、认不出商品名的时候。"""
    got = parse(text)
    if not got["douyin"] and not got["wechat"]:
        raise ValueError("没认出抖音或微信小店的分享文字")
    keys = ("douyin", "wechat", "shop", "brand", "article")
    with db() as c:
        c.row_factory = sqlite3.Row
        if to:
            same = c.execute("select * from listings where id=?", (str(to),)).fetchone()
            if not same:
                raise ValueError("没有这件商品")
        else:
            same = c.execute(
                "select * from listings where off=0 and ((douyin<>'' and douyin=?) or (wechat<>'' and wechat=?))",
                (got["douyin"], got["wechat"]),
            ).fetchone()
        if same:
            # 已在售：指定了编号就用这次的渠道替换；按口令认出来的只补原来空着的。这次带了图就当补图。
            fill = {k: got[k] for k in keys if got[k] and (to or not same[k])}
            if fill:
                c.execute(
                    "update listings set " + ",".join(k + "=?" for k in fill) + " where id=?",
                    (*fill.values(), same["id"]),
                )
    if same:
        if image:
            list_image(same["id"], image)
        added = [ch for ch, key in (("抖音", "douyin"), ("微信小店", "wechat")) if key in fill]
        return dict(id=same["id"], title=same["title"], existed=True, added=added)
    title = str(title or got["title"]).strip()[:40]
    if not title:
        raise ValueError(
            "只认出微信小店链接，没有商品名：要补到已上架的那件，把那件的抖音分享文字和这行一起贴；要新上架，请填商品名"
            if got["wechat"] and not got["douyin"]
            else "请填商品名"
        )
    kind = kind or got["kind"]
    if kind not in KINDS:
        raise ValueError("请选品类")
    ident = uuid.uuid4().hex[:12]
    name = photo(ident, image) if image else ""
    with db() as c:
        c.execute(
            "insert into listings(id,title,brand,article,kind,shop,douyin,wechat,image) values(?,?,?,?,?,?,?,?,?)",
            (ident, title, got["brand"], got["article"], kind, got["shop"], got["douyin"], got["wechat"], name),
        )
    return dict(id=ident, title=title, existed=False)


def list_image(ident, image):
    """给上架的商品补图或换图。"""
    listed(ident, every=True)
    name = photo(str(ident), image)
    with db() as c:
        c.execute("update listings set image=? where id=?", (name, str(ident)))
    return dict(id=ident, image="/listing/" + name)


# 采来的资料里的图：目录里文件名只用小写字母和数字，存成 listings/<编号>-<名>.<后缀>。
MEDIA = re.compile(r"([a-z0-9]{1,12})\.(jpg|jpeg|png|webp)")


def list_info(ident, folder):
    """把一个目录（info.json 加图片）里的商品资料整份存到已上架的那件上，旧的资料图先删掉。
    info.json 的字段见 .claude/skills/shop-listing/SKILL.md；raw 里放采到的原始字段，只存不给页面。"""
    ident = str(ident)
    listed(ident, every=True)
    folder = Path(folder)
    info = json.loads((folder / "info.json").read_text(encoding="utf-8"))
    # 先把格式查全再动文件：一件写错会让 listings() 读不出、所有在售商品都看不到。
    text = lambda x: isinstance(x, str) and x.strip() != ""
    if not isinstance(info, dict):
        raise ValueError("info.json 要是一个对象")
    if info.get("gender", "") not in ("", "女", "男", "男女", "童"):
        raise ValueError("gender 只能是 女、男、男女、童")
    for key in ("price", "shop", "collected", "source", "product", "thumb", "try", "title", "brand", "article", "kind"):
        if not isinstance(info.get(key, ""), str):
            raise ValueError(key + " 要是文字")
    # 分享文字认错、认不全的，资料包里写了就以它为准。
    fix = {k: info[k].strip()[:n] for k, n in (("title", 40), ("brand", 20), ("article", 20), ("kind", 10)) if info.get(k, "").strip()}
    if fix.get("kind", KINDS[0]) not in KINDS:
        raise ValueError("kind 只能是 " + "、".join(KINDS))
    params, services = info.get("params", []), info.get("services", [])
    if not isinstance(params, list) or not all(isinstance(x, list) and len(x) == 2 and all(text(y) for y in x) for x in params):
        raise ValueError("params 要写成 [[名称, 内容], …]")
    if not isinstance(services, list) or not all(text(x) for x in services):
        raise ValueError("services 要写成 [\"服务\", …]")
    gallery, variants = info.get("gallery", []), info.get("variants", [])
    if not isinstance(gallery, list) or not all(isinstance(g, dict) and text(g.get("file")) and isinstance(g.get("label", ""), str) for g in gallery):
        raise ValueError("gallery 每一项都要有 file")
    if not isinstance(variants, list) or not all(
        isinstance(v, dict) and text(v.get("name")) and text(v.get("file")) and isinstance(v.get("photo", ""), str) for v in variants
    ):
        raise ValueError("variants 每一项都要有 name 和 file")
    names = [g["file"] for g in gallery] + [v[k] for v in variants for k in ("file", "photo") if v.get(k)]
    names += [info[k] for k in ("thumb", "try") if info.get(k)]
    keep = {}
    for name in dict.fromkeys(names):
        found = MEDIA.fullmatch(name)
        if not found:
            raise ValueError("图片文件名只用小写字母和数字，后缀 jpg、png、webp：" + name)
        raw = (folder / name).read_bytes()
        if not (raw[:3] == b"\xff\xd8\xff" or raw[:8] == b"\x89PNG\r\n\x1a\n" or raw[8:12] == b"WEBP") or len(raw) > 3_000_000:
            raise ValueError(name + " 要是 JPG、PNG 或 WebP，不超过 3 MB")
        keep[name] = f"{ident}-{found.group(1)}.{'jpg' if found.group(2) == 'jpeg' else found.group(2)}"
    if len(set(keep.values())) < len(keep):
        raise ValueError("图片文件名去掉后缀后不能重名")
    store = DATA / "listings"
    store.mkdir(parents=True, exist_ok=True)
    for old in store.glob(ident + "-*"):
        old.unlink()
    for name, new in keep.items():
        (store / new).write_bytes((folder / name).read_bytes())
    for g in gallery:
        g["file"] = keep[g["file"]]
    for v in variants:
        for k in ("file", "photo"):
            if v.get(k):
                v[k] = keep[v[k]]
    for k in ("thumb", "try"):
        if info.get(k):
            info[k] = keep[info[k]]
    with db() as c:
        c.execute("update listings set info=? where id=?", (json.dumps(info, ensure_ascii=False), ident))
        for key, value in fix.items():
            c.execute(f"update listings set {key}=? where id=?", (value, ident))
    return dict(id=ident, images=len(keep), gallery=len(gallery), variants=len(variants), params=len(info.get("params", [])))


def list_price(ident, price):
    """只改价格，别的资料不动。空串是不写价格，页面显示「以店铺页为准」。"""
    row = listed(ident, every=True)
    price = str(price).strip()
    if price and not re.fullmatch(r"\d{1,6}(\.\d{1,2})?", price):
        raise ValueError("价格只写数字，比如 399")
    info = dict(json.loads(row["info"] or "{}"), price=price)
    with db() as c:
        c.execute("update listings set info=? where id=?", (json.dumps(info, ensure_ascii=False), row["id"]))
    return dict(id=row["id"], title=row["title"], price=price)


def list_off(ident, off=True):
    """下架（或重新上架）。不删记录，点击和扫码还要能对上。"""
    listed(ident, every=True)
    with db() as c:
        c.execute("update listings set off=? where id=?", (1 if off else 0, str(ident)))
    return dict(id=ident, off=off)


def event(kind, channel="试衣间", src=None):
    if kind not in ("访问", "回放", "试穿完成", "商品点击", "扫码"):
        raise ValueError()
    ident = uuid.uuid4().hex
    who = member(src)
    with db() as c:
        c.execute(
            "insert into events(id,kind,channel,source,merchant) values(?,?,?,?,?)",
            (ident, kind, channel, source(src), who["code"] if who else ""),
        )
    return ident


def inquiry(data):
    ident = data["id"]
    if not re.fullmatch("[a-f0-9]{32}", ident):
        raise ValueError()
    kind = data["kind"]
    if kind == "优惠":
        return deal(ident, data)
    note = data["note"].strip()
    # 定制的备注里还带款名和看图页地址，比顾客能写的 140 字长。
    if not 1 <= len(note) <= (300 if kind == "定制" else 140):
        raise ValueError()
    counts = data["counts"]
    # 在售商品也能批发询价：不是本厂款，没有用纱和工时，只按颜色记件数，不试算、不接单排产。
    item = listed(data["listing"]) if data.get("listing") else None
    # 询单记在顾客当时选中的本厂款上；没带款号的旧页面按主款。
    own = style(data.get("code") or None)
    colors, sizes = own["colors"], own["sizes"]
    if item:
        colors, sizes = [v["name"] for v in json.loads(item.get("info") or "{}").get("variants", [])] or [""], ["件"]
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
    tried = str(data.get("style") or "").strip()[:20]
    other = (
        f"【试衣时选的是「{tried}」，非本厂款，仅作参考】"
        if tried and not any(x["style"] in tried or x["style_name"] in tried for x in STYLES)
        else ""
    )
    # 主款的摘要保持原样，其余款写明款号款名。
    name = "" if own is STYLES[0] else f"{own['style']} {own['style_name']}，"
    if kind == "批发" and item and sum(counts):
        goods = " ".join(x for x in (item["brand"], item["title"], item["article"] and "货号 " + item["article"]) if x)
        rows = "、".join(f"{c} {n}" for c, n in zip(colors, counts) if c and n)
        summary = f"批发 {sum(counts)} 件，在售款「{goods}」，" + (rows + "，" if rows else "") + (f"期望交期 {need_by}，" if need_by else "") + note
    elif kind == "批发" and sum(counts):
        n = len(sizes)
        rows = " ".join(f"{c} {counts[i * n:(i + 1) * n]}" for i, c in enumerate(colors))
        summary = (
            f"批发 {sum(counts)} 件，{name}{'/'.join(sizes)} {rows}，"
            + (f"期望交期 {need_by}，" if need_by else "")
            + note
            + other
        )
    elif kind == "定制":
        summary = "待版师复核，定制意向 " + name + note + other
    else:
        raise ValueError()
    # 定制要版师回电确认尺寸和工艺，手机号必填；批发可不留，留了也要是 11 位手机号。
    phone = str(data.get("phone") or "").strip()
    if (phone or kind == "定制") and not re.fullmatch(r"1[3-9]\d{9}", phone):
        raise ValueError("请留一个 11 位手机号")
    who = member(data.get("src"))
    with db() as c:
        c.execute(
            "insert or ignore into leads(id,kind,summary,status,source,need_by,style,merchant,phone) values(?,?,?,?,?,?,?,?,?)",
            (ident, kind, summary, "待跟进", source(data.get("src")), need_by, "" if item else own["style"], who["code"] if who else "", phone),
        )
        if (
            c.execute("select summary from leads where id=?", (ident,)).fetchone()[0]
            != summary
        ):
            raise ValueError()
        if kind == "批发" and not item:
            c.execute(
                "insert or ignore into demand(id,counts) values(?,?)",
                (
                    ident,
                    json.dumps(
                        {k: v for k, v in matrix(counts, own["style"]).items() if v}
                    ),
                ),
            )
    return ident


def deal(ident, data):
    """顾客想加微信好友拿优惠、留了手机号：记成一条「优惠」线索，由顾问去加好友。不进 ERP，不占询价。"""
    item = listed(data["listing"])
    phone = str(data.get("phone") or "").strip()
    if not item["offer"]:
        raise ValueError("这件没有优惠")
    if not re.fullmatch(r"1[3-9]\d{9}", phone):
        raise ValueError("请留一个 11 位手机号")
    # 颜色只认这件真有的，页面传来的别的字不写进摘要。
    color = next((v["name"] for v in json.loads(item["info"] or "{}").get("variants", []) if v["name"] == data.get("color")), "")
    goods = " ".join(x for x in (item["brand"], item["title"], item["article"] and "货号 " + item["article"]) if x)
    summary = f"加微信享 {item['offer']}，在售款「{goods}」" + (f"，{color}" if color else "")
    who = member(data.get("src"))
    with db() as c:
        c.execute(
            "insert or ignore into leads(id,kind,summary,status,source,need_by,style,merchant,phone) values(?,?,?,?,?,?,?,?,?)",
            (ident, "优惠", summary, "待跟进", source(data.get("src")), "", "", who["code"] if who else "", phone),
        )
    return ident


def codes(raw):
    """旧询单存的是六个数，新询单存 {成品料号: 件数}。"""
    data = json.loads(raw)
    return data if isinstance(data, dict) else {k: v for k, v in matrix(data).items() if v}


def quote(ident):
    with db() as c:
        row = c.execute(
            "select d.counts,l.need_by,l.style from demand d join leads l on l.id=d.id where d.id=?",
            (ident,),
        ).fetchone()
        if not row:
            raise ValueError("仅支持有数量矩阵的新版批发询单")
        rows = c.execute(
            "select d.counts from demand d join leads l on l.id=d.id where l.status in ('跟进中','已接单') and l.id<>?",
            (ident,),
        ).fetchall()
    mine, need_by, which = codes(row[0]), row[1] or None, row[2] or None
    # 只叠加同一款的在跟单：别的款用另一张报价模板，换款前的旧单料号也对不上。
    current, others = set(skus(which)), []
    for r in rows:
        try:
            other = codes(r[0])
        except ValueError:
            continue
        if set(other) <= current:
            others.append(other)
    jobs = {"普通": (mine, ()), "加急": (mine, style(which)["colors"])}
    if others:
        # 已交给销售在跟的批发单会一起占产能，叠起来再算一遍这张单排在最后的完工日。
        total = dict(mine)
        for other in others:
            for code, n in other.items():
                total[code] = total.get(code, 0) + n
        jobs["叠加"] = (total, ())
    with ThreadPoolExecutor(len(jobs)) as pool:
        futures = {
            key: pool.submit(plan, counts, early, need_by, None, which)
            for key, (counts, early) in jobs.items()
        }
        result = {key: f.result() for key, f in futures.items()}
    if others:
        result["叠加"]["with"] = len(others)
    # 产区里没有 ERP 的厂按产能表各估一遍，和 ERP 实算的放在一起比。
    own = style(which)
    tables = factories.tables(own["style"])
    if tables:
        with db() as c:
            held = c.execute(
                "select l.factory,l.style,d.counts from demand d join leads l on l.id=d.id where l.status='已分配' and l.id<>?",
                (ident,),
            ).fetchall()
        result["工厂"] = []
        for f in tables:
            row = dict(id=f["id"], name=f["name"], demo=bool(f.get("demo")))
            try:
                ahead = [(style(code or None), codes(raw)) for fid, code, raw in held if fid == f["id"]]
                row.update(
                    普通=factories.estimate(f, own, mine, (), need_by, today(), ahead),
                    加急=factories.estimate(f, own, mine, own["colors"], need_by, today(), ahead),
                )
            except (ValueError, KeyError, TypeError) as exc:
                # 手填的产能表有问题时只坏这一行，别家照常算。
                row["error"] = str(exc) if isinstance(exc, ValueError) else f"产能表读不出来：{exc}"
            result["工厂"].append(row)
        result["主厂"] = factories.main()["name"]
    return result


def allot(ident, factory):
    """把批发询单分给一家没有 ERP 的厂：只记分配，不写 ERP。接了 ERP 的厂走交销售和接单排产。"""
    f = factories.get(factory)
    if f.get("erp"):
        raise ValueError("这家厂接了 ERP，请用「交给销售」或「接单排产」")
    with db() as c:
        row = c.execute("select kind,style,status from leads where id=?", (ident,)).fetchone()
        if not row or row[0] != "批发":
            raise ValueError("只有批发询单可以分配")
        if (row[1] or STYLES[0]["style"]) not in f.get("styles", []):
            raise ValueError("这家厂不做这一款")
        if row[2] == "已接单":
            raise ValueError("这张单已在 ERP 接单，不能再分给别的厂")
        c.execute("update leads set status='已分配',factory=? where id=?", (f["id"], ident))
    return {
        "状态": "已分配",
        "工厂": f["name"],
        "说明": "这家厂没有接 ERP，只记分配；完工日是按产能表估的，排产由工厂自己执行",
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


def masked(phone):
    """公网上没设口令时（ORDOS_DESK_OPEN=1），手机号中间四位打码：留号的页面写了「不公开」。设回口令就显示全号。"""
    shy = os.getenv("ORDOS_DESK_OPEN") == "1" and not os.getenv("ORDOS_DESK_PASSWORD")
    return phone[:3] + "****" + phone[7:] if shy and phone else phone


def leads(contact=False):
    """最近的询单。contact 为真时带上顾客手机号，只给组织者台用；AI 工具（sales_inbox）读不到。"""
    keys = ["id", "kind", "summary", "status", "created", "source", "need_by", "factory", "merchant"] + (["phone"] if contact else [])
    with db() as c:
        rows = [
            dict(zip(keys, r))
            for r in c.execute(
                f"select {','.join(keys)} from leads order by rowid desc limit 25"
            )
        ]
        # 有件数矩阵的才能试算和接单排产；在售商品的批发询价没有。
        sized = {r[0] for r in c.execute("select id from demand")}
        shops = dict(c.execute("select code,name from merchants"))
    # 工厂和商户存的是代号，给人看的时候换成名字。
    plants = {f["id"]: f["name"] for f in factories.every()}
    for r in rows:
        r["factory"] = plants.get(r["factory"] or "", "")
        r["merchant"] = shops.get(r["merchant"] or "", "")
        r["matrix"] = r["id"] in sized
        if contact:
            r["phone"] = masked(r["phone"])
    return rows


def handoff(ident):
    """批发交销售并在 ERP 建报价草稿，定制交版师。重复转交返回原待办。"""
    with db() as c:
        row = c.execute(
            "select kind,summary,need_by,style from leads where id=?", (ident,)
        ).fetchone()
        if not row:
            raise ValueError("没有这条询单")
        demand = c.execute("select counts from demand where id=?", (ident,)).fetchone()
    kind, summary, need_by, code = row
    if kind == "优惠":
        raise ValueError("加微信的线索在微信里跟进，不进 ERP")
    own = style(code or None)
    # 定制出过工艺草稿的，把一句话版跟在后面，版师在 ERP 待办里就看得到。
    from . import craft

    request = {"id": ident, "summary": "　".join(x for x in (summary, craft.brief(summary)) if x), "kind": kind}
    if demand:
        request.update(matrix=codes(demand[0]), need_by=need_by or "")
    desk = "版师" if kind == "定制" else "销售"
    result = call(
        "lead",
        role="designer" if kind == "定制" else "sales",
        revision=own["revision"],
        quotation=own["quotation"],
        request=request,
    )
    with db() as c:
        # 只把待跟进的往前推，已处理的不被重复转交打回。
        c.execute("update leads set status='跟进中' where id=? and status='待跟进'", (ident,))
    return dict(result, 岗位=desk)


def accept(ident):
    """接单排产：报价生效，转销售订单，建工单草稿和补纱申请草稿。未封样时 ERP 会拒绝。

    客户填了交期、普通赶不上而加急赶得上时按加急落单，其余按普通。
    """
    with db() as c:
        row = c.execute(
            "select kind,need_by,style from leads where id=?", (ident,)
        ).fetchone()
        if not row or row[0] != "批发":
            raise ValueError("只有批发询单可以接单排产")
        if not c.execute("select 1 from demand where id=?", (ident,)).fetchone():
            raise ValueError("仅支持有数量矩阵的新版批发询单")
    need, own = row[1] or None, style(row[2] or None)
    handoff(ident)
    rush = False
    if need:
        plans = quote(ident)
        rush = plans["普通"]["on_time"] is False and plans["加急"]["on_time"] is True
    result = call(
        "order",
        revision=own["revision"],
        early=list(own["colors"]) if rush else [],
        request={"id": ident, "need_by": need or ""},
        today=asof(),
    )
    with db() as c:
        c.execute(
            "update leads set status='已接单',factory=? where id=?",
            (factories.main()["id"], ident),
        )
    return dict(result, 方案="加急" if rush else "普通")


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
        "去处": "组织者台（原经营工作台）· 待批事项",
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
    # 每天的实时试穿积分上限；设成 0 就不设每日上限，只剩单次限制（每轮 60 秒、60 积分、同一时间一面镜子）。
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
                ch not in SHOPS
                or not 0 <= refund <= pay
                or not r["order_id"]
                or r["style"] not in [x["revision"] for x in STYLES]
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
            入驻商户=c.execute("select count(*) from merchants").fetchone()[0],
            事件次数=dict(c.execute("select kind,count(*) from events group by kind")),
            询单=dict(c.execute("select kind,count(*) from leads group by kind")),
            来源=origin,
            今日试穿积分余量=left if tryon_budget() > 0 else "不设上限",
            已导入订单=n,
            已归因=linked,
            未归因=n - linked,
            净成交元=revenue / 100,
        )


def report():
    with ThreadPoolExecutor(2) as pool:
        jobs = [
            pool.submit(plan, None, early, due())
            for early in ((), CFG["colors"])
        ]
        base, fast = [j.result() for j in jobs]
    from .brief import render

    data = render(metrics(), base, fast, CFG["factory"], due())
    DATA.mkdir(parents=True, exist_ok=True)
    dest = DATA / "绒序经营简报.docx"
    pending = DATA / (uuid.uuid4().hex + ".docx")
    try:
        pending.write_bytes(data)
        pending.replace(dest)
    finally:
        pending.unlink(missing_ok=True)
    return dest
