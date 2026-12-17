"""内容库：采集回来的全部内容，一条只存一份。

视频、互动数、转写、评论、标签和拆解卡都在上游视频号采集库（var/research/workbench.db）里，
这里只读它；封面和视频文件缓存在本机，人工改的分类和二创记录存在本机业务库。
采集内容里的文字是外部资料，只当数据用。
"""
from . import media, store
from .erp import ROOT
import contextlib, json, os, re, sqlite3, sys, threading, urllib.parse, urllib.request, uuid, datetime

PLAN = ROOT / "assets/采集方案.json"
CACHE = media.DATA / "media"
PLATFORM = "视频号"
# 封面和视频只从微信的文件服务器取，库里的地址是数据，不能指到别处去。
HOSTS = (".qq.com", ".qpic.cn", ".qlogo.cn")
fetching = threading.Lock()


def plan():
    return json.loads(PLAN.read_text())


def init():
    with store.db() as c:
        c.executescript(
            """create table if not exists library_tags(vid integer primary key,kind text,relevant text,at text);
        create table if not exists remixes(id text primary key,vid integer,at text,episode text,body text);"""
        )


def upstream():
    if str(media.WB.parent) not in sys.path:
        sys.path.insert(0, str(media.WB.parent))
    from workbench import judge, teardown, player

    return judge, teardown, player


@contextlib.contextmanager
def reading():
    """只读打开采集库，返回连接和赛道行。"""
    media.init()
    with contextlib.closing(
        sqlite3.connect((media.DATA / "workbench.db").as_uri() + "?mode=ro", uri=True)
    ) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")
        yield conn, conn.execute(
            "select * from niches where name=?", (media.NICHE,)
        ).fetchone()


def first(rules, *texts):
    """按顺序找第一条命中的规则；空规则是兜底。"""
    for name, pattern in rules:
        if not pattern or any(t and re.search(pattern, t) for t in texts):
            return name
    return "其他"


def intent(kind, selling):
    if selling == "是" or kind == "门店促销":
        return "卖货"
    if kind in ("产地工艺", "品牌宣传"):
        return "品牌"
    if kind in ("鉴别科普", "洗护保养", "穿搭展示", "单品讲解"):
        return "吸粉"
    return "待判"


def overrides():
    init()
    with store.db() as c:
        return {
            r[0]: dict(kind=r[1], relevant=r[2])
            for r in c.execute("select vid,kind,relevant from library_tags")
        }


def collect(conn, niche, only=None):
    """库里每条内容一行。判定（分位、倍数、上榜）沿用上游算法，分类按采集方案里的规则。"""
    judge, _, _ = upstream()
    p, nid = plan(), niche["id"]
    judged = {v["vid"]: v for v in judge.compute(conn, niche)["videos"]}
    snaps = {
        r["vid"]: r
        for r in conn.execute(
            "select s.* from snapshots s join (select vid,max(taken_at) t from snapshots group by vid) m"
            " on m.vid=s.vid and m.t=s.taken_at"
        )
    }
    words = {}
    for vid, word in conn.execute(
        "select distinct h.vid,k.word from search_hits h join keywords k on k.id=h.keyword_id where h.niche_id=?",
        (nid,),
    ):
        words.setdefault(vid, []).append(word)
    group = {w: g["组"] for g in p["关键词"] for w in g["词"]}
    tiers = dict(
        conn.execute(
            "select account_id,tier from niche_accounts where niche_id=?", (nid,)
        ).fetchall()
    )
    manual = overrides()
    gate = p["参考门槛"]
    rows = []
    for r in conn.execute(
        """select v.vid,v.account_name,v.account_id,v.text,v.published_at,v.duration,v.share_url,
        v.cover_url is not null cover, v.media_url is not null and v.media_key is not null media,
        l.relevant,l.selling,l.product,l.brand,l.audience,l.pain,l.angle,l.hook,l.cta,
        (select t.status='done' and length(coalesce(t.text,''))>0 from transcripts t where t.vid=v.vid) spoken,
        (select count(*) from comments c where c.vid=v.vid) replies,
        (select d.card is not null from teardowns d where d.niche_id=nv.niche_id and d.vid=v.vid) card,
        nv.added_at
        from videos v join niche_videos nv on nv.vid=v.vid and nv.niche_id=?
        left join labels l on l.vid=v.vid and l.niche_id=nv.niche_id and l.current=1
        order by v.published_at desc""",
        (nid,),
    ):
        vid = r["vid"]
        if only is not None and vid != only:
            continue
        j, s, own = judged.get(vid, {}), snaps.get(vid), manual.get(vid, {})
        text = r["text"] or ""
        relevant = own.get("relevant") or r["relevant"] or "未判"
        kind = own.get("kind") or (
            first(p["内容类型"], r["angle"]) if r["angle"] else first(p["内容类型"], text)
        )
        if relevant != "是" and not own.get("kind"):
            kind = "其他"
        tags = j.get("tags") or []
        pct, multiple = j.get("pct"), j.get("multiple")
        rows.append(
            dict(
                vid=vid,
                platform=PLATFORM,
                account=r["account_name"] or "",
                account_type=p.get("账号归类", {}).get(r["account_name"])
                or first(p["账号类型"], r["account_name"]),
                benchmark=tiers.get(r["account_id"]) == "benchmark",
                text=text,
                published=r["published_at"],
                duration=r["duration"],
                metrics=dict(
                    total=s["total"],
                    likes=s["likes"],
                    comments=s["comments"],
                    shares=s["shares"],
                    favorites=s["favorites"],
                    at=s["taken_at"],
                )
                if s
                else None,
                pct=round(pct, 1) if pct is not None else None,
                pct_basis=j.get("pct_basis"),
                multiple=round(multiple, 2) if multiple is not None else None,
                baseline_basis=j.get("baseline_basis"),
                tags=tags,
                evidence=j.get("evidence") or [],
                relevant=relevant,
                selling=r["selling"] or "",
                kind=kind,
                intent=intent(kind, r["selling"]) if relevant == "是" else "待判",
                angle=r["angle"] or "",
                hook=r["hook"] or "",
                cta=r["cta"] or "",
                audience=r["audience"] or "",
                pain=r["pain"] or "",
                product=r["product"] or "",
                share=r["share_url"] or "",
                keywords=words.get(vid, []),
                groups=sorted({group.get(w, "旧词与回流") for w in words.get(vid, [])}),
                has=dict(
                    cover=bool(r["cover"]),
                    video=bool(r["media"]) or (CACHE / f"{vid}.mp4").exists(),
                    transcript=bool(r["spoken"]),
                    comments=r["replies"],
                    card=bool(r["card"]),
                ),
                # 值得参考：相关、不是促销、有真实互动，并且上榜或相对水平够高。
                ref=bool(
                    relevant == "是"
                    and kind != "门店促销"
                    and s
                    and (
                        tags
                        or (pct or 0) >= gate["分位"]
                        or (multiple or 0) >= gate["倍数"]
                    )
                ),
                edited=bool(own),
                added=r["added_at"],
            )
        )
    return rows


def library():
    """整库一次给出，筛选和排序在页面上做。"""
    with reading() as (conn, niche):
        rows = collect(conn, niche)
        at, cost = conn.execute(
            "select max(ts),sum(amount) from api_calls where niche_id=?", (niche["id"],)
        ).fetchone()
        accounts = dict(
            conn.execute(
                "select tier,count(*) from niche_accounts where niche_id=? group by tier",
                (niche["id"],),
            ).fetchall()
        )
    p = plan()
    return dict(
        platform=PLATFORM,
        at=at,
        cost=round(cost or 0, 4),
        accounts=accounts,
        kinds=[k for k, _ in p["内容类型"]] + ["其他"],
        account_types=[k for k, _ in p["账号类型"]],
        starters=p["起号对标"],
        gate=p["参考门槛"],
        rows=rows,
    )


# ---------- 选题分析 ----------

LENGTHS = ((15, "15 秒以内"), (30, "15–30 秒"), (60, "30–60 秒"), (120, "1–2 分钟"), (10**9, "2 分钟以上"))
# 一组至少这么多条、来自这么多个账号，才拿来下判断；少于这个数只列出来。
ENOUGH, VOICES = 10, 4


def length(seconds):
    return next(name for top, name in LENGTHS if seconds < top) if seconds else ""


def insight(days=0, acct=""):
    """选题分析：只统计内容库里判为羊绒相关、有互动数的内容，不另外取数。
    每组给条数、账号数和中位数；样本少或大半来自同一个账号的标 thin，不进建议。互动不代表销量。"""
    from collections import Counter
    from statistics import median
    from . import content

    days = int(days or 0)
    data = library()
    since = (
        datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)
    ).strftime("%Y-%m-%dT%H:%M:%SZ") if days else ""
    rows = [
        x
        for x in data["rows"]
        if x["relevant"] == "是"
        and x["metrics"]
        and (not acct or x["account_type"] == acct)
        and (x["published"] or "") >= since
    ]
    used = Counter((e.get("source") or {}).get("vid") for e in content.history()["episodes"])
    mid = lambda values, digits=None: round(median(values), digits) if values else None

    def saved(group):
        # 互动太少时占比没有意义，只算 20 次以上的。
        return mid(
            [
                (x["metrics"]["favorites"] + x["metrics"]["shares"]) / x["metrics"]["total"]
                for x in group
                if x["metrics"]["total"] >= 20
            ],
            2,
        )

    def groups(key):
        found = {}
        for x in rows:
            if key(x):
                found.setdefault(key(x), []).append(x)
        out = []
        for name, group in found.items():
            voices = Counter(x["account"] for x in group)
            best = sorted(
                group, key=lambda x: (x["ref"], x["has"]["transcript"], x["metrics"]["total"]), reverse=True
            )
            out.append(
                dict(
                    name=name,
                    n=len(group),
                    accounts=len(voices),
                    total=mid([x["metrics"]["total"] for x in group]),
                    saved=saved(group),
                    multiple=mid([x["multiple"] for x in group if x["multiple"] is not None], 1),
                    refs=sum(x["ref"] for x in group),
                    thin=len(group) < ENOUGH
                    or len(voices) < VOICES
                    or voices.most_common(1)[0][1] * 2 > len(group),
                    made=sum(used[x["vid"]] for x in group),
                    vids=[x["vid"] for x in best],
                )
            )
        return sorted(out, key=lambda g: (g["thin"], -(g["total"] or 0)))

    dims = [
        dict(key="pain", name="顾客在犹豫什么", rows=groups(lambda x: x["pain"])),
        dict(key="kind", name="哪类内容有人看", rows=groups(lambda x: x["kind"])),
        dict(key="hook", name="开头怎么说", rows=groups(lambda x: "没有明显钩子" if x["hook"] == "无" else x["hook"])),
        dict(key="length", name="拍多长", rows=groups(lambda x: length(x["duration"]))),
        dict(key="account", name="谁在发", rows=groups(lambda x: x["account_type"])),
    ]
    for d in dims:
        d["missing"] = len(rows) - sum(g["n"] for g in d["rows"])
    total = mid([x["metrics"]["total"] for x in rows])
    by = {x["vid"]: x for x in rows}
    leads = []
    for g in dims[0]["rows"]:
        if g["thin"] or not total or g["total"] < total * 1.5:
            continue
        x = by[g["vids"][0]]
        leads.append(
            dict(
                g,
                times=round(g["total"] / total, 1),
                kinds=[k for k, _ in Counter(by[v]["kind"] for v in g["vids"]).most_common(2)],
                sample=dict(vid=x["vid"], account=x["account"], text=x["text"][:90], total=x["metrics"]["total"], transcript=bool(x["has"]["transcript"])),
            )
        )
    return dict(
        at=data["at"],
        platform=PLATFORM,
        all=len(data["rows"]),
        n=len(rows),
        accounts=len({x["account"] for x in rows}),
        total=total,
        saved=saved(rows),
        account_types=data["account_types"],
        enough=ENOUGH,
        voices=VOICES,
        dims=dims,
        leads=leads[:3],
    )


def item(vid):
    """一条内容的全部资料：文案、口播转写、评论、拆解卡、互动走势。"""
    vid = int(vid)
    _, teardown, _ = upstream()
    with reading() as (conn, niche):
        rows = collect(conn, niche, vid)
        if not rows:
            raise ValueError("内容库里没有这条")
        data = teardown.materials(conn, niche["id"], vid)
        deep = teardown.get_card(conn, niche["id"], vid)
        history = [
            dict(at=r["taken_at"], total=r["total"])
            for r in conn.execute(
                "select taken_at,total from snapshots where vid=? order by taken_at", (vid,)
            )
        ]
    init()
    with store.db() as c:
        made = [
            dict(id=r[0], at=r[1], episode=r[2], **json.loads(r[3]))
            for r in c.execute(
                "select id,at,episode,body from remixes where vid=? order by at desc", (vid,)
            )
        ]
    return dict(
        rows[0],
        transcript=data["transcript"] or [],
        transcript_note=data["transcript_note"] or "",
        form=data["form"],
        responses=[dict(text=x["text"], likes=x["likes"]) for x in data["comments"]],
        card=deep["card"] if deep else None,
        history=history,
        remixes=made,
    )


def tag(vid, kind="", relevant=""):
    """人工改分类。两项都留空就是撤回人工改动，回到自动判定。"""
    vid = int(vid)
    kinds = [k for k, _ in plan()["内容类型"]] + ["其他"]
    if (kind and kind not in kinds) or relevant not in ("", "是", "否"):
        raise ValueError("分类不在可选范围内")
    with reading() as (conn, niche):
        if not conn.execute(
            "select 1 from niche_videos where niche_id=? and vid=?", (niche["id"], vid)
        ).fetchone():
            raise ValueError("内容库里没有这条")
    init()
    with store.db() as c:
        if kind or relevant:
            c.execute(
                "insert into library_tags values(?,?,?,?) on conflict(vid) do update set kind=excluded.kind,relevant=excluded.relevant,at=excluded.at",
                (vid, kind, relevant, now()),
            )
        else:
            c.execute("delete from library_tags where vid=?", (vid,))
    return item(vid)


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def remember(vid, body, episode=""):
    """记下一次拆解二创：拆了什么、写成了哪份稿。"""
    init()
    ident = uuid.uuid4().hex[:12]
    with store.db() as c:
        c.execute(
            "insert into remixes values(?,?,?,?,?)",
            (ident, int(vid), now(), episode, json.dumps(body, ensure_ascii=False)),
        )
    return ident


# 二创稿里任何一段和原片连续相同超过这么多字，就提醒改写。
COPY = 12


def overlap(script, original):
    """二创稿每一段和原片最长的连续重合。只返回超过门槛的：[段号, 字数, 重合的字]。"""
    import difflib
    from . import materials

    plain = lambda t: re.sub(r"[\W_]+", "", t or "")
    base, found = plain(original), []
    for n, line in enumerate(script, 1):
        own = plain(materials.spoken(line))
        m = difflib.SequenceMatcher(None, own, base, autojunk=False).find_longest_match(
            0, len(own), 0, len(base)
        )
        if m.size >= COPY:
            found.append([n, m.size, own[m.a : m.a + m.size]])
    return found


def adopt(vid, title, script, notes="", teardown=None, style="", by="Mira"):
    """把按某条内容改写的口播存成草稿：核对素材编号，查和原片的重合，记一笔二创。
    只进「制作与审核」的待编辑，不送审。"""
    from . import content, materials, erp

    src = item(vid)
    own = erp.style(style or None)
    if not isinstance(script, list) or not all(isinstance(x, str) for x in script):
        raise ValueError("口播要按段给出")
    try:
        known = {x["id"] for x in materials.library(own["style"])} | {materials.PLAIN}
    except Exception:
        # 素材库读不到（ERP 没起）时不拦稿，编号留给人在编辑页核对。
        known = None
    clean, dropped = [], []
    for n, line in enumerate(script, 1):
        text, ids = materials.split(line.strip())
        if known is not None and ids and not set(ids) <= known:
            dropped.append(n)
            line = text
        clean.append(line.strip())
    same = overlap(clean, src["text"] + "".join(t["text"] for t in src["transcript"]))
    warn = f"按内容库 #{src['vid']}（{src['account']}）二创，只借结构。"
    if same:
        warn += "与原片重合：" + "、".join(f"第 {n} 段 {k} 字" for n, k, _ in same) + "，送审前要改写。"
    if dropped:
        warn += "第 " + "、".join(map(str, dropped)) + " 段的素材编号不在素材库里，已去掉，请重标。"
    if not isinstance(teardown, dict) or len(json.dumps(teardown, ensure_ascii=False)) > 6000:
        teardown = None
    ep = content.draft(
        title,
        clean,
        (warn + " " + " ".join(str(notes or "").split()))[:500],
        source=dict(
            vid=src["vid"], platform=src["platform"], account=src["account"], text=src["text"][:200]
        ),
        revision=own["revision"],
    )
    remember(
        src["vid"],
        dict(title=ep["title"], teardown=teardown, overlap=same, dropped=dropped, by=by),
        ep["id"],
    )
    return dict(episode=ep, overlap=same, dropped=dropped)


# ---------- 封面和视频文件 ----------


def allowed(url):
    u = urllib.parse.urlsplit(url or "")
    return u.scheme in ("http", "https") and (u.hostname or "").endswith(HOSTS)


class Guarded(urllib.request.HTTPRedirectHandler):
    """跟着跳转走也只能落在微信的文件服务器上。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def source(vid):
    with reading() as (conn, niche):
        return conn.execute(
            "select v.cover_url,v.media_url,v.media_key from videos v join niche_videos nv on nv.vid=v.vid"
            " where nv.niche_id=? and v.vid=?",
            (niche["id"], int(vid)),
        ).fetchone()


def cover(vid):
    """封面：本机有就用本机的，没有就取一次存下。取不到返回 None。"""
    path = CACHE / f"{int(vid)}.jpg"
    if path.exists():
        return path
    row = source(vid)
    if not row or not allowed(row["cover_url"]):
        return None
    try:
        req = urllib.request.Request(row["cover_url"], headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.build_opener(Guarded).open(req, timeout=10) as r:
            data = r.read(3_000_001)
    except Exception:
        return None
    if not data or len(data) > 3_000_000:
        return None
    keep(path, [data])
    return path


def video(vid):
    """视频文件：播放地址会过期，第一次看时整条取回、解密、存到本机。没有地址返回 None。"""
    path = CACHE / f"{int(vid)}.mp4"
    if path.exists():
        return path
    row = source(vid)
    if not row or not row["media_key"] or not allowed(row["media_url"]):
        return None
    _, _, player = upstream()
    with fetching:
        if path.exists():
            return path
        try:
            _, _, chunks = player.relay(row["media_url"], int(row["media_key"]), None, 30)
            head = next(chunks, b"")
            if not player.looks_like_mp4(head[:8]):
                raise ValueError("解不开")
            keep(path, iter_all(head, chunks), limit=400_000_000)
        except (player.Gone, player.Unreachable, ValueError, OSError):
            return None
    return path


def iter_all(head, rest):
    yield head
    yield from rest


def keep(path, chunks, limit=None):
    """先写临时文件再改名，读的人不会拿到半个文件。"""
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + "." + uuid.uuid4().hex[:6] + ".part")
    size = 0
    try:
        with open(tmp, "wb") as f:
            for block in chunks:
                size += len(block)
                if limit and size > limit:
                    raise ValueError("文件过大")
                f.write(block)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


# ---------- 采集方案 ----------


def scheme():
    """采集方案和它现在的成绩：每个词的状态、相关率、带回几条相关内容；从发现到拆解的漏斗。"""
    p = plan()
    with reading() as (conn, niche):
        nid = niche["id"]
        known = {
            r["word"]: r
            for r in conn.execute("select * from keywords where niche_id=?", (nid,))
        }
        good = dict(
            conn.execute(
                "select k.word,count(distinct h.vid) from search_hits h join keywords k on k.id=h.keyword_id"
                " join labels l on l.vid=h.vid and l.niche_id=h.niche_id and l.current=1 and l.relevant='是'"
                " where h.niche_id=? group by k.word",
                (nid,),
            ).fetchall()
        )
        rows = collect(conn, niche)
        current = dict(
            category=niche["category"] or "",
            audience=niche["audience"] or "",
            brief=niche["brief"] or "",
            core=json.loads(niche["core_terms"] or "[]"),
            exclude=json.loads(niche["exclude_words"] or "[]"),
            budget=niche["daily_budget"],
        )

    def word(w):
        k = known.get(w)
        return dict(
            word=w,
            status={"active": "在用", "candidate": "待试搜", "stopped": "已停"}.get(
                k["status"], k["status"]
            )
            if k
            else "未同步",
            relevance=k["relevance_rate"] if k else None,
            found=good.get(w, 0),
            note=(k["stop_reason"] or "") if k else "",
        )

    planned = {w for g in p["关键词"] for w in g["词"]} | {x["词"] for x in p["停用"]}
    relevant = [x for x in rows if x["relevant"] == "是"]
    return dict(
        goal=p["目标"],
        niche=p["赛道"],
        current=current,
        groups=[
            dict(name=g["组"], use=g["用途"], words=[word(w) for w in g["词"]])
            for g in p["关键词"]
        ],
        stopped=[dict(word(x["词"]), why=x["原因"]) for x in p["停用"]],
        extra=[word(w) for w in known if w not in planned],
        gate=p["参考门槛"],
        steps=p["步骤"],
        funnel=[
            ["采集到", len(rows)],
            ["羊绒相关", len(relevant)],
            ["有互动数", sum(bool(x["metrics"]) for x in relevant)],
            ["值得参考", sum(x["ref"] for x in rows)],
            ["有口播转写", sum(x["has"]["transcript"] for x in rows)],
            ["已拆解", sum(x["has"]["card"] for x in rows)],
        ],
    )


def apply(dry=True):
    """把采集方案同步到采集库：赛道设定、新词、停用词。只改设定，不调用付费接口。"""
    p = plan()
    s = scheme()
    cur, want = s["current"], p["赛道"]
    changes = []
    fields = [
        ("category", "--category", want["品类"]),
        ("audience", "--audience", want["人群"]),
        ("brief", "--brief", want["说明"]),
        ("core", "--core", want["核心词"]),
        ("exclude", "--exclude", want["排除词"]),
    ]
    args = []
    for key, flag, value in fields:
        if cur[key] != value:
            changes.append(f"赛道设定 {flag[2:]}：{cur[key] or '空'} → {value}")
            args += [flag, ",".join(value) if isinstance(value, list) else value]
    if args and not dry:
        media.wb("niche", "set", "--name", media.NICHE, *args)
    for g, shown in zip(p["关键词"], s["groups"]):
        new = [w["word"] for w in shown["words"] if w["status"] == "未同步"]
        if new:
            changes.append(f"加词（{g['组']}）：" + "、".join(new))
            if not dry:
                media.wb("kw", "add", "--niche", media.NICHE, "--kind", g["词类"], *new)
    stop = [w["word"] for w in s["stopped"] if w["status"] in ("在用", "待试搜")]
    if stop:
        changes.append("停用：" + "、".join(stop))
        if not dry:
            media.wb("kw", "set", "--niche", media.NICHE, "--status", "stopped", *stop)
    return changes


def warm():
    """把库里现有的封面和带播放地址的视频都存到本机。只下载文件，不调用付费接口。"""
    with reading() as (conn, niche):
        rows = collect(conn, niche)
    done = dict(cover=0, video=0, failed=[])
    for x in rows:
        if x["has"]["cover"]:
            done["cover"] += bool(cover(x["vid"]))
        if x["has"]["video"]:
            if video(x["vid"]):
                done["video"] += 1
            else:
                done["failed"].append(x["vid"])
    return done


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "plan"
    if cmd == "plan":
        live = "--apply" in sys.argv
        rows = apply(dry=not live)
        print("\n".join(rows) or "采集库已和方案一致")
        print("已同步" if live and rows else "" if live else "以上是将要做的改动，加 --apply 才写入")
    elif cmd == "warm":
        print(json.dumps(warm(), ensure_ascii=False))
    elif cmd == "funnel":
        print(json.dumps(scheme()["funnel"], ensure_ascii=False))
    else:
        raise SystemExit("用法：python3 -B -m services.library plan [--apply] | warm | funnel")
