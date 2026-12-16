"""DIY 定制：顾客用对话说出想要的羊绒衫、外套或围巾，可以带图案花纹，出一张效果图，随后可直接试穿。

对话界面是开源组件 Deep Chat（web/fit/vendor）。这里只做转接：密钥留在服务端，
对话模型决定什么时候出图，图像模型出图，图片落在本机供试衣镜当参考图。
效果图只作沟通参考，不是商品图，也不代表能按此生产。
"""
import asyncio, base64, json, os, re, secrets, sys, threading, time
import httpx
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route
from . import store
from .erp import ROOT, clock

BASE = os.getenv("ORDOS_DIY_BASE", "https://api.openai-next.com/v1").rstrip("/")
# 出图模型。Seedance 是同一家的视频模型，出不了试穿要用的衣服图，所以这里用 Seedream。
IMAGE_MODEL = os.getenv("ORDOS_DIY_IMAGE_MODEL", "doubao-seedream-5-5-261028")
# 对话模型按顺序试，前一个通道不通就换下一个。
CHAT_MODELS = [
    m.strip()
    for m in os.getenv("ORDOS_DIY_CHAT_MODEL", "claude-sonnet-5-5,gpt-5.4-mini").split(",")
    if m.strip()
]
# 每天最多出多少张图，公开后防刷。
DAILY = int(os.getenv("ORDOS_DIY_DAILY", "60"))
# 一次对话最多出多少张图；同一张图最多重试几次。
PER_SESSION, TRIES = 12, 3
PUBLIC = os.getenv("ORDOS_PUBLIC_HOST", "")
# 对外开放时的现场试衣码，和开镜试穿用同一个。
CODE = os.getenv("ORDOS_ROOM_CODE", "")
KINDS = ("羊绒衫", "羊绒外套", "羊绒围巾")
# 密钥只从环境变量或本机 var/diy.key 读，不进仓库。回归用的隔离数据目录不读文件，免得测试花钱。
KEY = os.environ.pop("ORDOS_DIY_KEY", "").strip()
if not KEY and not os.getenv("ORDOS_DATA"):
    try:
        KEY = (ROOT / "var/diy.key").read_text().strip()
    except OSError:
        KEY = ""

DIR = store.DATA / "diy"
lock = threading.Lock()
sessions = {}
PROMPT = """你是「绒序」的羊绒定制顾问，帮顾客把想法变成一张效果图。只做三类：羊绒衫、羊绒外套、羊绒围巾。
- 顾客说出品类，再加颜色、领型版型、图案里的任意一项，就直接调用 generate_design 出图，不要反复追问。连品类都没有时只追问一句。
- 顾客上传了图案或花纹并想用上时，use_uploads 设为 true，并在 prompt 里写清图案放在哪里（满身提花、胸前刺绣、围巾两端等）。
- 顾客是在上一张设计稿上改（换颜色、改领型、挪图案）时，edit_last 设为 true，prompt 只写改什么、保持什么。
- prompt 用中文写给图像模型：品类、颜色、领型与版型、针法与质感、图案位置。不写人物和场景。
- reply 是给顾客的一句话：按什么出的图，还可以怎么改。不承诺价格、交期和成分含量。
- 其他品类或与定制无关的问题，说明目前只做这三类。
- 一律用简体中文，不超过两句。"""
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "generate_design",
            "description": "按顾客要求生成一张羊绒单品效果图",
            "parameters": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": list(KINDS)},
                    "title": {"type": "string", "description": "十个字以内的款名"},
                    "prompt": {"type": "string", "description": "给图像模型的中文画面描述"},
                    "use_uploads": {"type": "boolean", "description": "是否用顾客上传的图案花纹作参考"},
                    "edit_last": {"type": "boolean", "description": "是否在上一张设计稿上修改"},
                    "reply": {"type": "string", "description": "给顾客的一句话"},
                },
                "required": ["kind", "title", "prompt", "reply"],
            },
        },
    }
]
# 试衣镜要的是一件干净的衣服图：正面、完整、没有人。
FRAME = {
    "羊绒衫": "单件羊绒衫正面平铺完整展示，袖子自然摆放",
    "羊绒外套": "单件羊绒外套正面完整展示，衣长完整入画",
    "羊绒围巾": "单条羊绒围巾对折平铺完整展示，流苏入画",
}
SIZE = {"羊绒衫": "1728x2304", "羊绒外套": "1728x2304", "羊绒围巾": "2048x2048"}


class Refused(Exception):
    """上游没有给出可用结果，args[0] 是状态码。"""


def enabled():
    return bool(KEY)


def guard(req, limit):
    """只收本页面发来的 JSON，体积有上限。"""
    host, origin = req.headers.get("host", ""), req.headers.get("origin")
    if origin != "http://" + host and not (PUBLIC and origin == "https://" + PUBLIC):
        return Response(status_code=403)
    if req.headers.get("content-type", "").split(";")[0] != "application/json":
        return Response(status_code=415)
    try:
        size = int(req.headers.get("content-length", 0))
    except ValueError:
        size = 0
    if not 0 < size <= limit:
        return Response(status_code=413)


def session(ident):
    with lock:
        if ident not in sessions and len(sessions) >= 100:
            del sessions[min(sessions, key=lambda k: sessions[k]["seen"])]
        s = sessions.setdefault(ident, dict(turns=[], uploads=[], last=None, jobs={}, seen=0))
        s["seen"] = time.monotonic()
        return s


def used(add=0, what="图"):
    """今天已出图张数；what 换成「话」是今天的对话句数。"""
    DIR.mkdir(parents=True, exist_ok=True)
    path, day = DIR / "usage.json", clock()
    with lock:
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            data = {}
        today = data.get(day) if isinstance(data.get(day), dict) else {}
        count = max(0, int(today.get(what, 0)) + add)
        if add:
            path.write_text(json.dumps({day: dict(today, **{what: count})}, ensure_ascii=False))
        return count


def take(what, limit):
    """先占一个名额再去调模型，占不到返回 False。中间没有等待，多人同时来也不会超。"""
    if used(what=what) >= limit:
        return False
    used(1, what)
    return True


async def upstream(path, body, timeout):
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.post(
            BASE + path, json=body, headers={"Authorization": "Bearer " + KEY}
        )
    try:
        data = r.json()
    except ValueError:
        data = None
    if r.status_code != 200 or not isinstance(data, dict) or data.get("error"):
        # 留一行给看日志的人：哪个接口、什么状态、上游怎么说。
        print("DIY 上游未成功", path, body.get("model"), r.status_code, r.text[:200], file=sys.stderr)
        raise Refused(r.status_code)
    return data


async def ask(messages):
    """问对话模型，返回它的回复消息。"""
    for model in CHAT_MODELS:
        try:
            data = await upstream(
                "/chat/completions",
                dict(model=model, messages=messages, tools=TOOLS, max_tokens=700),
                70,
            )
            return data["choices"][0]["message"]
        except Exception:
            continue
    raise Refused(502)


async def paint(prompt, refs, size):
    """出一张图，返回图片字节。"""
    body = dict(
        model=IMAGE_MODEL,
        prompt=prompt,
        size=size,
        response_format="b64_json",
        output_format="jpeg",
        watermark=False,
    )
    if refs:
        body["image"] = refs
    try:
        data = await upstream("/images/generations", body, 240)
    except Refused as exc:
        if exc.args[0] != 400:
            raise
        # 有的通道不认这个尺寸，退回让模型自己定。
        data = await upstream("/images/generations", dict(body, size="2K"), 240)
    item = data["data"][0]
    if item.get("b64_json"):
        return base64.b64decode(item["b64_json"])
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
                r = await client.get(item["url"])
            if r.status_code == 200:
                return r.content
        except httpx.HTTPError:
            pass
        await asyncio.sleep(1 + attempt)
    raise ValueError("图片取回失败")


async def status(req):
    return guard(req, 4096) or JSONResponse(dict(live=enabled(), code=bool(CODE)))


async def chat(req):
    bad = guard(req, 3_000_000)
    if bad:
        return bad
    try:
        data = await req.json()
        ident = str(data.get("session", ""))
        text = str(data.get("text") or "").strip()[:600]
        images = data.get("images") or []
        if (
            not re.fullmatch("[a-f0-9]{32}", ident)
            or not isinstance(images, list)
            or len(images) > 3
            or any(
                not isinstance(u, str)
                or len(u) > 900_000
                or not re.match(r"data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+$", u)
                for u in images
            )
            or not (text or images)
        ):
            raise ValueError()
    except (ValueError, AttributeError):
        return JSONResponse({"error": "请写下想要的款式，或上传一张图案"}, 400)
    if not enabled():
        return JSONResponse({"error": "DIY 定制还没有接通出图服务"}, 503)
    if CODE and not secrets.compare_digest(str(data.get("code", "")).encode(), CODE.encode()):
        return JSONResponse({"error": "试衣码不正确"}, 403)
    # 对话也花模型额度，句数按出图上限的十倍封顶。
    if not take("话", DAILY * 10):
        return JSONResponse({"error": "今天的定制对话次数已用完，可以先留言给版师"}, 429)
    s = session(ident)
    if images:
        s["uploads"] = (s["uploads"] + images)[-3:]
    note = f"\n本次会话：顾客已上传 {len(s['uploads'])} 张图案。"
    if s["last"]:
        note += f"上一张设计稿是「{s['last']['label']}」（{s['last']['kind']}）。"
    said = text or "（只上传了图案，没有附文字）"
    content = [{"type": "text", "text": said}] + [
        {"type": "image_url", "image_url": {"url": u}} for u in images
    ]
    try:
        message = await ask(
            [{"role": "system", "content": PROMPT + note}]
            + s["turns"][-12:]
            + [{"role": "user", "content": content if images else said}]
        )
        call = (message.get("tool_calls") or [None])[0]
        args = json.loads(call["function"]["arguments"]) if call else None
        if not isinstance(args, dict):
            args = None
    except Exception:
        return JSONResponse({"error": "对话服务暂时不可用，请稍后再试"}, 502)
    s["turns"].append(
        {"role": "user", "content": said + (f"（附 {len(images)} 张图案）" if images else "")}
    )
    if not args:
        reply = message.get("content") or ""
        if isinstance(reply, list):
            # 有的通道把回复拆成几段。
            reply = "".join(str(x.get("text", "")) for x in reply if isinstance(x, dict))
        reply = str(reply).strip() or "可以再说说想要的品类、颜色或图案吗？"
        s["turns"].append({"role": "assistant", "content": reply})
        return JSONResponse({"text": reply})
    kind = args.get("kind") if args.get("kind") in KINDS else KINDS[0]
    title = str(args.get("title") or kind).strip()[:20]
    reply = str(args.get("reply") or "").strip() or "好的，按您说的出图。"
    job = secrets.token_hex(8)
    s["jobs"] = {
        job: dict(
            kind=kind,
            label=title,
            prompt=str(args.get("prompt") or said)[:800],
            uploads=bool(args.get("use_uploads")),
            edit=bool(args.get("edit_last")),
            tries=0,
        )
    }
    s["turns"].append({"role": "assistant", "content": f"{reply}（已提交出图：{title}）"})
    return JSONResponse(dict(text=reply, job=job, title=title, kind=kind))


async def make(s, spec):
    """出一张图并落盘。名额在进来之前已占，没出成就退回去。"""
    try:
        refs = []
        if spec["edit"] and s["last"]:
            last = s["last"]["file"]
            kind = "jpeg" if last.endswith(".jpg") else "png"
            refs.append(
                f"data:image/{kind};base64,"
                + base64.b64encode((DIR / last).read_bytes()).decode()
            )
        if spec["uploads"]:
            refs += s["uploads"]
        prompt = (
            spec["prompt"]
            + ("。在参考图这件单品上修改，其余保持不变" if refs and spec["edit"] and s["last"] else "")
            # 上传的图案只取花纹，不然样布会被画进成品图里。
            + ("。参考图只取图案花纹，画面里只有这一件单品，不出现样布或其他物品" if spec["uploads"] and s["uploads"] else "")
            + f"。{FRAME[spec['kind']]}，居中，浅灰白纯色背景，没有模特和人体，没有文字和水印，"
            "电商产品图，柔和自然光，羊绒的细腻绒面质感。"
        )
        image = await paint(prompt, refs, SIZE[spec["kind"]])
        if image[:3] != b"\xff\xd8\xff" and image[:8] != b"\x89PNG\r\n\x1a\n":
            raise ValueError("返回的不是图片")
        ident = secrets.token_hex(8)
        name = ident + (".jpg" if image[:3] == b"\xff\xd8\xff" else ".png")
        DIR.mkdir(parents=True, exist_ok=True)
        (DIR / name).write_bytes(image)
    except BaseException as exc:
        print("DIY 出图未成功", type(exc).__name__, exc, file=sys.stderr)
        used(-1)
        spec["task"] = None
        raise
    s["last"] = dict(id=ident, file=name, label=spec["label"], kind=spec["kind"])
    s["made"] = s.get("made", 0) + 1
    spec["done"] = dict(id=ident, src="/diy/" + name, label=spec["label"], kind=spec["kind"])
    return spec["done"]


async def render(req):
    bad = guard(req, 4096)
    if bad:
        return bad
    try:
        data = await req.json()
        s = sessions.get(str(data.get("session", "")))
        spec = s["jobs"].get(str(data.get("job", ""))) if s else None
    except (ValueError, AttributeError):
        spec = None
    if not spec:
        return JSONResponse({"error": "这张图的请求已失效，请重新描述一次"}, 404)
    # 出好的图再来要，原样给回去：连接中途断了，顾客点「再试一次」不会再花一张。
    if spec.get("done"):
        return JSONResponse(spec["done"])
    if not spec.get("task"):
        if not enabled():
            return JSONResponse({"error": "DIY 定制还没有接通出图服务"}, 503)
        if spec["tries"] >= TRIES:
            return JSONResponse({"error": "这张图几次都没出成，请换个说法重新描述一次"}, 429)
        if s.get("made", 0) >= PER_SESSION:
            return JSONResponse({"error": "这次对话出的图已经到上限，可以先留言给版师"}, 429)
        if not take("图", DAILY):
            return JSONResponse({"error": "今天的出图额度已用完，可以先留言给版师"}, 429)
        spec["tries"] += 1
        spec["task"] = asyncio.ensure_future(make(s, spec))
    try:
        # 还在出的图，后来的请求一起等同一张；请求断了也让它出完。
        return JSONResponse(await asyncio.shield(spec["task"]))
    except Exception:
        return JSONResponse({"error": "这张图没出成，可以再试一次或换个说法"}, 502)


async def picture(req):
    name = req.path_params["name"]
    if not re.fullmatch(r"[a-f0-9]{16}\.(jpg|png)", name) or not (DIR / name).is_file():
        return Response(status_code=404)
    return FileResponse(
        DIR / name,
        media_type="image/jpeg" if name.endswith(".jpg") else "image/png",
        headers={"Cache-Control": "private, max-age=86400"},
    )


routes = [
    Route("/api/diy/status", status, methods=["POST"]),
    Route("/api/diy/chat", chat, methods=["POST"]),
    Route("/api/diy/render", render, methods=["POST"]),
    Route("/diy/{name}", picture),
]
