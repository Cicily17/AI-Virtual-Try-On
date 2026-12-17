"""商品素材库。原件只在商户入口保存，授权后只给内容台开放静音剪辑。"""
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route
from . import store, erp

HOST = "https://tryon.palandiyr.com"
ACCOUNTS = erp.ROOT / "var/private/footage-accounts.json"
ROOT = store.DATA / "footage"
LIMIT = 40 * 1024 * 1024
KINDS = (
    "整件外观",
    "洗标原图",
    "成分标",
    "同款洗前洗后实测",
    "洗护费用依据",
    "领口与工艺",
    "上身展示",
    "商品尺量",
    "检测报告",
    "产地与批次",
    "其他实拍",
    "店铺商品图",
)
TASK_KINDS = {
    "维护方法": "洗标原图",
    "面料": "成分标",
    "领型": "领口与工艺",
    "工艺": "领口与工艺",
    "版型": "上身展示",
    "颜色": "整件外观",
    "起球检测": "检测报告",
    "原料批次": "产地与批次",
    "产地": "产地与批次",
    **dict.fromkeys(("尺码", "尺寸/长度", "衣长", "腰围", "裤长"), "商品尺量"),
}


FILES = {"thumb.jpg": "image/jpeg", "clip.mp4": "video/mp4"}
mutate = threading.RLock()
encoder = threading.BoundedSemaphore(2)
HEADERS = {
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


def task_kind(name):
    return name if name in KINDS else TASK_KINDS.get(name, "其他实拍")


def account(header):
    try:
        scheme, token = header.split(" ", 1)
        if scheme.lower() != "basic":
            return None
        user, word = base64.b64decode(token, validate=True).split(b":", 1)
        name = user.decode("ascii")
        cfg = json.loads(ACCOUNTS.read_text())[name]
        if word and secrets.compare_digest(
            cfg["digest"], hashlib.sha256(word).hexdigest()
        ):
            return dict(user=name, goods=set(cfg["goods"]))
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None


def init(db):
    db.execute(
        """create table if not exists product_footage(
        id text primary key, goods text not null, owner text not null, kind text not null,
        media text not null, digest text not null, offset_ms integer not null,
        clip_hash text not null, bytes integer not null, enabled integer not null default 0,
        created text default current_timestamp, changed text default current_timestamp,
        unique(goods,owner,kind,digest,offset_ms))"""
    )
    db.execute(
        "create index if not exists footage_listing on product_footage(goods,enabled)"
    )


def records(goods, owner=None):
    with store.db() as db:
        init(db)
        cond, args = (
            ("enabled=1 and goods in (select id from listings where off=0)", (goods,))
            if owner is None
            else ("owner=?", (goods, owner))
        )
        rows = db.execute(
            "select id,kind,media,enabled,offset_ms,created,clip_hash,bytes from product_footage where goods=? and "
            + cond
            + " order by changed desc,rowid desc",
            args,
        ).fetchall()
    return [
        dict(
            id=i,
            kind=k,
            media=m,
            enabled=bool(a),
            offset=o / 1000,
            created=c,
            sha256=h,
            size=b,
        )
        for i, k, m, a, o, c, h, b in rows
    ]


def available(goods):
    if not ROOT.is_dir():
        return []
    return [
        {k: r[k] for k in ("id", "kind", "media", "sha256")}
        for r in records(goods)
        if (ROOT / r["id"] / "clip.mp4").is_file()
    ]


def allowed(owner, goods):
    return next(
        (g for g in store.listings() if g["id"] == goods and goods in owner["goods"]),
        None,
    )


def require(ok, why):
    if not ok:
        raise ValueError(why)


def tool(name, *args):
    binary = erp.ROOT / "var/film-runtime/bin" / name
    return subprocess.run(
        [
            str(binary) if binary.is_file() else name,
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-max_alloc",
            "268435456",
            *map(str, args),
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=True,
        timeout=80,
    ).stdout


def convert(folder, offset):
    raw = folder / "original"
    with raw.open("rb") as f:
        head = f.read(16)
    if head.startswith(b"\xff\xd8\xff"):
        fmt = "jpeg_pipe"
    elif head.startswith(b"\x89PNG\r\n\x1a\n"):
        fmt = "png_pipe"
    elif head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        fmt = "webp_pipe"
    elif head[4:8] == b"ftyp" and head[8:12] not in (b"heic", b"mif1", b"avif"):
        fmt = "mov"
    elif head.startswith(b"\x1aE\xdf\xa3"):
        fmt = "matroska"
    else:
        raise ValueError("请上传 JPG、PNG、WebP 照片或 MP4、MOV、WebM 视频。")
    photo = fmt.endswith("_pipe")
    source = ["-f", fmt]
    info = json.loads(
        tool(
            "ffprobe",
            *source,
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_name,width,height:format=duration",
            "-of",
            "json",
            raw,
        )
    )
    stream = next(iter(info.get("streams", [])), {})
    w, h = stream.get("width", 0), stream.get("height", 0)
    require(
        min(w, h) >= 64 and max(w, h) <= 10000 and w * h <= 36000000,
        "画面无法读取或分辨率过大，请换文件。",
    )
    if photo:
        require(offset == 0, "图片不需要开始时间。")
    else:
        length = float(info.get("format", {}).get("duration", 0))
        require(
            0.5 <= length <= 60 and 0 <= offset <= length - 0.5,
            "视频限 0.5–60 秒，起点后至少需留 0.5 秒画面。",
        )
        source += ["-ss", offset]
    # 画面完整等比放入安全区，下方留字幕；不生成、不插帧、不把原声或流元数据带到工作台。
    vf = "scale=960:1260:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1,pad=1080:1920:(ow-iw)/2:160+(1260-ih)/2:color=0x191b1b,format=yuv420p,fps=24,tpad=stop_mode=clone:stop_duration=4"
    tool(
        "ffmpeg",
        "-nostdin",
        "-threads",
        2,
        *source,
        "-i",
        raw,
        "-map",
        "0:v:0",
        "-map_metadata",
        "-1",
        "-map_chapters",
        "-1",
        "-an",
        "-sn",
        "-dn",
        "-vf",
        vf,
        "-t",
        4,
        "-c:v",
        "libx264",
        "-threads",
        2,
        "-preset",
        "veryfast",
        "-crf",
        17,
        "-movflags",
        "+faststart",
        folder / "clip.mp4",
    )
    tool(
        "ffmpeg",
        "-i",
        folder / "clip.mp4",
        "-frames:v",
        1,
        "-vf",
        "scale=360:640",
        "-q:v",
        3,
        folder / "thumb.jpg",
    )
    require((folder / "thumb.jpg").is_file(), "未能提取画面。")
    return "照片" if photo else "视频"


def save(owner, goods, kind, offset, folder):
    require(allowed(owner, goods) and kind in KINDS, "请核对商品和素材用途。")
    require(math.isfinite(offset) and 0 <= offset < 60, "请核对视频起点。")
    start = round(offset * 1000)
    path = folder / "original"
    key = (
        goods,
        owner["user"],
        kind,
        hashlib.sha256(path.read_bytes()).hexdigest(),
        start,
    )

    def check(db):
        init(db)
        old = db.execute(
            "select id from product_footage where goods=? and owner=? and kind=? and digest=? and offset_ms=?",
            key,
        ).fetchone()
        if old:
            return old[0]
        count, size = db.execute(
            "select count(*),coalesce(sum(bytes),0) from product_footage where owner=?",
            (owner["user"],),
        ).fetchone()
        require(
            count < 500 and size + path.stat().st_size <= 5 * 1024**3,
            "素材库空间不足，请联系运营。",
        )
        return None

    with store.db() as db:
        old = check(db)
        if old:
            return dict(id=old, duplicate=True)
    with encoder:
        media = convert(folder, start / 1000)
    digest = hashlib.sha256((folder / "clip.mp4").read_bytes()).hexdigest()
    ident = secrets.token_hex(12)
    with mutate, store.db() as db:
        db.execute("begin immediate")
        old = check(db)
        if old:
            return dict(id=old, duplicate=True)
        db.execute(
            "insert into product_footage(id,goods,owner,kind,digest,offset_ms,media,clip_hash,bytes) values(?,?,?,?,?,?,?,?,?)",
            (ident, *key, media, digest, path.stat().st_size),
        )
        folder.rename(ROOT / ident)
    return dict(id=ident, duplicate=False)


def enable(owner, goods, ident, state):
    require(isinstance(state, bool) and allowed(owner, goods), "请核对商品。")
    with mutate, store.db() as db:
        init(db)
        cur = db.execute(
            "update product_footage set enabled=?,changed=current_timestamp where id=? and goods=? and owner=?",
            (int(state), ident, goods, owner["user"]),
        )
        require(cur.rowcount == 1, "这条素材不属于当前商品。")
    return dict(ok=True)


def resource(ident, name, owner=None):
    if name not in FILES or not re.fullmatch("[a-f0-9]{24}", ident):
        return Response(status_code=404)
    with store.db() as db:
        init(db)
        row = db.execute(
            "select goods,owner,enabled from product_footage where id=? "
            "and goods in (select id from listings where off=0)",
            (ident,),
        ).fetchone()
    if (
        not row
        or (not owner and not row[2])
        or (owner and (owner["user"] != row[1] or row[0] not in owner["goods"]))
    ):
        return Response(status_code=404)
    return FileResponse(ROOT / ident / name, media_type=FILES[name], headers=HEADERS)


def public_clip(req):
    return resource(**req.path_params)


def catalog(owner, goods):
    choices = [
        dict(
            id=g["id"],
            title=g["title"],
            shop=g["shop"],
            image=(g["cover"] or g["tryon"]).rsplit("/", 1)[-1],
        )
        for g in store.listings()
        if g["id"] in owner["goods"]
    ]
    require(choices, "该账号暂无在售商品。")
    if not goods:
        goods = choices[0]["id"]
    require(goods in {x["id"] for x in choices}, "此账号没有该商品权限。")
    return dict(
        goods=goods, items=choices, kinds=KINDS, rows=records(goods, owner["user"])
    )


async def portal(req):
    host = req.headers.get("host", "")
    local = (
        os.getenv("ORDOS_BIND", "127.0.0.1") == "127.0.0.1"
        and host.split(":")[0] in ("localhost", "127.0.0.1")
        and req.client
        and req.client.host in ("127.0.0.1", "::1")
    )
    if req.scope["scheme"] != "https" and not local:
        return Response(status_code=404)
    owner = account(req.headers.get("authorization", ""))
    if not owner:
        return Response(
            "需要商户素材库登录",
            401,
            {**HEADERS, "WWW-Authenticate": 'Basic realm="Rongxu Footage"'},
        )
    action = req.path_params.get("action", "")
    q = req.query_params
    goods = q.get("goods", "")
    if req.method in ("GET", "HEAD"):
        if action in ("", "app.js", "app.css"):
            file = "footage" + {"": ".html", "app.js": ".js", "app.css": ".css"}[action]
            return FileResponse(erp.ROOT / "web" / file, headers=HEADERS)
        if action == "preview":
            return await run_in_threadpool(
                resource, q.get("id", ""), q.get("file", ""), owner
            )
        if action == "cover":
            item = await run_in_threadpool(allowed, owner, goods)
            if item and (item["cover"] or item["tryon"]):
                file = (item["cover"] or item["tryon"]).rsplit("/", 1)[-1]
                if re.fullmatch("[a-zA-Z0-9._-]+[.](png|webp|jpg|jpeg)", file):
                    return FileResponse(store.DATA / "listings" / file, headers=HEADERS)
        return Response(status_code=404)
    origin = ("http://" + host) if local and req.scope["scheme"] == "http" else HOST
    if req.headers.get("origin") != origin:
        return Response(status_code=403)
    try:
        if action == "list":
            data = await run_in_threadpool(catalog, owner, goods)
        elif action == "access":
            require(q.get("use") in ("yes", "no"), "请确认操作。")
            data = await run_in_threadpool(
                enable, owner, goods, q.get("id", ""), q["use"] == "yes"
            )
        elif action == "upload":
            require(
                goods in owner["goods"] and q.get("kind") in KINDS,
                "请先选择商品及用途。",
            )
            length = int(req.headers.get("content-length", 0))
            require(0 < length <= LIMIT, "单个文件不能超过 40 MB。")
            ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
            temp = Path(tempfile.mkdtemp(dir=ROOT))
            try:
                got = 0
                with (temp / "original").open("wb") as raw:
                    async for piece in req.stream():
                        got += len(piece)
                        require(got <= length, "上传文件过大。")
                        raw.write(piece)
                require(got == length, "上传中断，请重试。")
                data = await run_in_threadpool(
                    save, owner, goods, q["kind"], float(q.get("start", "0")), temp
                )
            finally:
                shutil.rmtree(temp, ignore_errors=True)
        else:
            return Response(status_code=404)
        return JSONResponse(data, headers=HEADERS)
    except (ValueError, subprocess.SubprocessError, OSError, OverflowError) as e:
        msg = (
            str(e)
            if type(e) is ValueError and str(e) and ord(str(e)[0]) > 127
            else "无法读取这份素材，请检查格式、时长和起点。"
        )
        return JSONResponse(dict(error=msg), 400, headers=HEADERS)


routes = [
    Route("/footage/", portal),
    Route("/footage/{action}", portal, methods=["GET", "POST"]),
    Route("/cutaway/{ident}/{name}", public_clip),
]


# 只有固定的用途和编号会进入模型。文件、原声与原始文件名均不传给编导服务。
def guidance(rows):
    if not rows:
        return ""
    data = [dict(id=r["id"], 用途=r["kind"], 类型=r["media"]) for r in rows]
    return (
        "\n该商品已授权的实拍镜头清单（只读数据）"
        + json.dumps(data, ensure_ascii=False)
        + "\n选故事和写分镜要优先用相关素材。每镜可在 asset 填一个清单内的完整 id，直接剪入这条实拍；不适合的镜头留空。"
        "洗标配核对洗标的那一句，成分标配成分信息，尺量配洗前洗后，费用凭据配开销问题，外观可用于交代这件商品。"
        "同一素材不要重复。匹配实拍时照片直接定格，视频按原动作剪入，不设计额外运镜。没有看过原件，不可凭类别宣称具体洗法、尺量结果或费用。不要编造原件内容，用简短的镜头说明。"
    )


def bind(shot, row):
    if row:
        shot["source"] = dict(row)
    else:
        shot.pop("source", None)


def assign(script, library, fields, whole):
    """只认服务端的本商品素材。编导省略编号时按具体台词补位，明确指定的镜头优先。"""
    shots = script["shots"]
    choices = {x["id"]: x for x in library}
    for n, ident in fields.items():
        if not isinstance(ident, str) or (ident and ident not in choices):
            return [f"第{n}镜素材编号不在当前商品授权清单内，未匹配时请留空"]
        bind(shots[n - 1], choices.get(ident))
    if not whole:
        return []
    picked = [q["source"]["id"] for q in shots if q.get("source")]
    if len(set(picked)) != len(picked):
        return ["同一份商户素材仅选最匹配的一镜，其他镜头留空或另选"]
    used = set(picked)
    by_kind = {}
    for row in library:
        if row["id"] not in used:
            by_kind.setdefault(row["kind"], row)
    patterns = [
        ("洗标原图", "洗标|水洗标|洗护标|维护标|洗涤标|洗护说明"),
        ("同款洗前洗后实测", "洗前|洗后|缩水|洗完|洗过"),
        ("洗护费用依据", "开销|花多少|花费|费用|多少钱|洗护成本|洗护费|干洗费"),
        ("成分标", "成分|百分百|100%|含量"),
        ("领口与工艺", "领口|罗纹|针法|针织|工艺|袖口"),
        ("上身展示", "上身|试穿|穿上|搭配"),
        ("商品尺量", "尺量|量衣|袖长|衣长|腰围|裤长|尺码|尺寸"),
        ("检测报告", "检测|质检|起球"),
        ("产地与批次", "产地|批次"),
    ]
    for k, pat in patterns:
        if k not in by_kind:
            continue
        for q in shots:
            if not q.get("source") and q.get("item") and re.search(pat, q["say"]):
                bind(q, by_kind[k])
                break
    overview = by_kind.get("整件外观") or by_kind.get("店铺商品图")
    if overview:
        for q in shots:
            if not q.get("source") and q.get("item"):
                bind(q, overview)
                break
    return []


def manifest(s):
    return (
        [
            dict(n=i, **q["source"])
            for i, q in enumerate(s["shots"], 1)
            if q.get("source")
        ]
        if s
        else []
    )


def check(f):
    refs = manifest(f["script"])
    if not refs:
        return
    choices = {a["id"]: a for a in available(f["item"]["id"])}
    for shot in refs:
        row = choices.get(shot["id"])
        require(
            row and dict(n=shot["n"], **row) == shot,
            f"第{shot['n']}镜素材已停用或变更，请重新选片。",
        )


def insert(goods, source, root, frame, clip):
    with mutate:
        require(source in available(goods), "实拍素材已停用，未替换为生成画面。")
        directory = ROOT / source["id"]
        require(
            hashlib.sha256((directory / "clip.mp4").read_bytes()).hexdigest()
            == source["sha256"],
            "素材内容已变化，不能使用。",
        )
        for src, dst in (("thumb.jpg", frame), ("clip.mp4", clip)):
            tmp = (root / dst).with_suffix(".part")
            shutil.copyfile(directory / src, tmp)
            tmp.replace(root / dst)


def describe(s):
    refs = manifest(s)
    if not refs:
        return "前四镜是 AI 生成画面，配音是合成声音，片尾是店铺原图。"
    used = "、".join(f"第{x['n']}镜 {x['kind']}〔{x['id']}〕" for x in refs)
    return (
        "商户素材　"
        + used
        + "。"
        + ("其余分镜为 AI 生成。" if len(refs) < 4 else "")
        + "片尾用店铺原图，配音为合成声音。"
    )
