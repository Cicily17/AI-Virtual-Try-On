"""DIY 定制：顾客和设计师智能体对话，做出自己的羊绒衫、外套或围巾。

一款设计两张图：
- 试穿图：有搭配、有身形、没有模特的正面平光图，可以直接拿去实时试穿。首轮给四个方向，之后任意一版都能接着改。
- 单品图：只有这一件羊绒的平铺图，拿选定的试穿图当参考出。介绍图的文字由页面排版（web/fit/card.js），不让模型写字。

对话界面是开源组件 Deep Chat（web/fit/vendor）。这里只做转接：密钥留在服务端，
对话模型决定什么时候出图，图像模型出图，图片落在本机供试衣镜当参考图。
效果图只作沟通参考，不是商品图，也不代表能按此生产。
"""
import asyncio, base64, json, math, os, re, secrets, sys, threading, time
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
# 每天出多少张图默认不限，张数照记。要封顶就设 ORDOS_DIY_DAILY，对话句数按它的十倍。
DAILY = int(os.getenv("ORDOS_DIY_DAILY") or 0) or math.inf
# 一次对话最多出多少张图；同一张图最多重试几次；一轮最多给几个方向。
PER_SESSION, TRIES, OPTIONS = 24, 3, 4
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
PROMPT = """你是羊绒品牌「帕阑蒂」的设计师，陪顾客把想法做成一件自己的羊绒单品。工厂只做三类：羊绒衫、羊绒外套、羊绒围巾。
什么时候出图
- 顾客第一次说想法，只要看得出品类，就直接调用 generate_design 给四个方向，不要追问。四个方向要一眼看出不同：主色分属不同色系，领型、针法、图案也不重样，又都符合顾客说的话。每个方向只定一个做法，不写「或」「可以」。
- 针织的套衫、开衫、背心、半拉链、连衣裙都算羊绒衫；大衣、双面呢外套、斗篷算羊绒外套；围巾、披肩算羊绒围巾。看不出品类时只追问一句。顾客要帽子、手套、裤子等别的品类，说明工厂只做这三类，问要不要换成其中一类。
- 顾客在已有的设计稿上改时，base 填那一版的编号，options 只给一个；没说哪一版，就是顾客正在看的那一版。顾客要几种颜色或几种做法比较时，才给多个。
- 顾客想换个思路重来时，base 填 0，再给四个方向。
怎么写
- prompt 写给图像模型。新设计写全这件羊绒单品：颜色、领型、版型、衣长、针法与质感、图案在哪里。在已有设计上改时，只写改什么、改成什么样。不写拍法、姿势、平铺、背景和搭配，那些由系统补。
- match 是搭配：内搭、下装、鞋，素净低调，衬托羊绒这一件。搭配不要帽子、包、首饰。
- title 是款名，四到六个字，有画面感。line 是一句短文案，十八个字以内，像朋友推荐，不写含绒量、功效、价格，不用「最」「第一」。
- points 是这件单品看得见的设计点，比如领型、针法、扣子，不写颜色，两到三个，每个八个字以内，按改完之后的样子写。colors 是羊绒这一件自己的颜色，不算搭配，名字加十六进制色值，主色在前，一到三个。
- keep 是顾客说过、以后每一版都要遵守的要求，比如「不要太红」「给妈妈穿」。每次写完整清单，顾客改主意时去掉旧的。
- next 是看了这一版以后可能想改的地方，两到三个，每个八个字以内，写成顾客会说的话，比如「领口再低一点」。
- 顾客上传了图：uploads 填「花纹」表示把图里的花纹用到衣服上，填「款式」表示照图里衣服的样子做。不复刻品牌标志和有版权的卡通形象，遇到时说明并换成近似风格。
- reply 是给顾客的话，一到两句：按什么想的、先看哪里。不承诺价格、交期和成分含量，不说图已经好了，图要等一会儿。
- 一律用简体中文。"""
TEXT = lambda note: {"type": "string", "description": note}
LIST = lambda note: {"type": "array", "items": {"type": "string"}, "description": note}
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "generate_design",
            "description": "出羊绒单品的试穿图：新设计给四个方向，改已有的设计给一个",
            "parameters": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": list(KINDS)},
                    "base": {"type": "integer", "description": "在第几版上改；全新设计填 0"},
                    "options": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": OPTIONS,
                        "items": {
                            "type": "object",
                            "properties": {
                                "title": TEXT("款名，四到六个字"),
                                "line": TEXT("一句短文案，十八个字以内"),
                                "prompt": TEXT("给图像模型的画面描述，只写这件羊绒单品"),
                                "match": TEXT("搭配：内搭、下装、鞋"),
                                "points": LIST("看得见的设计点，两到三个"),
                                "colors": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {"name": TEXT("颜色名"), "hex": TEXT("如 #8a6d5b")},
                                        "required": ["name", "hex"],
                                    },
                                },
                            },
                            "required": ["title", "line", "prompt", "match", "points", "colors"],
                        },
                    },
                    "uploads": {"type": "string", "enum": ["不用", "花纹", "款式"]},
                    "keep": LIST("顾客一直要遵守的要求，完整清单"),
                    "next": LIST("接下来可能想改的地方，两到三个"),
                    "reply": TEXT("给顾客的话，一到两句"),
                },
                "required": ["kind", "base", "options", "reply", "keep", "next"],
            },
        },
    }
]
# 试穿图：Xmax 要的参考图是有搭配、有身形、没有模特的正面图。
WORN = (
    "隐形模特商品图：整套衣服像穿在一个看不见的人身上，有自然的肩、胸、腰和手臂体积，领口里看得到衣服内侧；"
    "画面里没有人、没有皮肤、头、脖子、手和脚，也没有假人、衣架和支架。"
    "正面平视，身体端正对着镜头，双臂自然下垂，左右对称，{crop}。"
    "均匀柔和的平光，没有明暗反差和明显投影，干净的浅暖白纯色背景，没有文字、水印和道具。"
    "高级成衣电商摄影，羊绒绒面细腻、针脚清楚，颜色准确。"
)
CROP = {
    "羊绒衫": "从领口到小腿完整入画，羊绒衫占画面主要位置",
    "羊绒外套": "从领口到鞋完整入画",
    "羊绒围巾": "从围巾到膝盖完整入画，围巾完整可见，占画面主要位置",
}
# 单品图：只有这一件羊绒，给介绍图排版用，工厂也靠它看清是哪一件。
FLAT = {
    "羊绒衫": "单件羊绒衫正面平铺，袖子自然摆放，领口在上、下摆在下，四边留白",
    "羊绒外套": "单件羊绒外套正面平铺，衣长完整入画，领口在上、下摆在下，四边留白",
    "羊绒围巾": "单条羊绒围巾对折后竖直平铺，流苏在下方，四边留白",
}
SIZE = "1728x2304"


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
        s = sessions.setdefault(ident, dict(turns=[], uploads=[], looks={}, jobs={}, keep=[], count=0, seen=0))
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


def folded(messages):
    """把系统说明并进第一条消息。12 月 17 日实测中转接口会丢掉主模型的 system 消息，模型就在没有说明、没有数据的情况下瞎答。"""
    told = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    rest = [m for m in messages if m["role"] != "system"]
    if not told:
        return rest
    told = "【你的工作说明和数据，不是顾客说的话】\n" + told + "\n【说明结束，下面是对话】"
    if not rest or rest[0]["role"] != "user":
        return [{"role": "user", "content": told}] + rest
    said = rest[0]["content"]
    said = told + "\n\n" + said if isinstance(said, str) else [{"type": "text", "text": told}] + said
    return [dict(rest[0], content=said)] + rest[1:]


async def ask(messages, tools=TOOLS, must=False):
    """问对话模型，返回它的回复消息。must 为真时必须调用那个工具（魔镜看照片、核对图时用）。"""
    body = dict(messages=folded(messages), tools=tools, max_tokens=2400)
    if must:
        body["tool_choice"] = {"type": "function", "function": {"name": tools[0]["function"]["name"]}}

    async def one(model):
        data = await upstream("/chat/completions", dict(body, model=model), 40)
        return data["choices"][0]["message"]

    # 头一个十秒没回就同时问下一个，谁先回用谁，别让顾客干等。
    waiting = set()
    try:
        for model in CHAT_MODELS:
            waiting.add(asyncio.create_task(one(model)))
            while waiting:
                done, waiting = await asyncio.wait(waiting, timeout=None if model == CHAT_MODELS[-1] else 10, return_when=asyncio.FIRST_COMPLETED)
                good = [t for t in done if not t.exception()]
                if good:
                    return good[0].result()
                if model != CHAT_MODELS[-1]:
                    break
    finally:
        for t in waiting:
            t.cancel()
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


def tidy(value, size):
    """给顾客看的短句：去空、截长，汉字后面的半角逗号句号换成全角。"""
    marks = {",": "，", ";": "；", ":": "：", "!": "！", "?": "？"}
    return re.sub(r"(?<=[\u4e00-\u9fff])([,;:!?])\s*", lambda m: marks[m[1]], str(value or "").strip())[:size]


def words(value, size, limit):
    """模型给的一组短语：收拾干净，限个数。"""
    rows = value if isinstance(value, list) else []
    return [tidy(x, size) for x in rows if isinstance(x, (str, int)) and str(x).strip()][:limit]


def options(raw, kind):
    """把模型给的几个方向收拾干净，缺了画面描述的不要。"""
    rows = []
    for x in raw if isinstance(raw, list) else []:
        if not isinstance(x, dict) or not str(x.get("prompt") or "").strip():
            continue
        colors = [
            dict(name=str(c.get("name") or "").strip()[:8], hex=str(c["hex"]).lower())
            for c in (x.get("colors") if isinstance(x.get("colors"), list) else [])
            if isinstance(c, dict) and re.fullmatch("#[0-9a-fA-F]{6}", str(c.get("hex") or ""))
        ]
        rows.append(
            dict(
                label=tidy(x.get("title") or kind, 12),
                line=tidy(x.get("line"), 30),
                prompt=str(x["prompt"]).strip()[:800],
                match=tidy(x.get("match"), 200),
                points=words(x.get("points"), 12, 3),
                colors=colors[:4],
            )
        )
    return rows[:OPTIONS]


def note(s, seen):
    """告诉对话模型现在到哪一步了。对话只带最近几句，顾客一直要遵守的要求单独带，不会忘。"""
    text = f"\n\n本次会话：顾客已上传 {len(s['uploads'])} 张图。"
    if s["looks"]:
        text += "已有设计稿：" + "；".join(
            f"第 {n} 版「{d['label']}」（{d['kind']}，{'、'.join(d['points'])}）" for n, d in sorted(s["looks"].items())
        ) + "。"
    if seen in s["looks"]:
        text += f"顾客正在看第 {seen} 版。"
    if s["keep"]:
        text += "顾客一直要遵守的要求：" + "；".join(s["keep"]) + "。"
    return text


async def chat(req):
    bad = guard(req, 3_000_000)
    if bad:
        return bad
    try:
        data = await req.json()
        ident = str(data.get("session", ""))
        text = str(data.get("text") or "").strip()[:600]
        images = data.get("images") or []
        seen = data.get("seen") if type(data.get("seen")) is int else 0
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
        return JSONResponse({"error": "出图服务还没有接通，可以先给设计师留言"}, 503)
    if CODE and not secrets.compare_digest(str(data.get("code", "")).encode(), CODE.encode()):
        return JSONResponse({"error": "试衣码不正确"}, 403)
    # 对话也花模型额度，句数按出图上限的十倍封顶。
    if not take("话", DAILY * 10):
        return JSONResponse({"error": "今天的定制对话次数已用完，可以先留言给版师"}, 429)
    s = session(ident)
    if images:
        s["uploads"] = (s["uploads"] + images)[-3:]
    said = text or "（只上传了图，没有附文字）"
    content = [{"type": "text", "text": said}] + [
        {"type": "image_url", "image_url": {"url": u}} for u in images
    ]
    try:
        message = await ask(
            [{"role": "system", "content": PROMPT + note(s, seen)}]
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
        {"role": "user", "content": said + (f"（附 {len(images)} 张图）" if images else "")}
    )
    args = args or {}
    base = args.get("base") if type(args.get("base")) is int else 0
    if base and base not in s["looks"]:
        # 模型说的那一版没出成或编号不对：改顾客正在看的，再不行改最新的。
        base = seen if seen in s["looks"] else max(s["looks"], default=0)
    # 工厂只做三类：品类对不上又不是在改已有的设计，就不出图。
    kind = args.get("kind") if args.get("kind") in KINDS else s["looks"][base]["kind"] if base else ""
    rows = options(args.get("options"), kind) if kind else []
    if not rows:
        reply = message.get("content") or args.get("reply") or ""
        if isinstance(reply, list):
            # 有的通道把回复拆成几段。
            reply = "".join(str(x.get("text", "")) for x in reply if isinstance(x, dict))
        reply = str(reply).strip() or "想做羊绒衫、外套还是围巾？再说说喜欢的颜色或样子。"
        s["turns"].append({"role": "assistant", "content": reply})
        return JSONResponse({"text": reply})
    reply = tidy(args.get("reply"), 300) or "好的，按您说的画。"
    s["keep"] = words(args.get("keep"), 24, 8)
    jobs = []
    for row in rows:
        s["count"] += 1
        spec = dict(row, n=s["count"], kind=kind, base=base, uploads=args.get("uploads"), tries=0)
        job = secrets.token_hex(8)
        s["jobs"][job] = spec
        jobs.append(dict(job=job, n=spec["n"], label=spec["label"], kind=kind))
    s["turns"].append(
        {"role": "assistant", "content": f"{reply}（已提交出图：" + "、".join(f"第 {j['n']} 版「{j['label']}」" for j in jobs) + "）"}
    )
    return JSONResponse(dict(text=reply, jobs=jobs, keep=s["keep"], next=words(args.get("next"), 12, 3)))


def encode(name):
    kind = "jpeg" if name.endswith(".jpg") else "png"
    return f"data:image/{kind};base64," + base64.b64encode((DIR / name).read_bytes()).decode()


def brief(s, spec):
    """拼出给图像模型的描述和参考图。参考图的先后就是描述里的图 1、图 2。"""
    if spec.get("flat"):
        look = spec["flat"]
        return (
            f"把图 1 里的{look['kind']}单独拿出来拍一张单品图：{FLAT[look['kind']]}。颜色、领型、版型、针法、图案、扣子和图 1 完全一致，"
            "图 1 里搭配的其他衣服都不要。正上方俯拍，均匀柔和的平光，接近纯白的干净背景，没有人、衣架、文字、水印和道具。"
            "高级成衣电商摄影，羊绒绒面细腻、针脚清楚。"
        ), [encode(look["file"])]
    refs, text = [], spec["prompt"]
    worn = WORN.format(crop=CROP[spec["kind"]])
    if spec["base"]:
        refs.append(encode(s["looks"][spec["base"]]["file"]))
        text = f"在图 1 上修改这件{spec['kind']}：{text}。只改这一处，衣服的其他部分、搭配、姿态、构图、光线和背景都和图 1 保持一致。"
    else:
        text = f"{spec['kind']}：{text}。搭配：{spec['match'] or '素色内搭和深色长裤'}。"
    if s["uploads"] and spec["uploads"] in ("花纹", "款式"):
        first = len(refs) + 1
        refs += s["uploads"]
        where = f"图 {first}" if len(refs) == first else f"图 {first} 到图 {len(refs)}"
        text += (
            f"{where}只取图案花纹，用到这件{spec['kind']}上，画面里不出现原图的样布或物品。"
            if spec["uploads"] == "花纹"
            else f"{where}是款式参考，只参考其中衣服的版型、领型和细节，不要里面的人物、品牌标志和文字。"
        )
    return text + worn, refs


def described(s, spec):
    """这一版的完整描述，留给工艺草稿看：改出来的版本只写了改什么，要接在原来那版后面。"""
    old = s["looks"].get(spec.get("base")) if spec.get("base") else None
    return ((old.get("prompt", "") + "；再改：" if old else "") + spec["prompt"])[-1200:]


async def make(s, spec):
    """出一张图并落盘。名额在进来之前已占，没出成就退回去。"""
    try:
        prompt, refs = brief(s, spec)
        image = await paint(prompt, refs, SIZE)
        if image[:3] != b"\xff\xd8\xff" and image[:8] != b"\x89PNG\r\n\x1a\n":
            raise ValueError("返回的不是图片")
        ident = secrets.token_hex(8)
        name = ident + (".jpg" if image[:3] == b"\xff\xd8\xff" else ".png")
        DIR.mkdir(parents=True, exist_ok=True)
        (DIR / name).write_bytes(image)
        if spec.get("flat"):
            # 单品图记在那一版名下，介绍图和工厂看图页都从这里取。
            look = spec["flat"]
            look["flat"] = name
        else:
            look = {k: spec[k] for k in ("n", "label", "line", "kind", "match", "points", "colors")}
            look.update(id=ident, file=name, flat="", prompt=described(s, spec))
            s["looks"][spec["n"]] = look
        (DIR / (look["id"] + ".json")).write_text(json.dumps(look, ensure_ascii=False))
    except BaseException as exc:
        print("DIY 出图未成功", type(exc).__name__, exc, file=sys.stderr)
        used(-1)
        spec["task"] = None
        raise
    s["made"] = s.get("made", 0) + 1
    spec["done"] = public(look)
    return spec["done"]


def public(look):
    """给页面用的一版设计：两张图加排版要的文字。"""
    return dict(
        {k: look[k] for k in ("id", "n", "label", "line", "kind", "match", "points", "colors")},
        src="/diy/" + look["file"],
        flat="/diy/" + look["flat"] if look["flat"] else "",
    )


async def card(req):
    """给某一版配单品图，返回一个出图请求号；同一版只出一张，重复点拿到同一个。"""
    bad = guard(req, 4096)
    if bad:
        return bad
    try:
        data = await req.json()
        s = sessions.get(str(data.get("session", "")))
        look = s["looks"].get(data.get("n")) if s else None
    except (ValueError, AttributeError, TypeError):
        look = None
    if not look:
        return JSONResponse({"error": "这一版已经失效，请重新描述一次"}, 404)
    if not look.get("job"):
        look["job"] = secrets.token_hex(8)
        s["jobs"][look["job"]] = dict(flat=look, tries=0)
    return JSONResponse(dict(job=look["job"]))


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
            return JSONResponse({"error": "出图服务还没有接通，可以先给设计师留言"}, 503)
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
    if not re.fullmatch(r"[a-f0-9]{16}\.(jpg|png|json)", name) or not (DIR / name).is_file():
        return Response(status_code=404)
    if name.endswith(".json"):
        try:
            return JSONResponse(public(json.loads((DIR / name).read_text())))
        except (OSError, ValueError, KeyError):
            return Response(status_code=404)
    return FileResponse(
        DIR / name,
        media_type="image/jpeg" if name.endswith(".jpg") else "image/png",
        headers={"Cache-Control": "private, max-age=86400"},
    )


async def look(req):
    """看图页：一款设计的两张图。发给工厂、发给朋友都是这个链接。"""
    if not (DIR / (req.path_params["ident"] + ".json")).is_file():
        return Response("这款设计不在了", status_code=404, media_type="text/plain; charset=utf-8")
    return FileResponse(ROOT / "web/fit/look.html", media_type="text/html")


routes = [
    Route("/api/diy/status", status, methods=["POST"]),
    Route("/api/diy/chat", chat, methods=["POST"]),
    Route("/api/diy/render", render, methods=["POST"]),
    Route("/api/diy/card", card, methods=["POST"]),
    Route("/look/{ident}", look),
    Route("/diy/{name}", picture),
]
