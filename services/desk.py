from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route
from starlette.middleware.trustedhost import TrustedHostMiddleware
from . import store, erp, content, production, analyze, materials, factories, library
import os, json, subprocess, uvicorn, base64, secrets, re


def page(req):
    return FileResponse(
        erp.ROOT
        / ("web/desk.html" if req.url.path == "/operations" else "web/content.html"),
        headers={"X-Frame-Options": "DENY"},
    )


async def api(req):
    # 同源才收；配了 https 的公网地址（ORDOS_PUBLIC_HOST）时也认 https 来源，和试衣间一样。
    origin, host = req.headers.get("origin"), req.headers.get("host", "")
    public = os.getenv("ORDOS_PUBLIC_HOST", "")
    if origin != "http://" + host and not (public and origin == "https://" + public):
        return Response(status_code=403)
    # 上架要带一张商品图（页面先缩到 1280 像素以内），只给这一个动作放宽到 2 MB。
    limit = 2_000_000 if req.path_params["key"] in ("list_add", "list_image") else 300000
    if not 0 < int(req.headers.get("content-length", "0")) < limit:
        return Response(status_code=413)
    from starlette.concurrency import run_in_threadpool

    return await run_in_threadpool(dispatch, req.path_params["key"], await req.json())


def draft(req):
    ident = req.path_params["ident"]
    ep = content.get("episodes", ident)
    v = req.path_params["v"]
    if not 1 <= v <= ep.get("version", 0):
        return Response(status_code=404)
    path = production.folder(dict(ep, version=v)) / "成片/preview.mp4"
    if not path.is_file():
        return Response(status_code=404)
    return FileResponse(path)


def asset(req):
    """内容库的封面和视频：本机存过就直接给，没存过取一次存下。"""
    # 只给本页面用：别的网站嵌这个地址，不能让本机替它去取文件。
    if req.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        return Response(status_code=403)
    vid = req.path_params["vid"]
    path = (library.video if req.url.path.startswith("/media/") else library.cover)(vid)
    if not path:
        return Response(status_code=404)
    return FileResponse(path, headers={"Cache-Control": "private, max-age=86400"})


def picture(req):
    """组织者台列表里的商品图，和试衣间用同一个文件。"""
    name = req.path_params["name"]
    path = store.DATA / "listings" / name
    if not re.fullmatch(r"[a-f0-9]{12}(-[a-z0-9]{1,12})?\.(jpg|png|webp)", name) or not path.is_file():
        return Response(status_code=404)
    return FileResponse(path)


def room():
    """试衣间的对外地址，商户台和组织者台的链接都用它。
    ORDOS_ROOM_URL 填完整地址（带 http:// 或 https://）：试衣间不是 https，或者和商户台不在同一个域名时要填。
    不填就按隧道域名走 https，都没有就是本机。"""
    host = os.getenv("ORDOS_PUBLIC_HOST", "")
    return os.getenv("ORDOS_ROOM_URL", "").strip().rstrip("/") or (
        "https://" + host if host else "http://127.0.0.1:" + os.getenv("ORDOS_PORT", "18765")
    )


def dispatch(key, data):
    try:
        ident = data.get("id")
        if key == "history":
            result = content.history()
            result["invalid"] = [p.name for p in (store.DATA / "inbox").glob("*.json")]
            # 商户台要用的：入驻商户、可选的款、试衣间的对外地址。
            result.update(
                merchants=store.merchants(),
                styles=[{k: s[k] for k in ("style", "style_name")} for s in erp.STYLES],
                room=room(),
            )
        elif key == "enroll":
            result = store.enroll(data.get("name"), data.get("styles"))
        elif key == "mine":
            result = store.mine(ident)
        elif key == "terms":
            result = content.track.plan(data["query"].strip()[:55])
        elif key == "study":
            result = content.study(**data)
        elif key == "detail":
            result = content.detail(ident)
        elif key == "ai":
            result = analyze.analyze(ident)
        elif key == "choose":
            result = content.choose(ident, data["tag"], segments=data.get("segments"))
        elif key in ("send", "pack", "sync", "save", "finish"):
            result = production.update(
                key,
                ident,
                data.get("script"),
                data.get("notes", ""),
                data.get("stage", "脚本"),
                data.get("title"),
                data.get("expected"),
            )
        elif key == "materials":
            own = erp.style()
            result = dict(
                revision=own["revision"],
                style_name=own["style_name"],
                rows=materials.library(),
            )
        elif key == "library":
            result = library.library()
        elif key == "scheme":
            result = library.scheme()
        elif key == "item":
            result = library.item(data["vid"])
        elif key == "tag":
            result = library.tag(data["vid"], data.get("kind", ""), data.get("relevant", ""))
        elif key == "remix":
            result = analyze.remix(data["vid"], data.get("style", ""), data.get("ask", ""))
        elif key == "listings":
            result = store.listings(every=True)
        elif key == "list_parse":
            result = store.parse(data.get("text"))
        elif key == "list_add":
            result = store.list_add(data.get("text"), data.get("title"), data.get("kind"), data.get("image"))
        elif key == "list_image":
            result = store.list_image(ident, data.get("image"))
        elif key == "list_mark":
            result = store.list_mark(ident, data.get("pick"), data.get("offer"))
        elif key == "list_off":
            result = store.list_off(ident, bool(data.get("off", True)))
        elif key == "feedback":
            content.init()
            result = {"count": content.feedback(data["rows"])}
        else:
            return execute(key, ident, data)
        return JSONResponse(result)
    except Exception as exc:
        return JSONResponse(dict(error=explain(exc)), status_code=400)


def explain(exc):
    """把常见故障说成能照着处理的话，其余仍给笼统提示。"""
    if isinstance(exc, ValueError):
        return str(exc) or "请检查输入"
    if isinstance(exc, subprocess.TimeoutExpired):
        return "ERP 或本机工具响应超时，请确认 Docker 里的 ERP 在运行后重试"
    if isinstance(exc, FileNotFoundError):
        return "本机缺少依赖或文件：" + str(exc.filename or exc)
    if isinstance(exc, subprocess.CalledProcessError):
        return "本机工具执行失败：" + str(exc.cmd[0] if isinstance(exc.cmd, list) else exc.cmd)
    if isinstance(exc, RuntimeError):
        # 去掉异常类名，只留 ERP 给人看的那句话。
        text = str(exc).split("Error: ", 1)[-1] if "Error: " in str(exc) else str(exc)
        return "ERP 未完成：" + text[:200]
    return "未完成，请检查服务与输入（可运行 python -m services.preflight 自检）"


def execute(key, ident, data=None):
    if key == "reviews":
        # 审核队列只读：通过和退回由专家在 ERP 里做。
        titles = {e["id"]: e["title"] for e in content.history()["episodes"]}

        def title(t):
            own = production.TICKET.fullmatch(t["ticket"])
            # 工艺台按款版发起的工艺审核没有口播稿，标题写款版。
            return titles.get(own.group(1), "") if own else f'{t["revision"]} 款版（工艺台发起）'

        return JSONResponse(
            [
                dict(t, title=title(t))
                for t in erp.call("tickets", role="review")
                if not t["test"]
            ][-30:]
        )
    if key == "allot":
        return JSONResponse(store.allot(ident, (data or {}).get("factory")))
    if key == "studio":
        return JSONResponse(erp.call("studio", revision=erp.CFG["revision"]))
    if key == "overview":
        return JSONResponse(
            dict(
                m=store.metrics(),
                items=store.leads(contact=True),
                approvals=store.approvals(),
                merchants=store.merchants(),
                room=room(),
                plants=[factories.label(f) + ("　ERP 实算" if f.get("erp") else "　按表估算") for f in factories.every()],
            )
        )
    if key in ("approve", "reject"):
        return JSONResponse(store.decide(int(ident), key == "approve"))
    if key == "flow":
        return JSONResponse(erp.call("board"))
    if key == "report":
        return FileResponse(store.report())
    if key == "plan":
        return JSONResponse(store.quote(ident))
    if key == "assign":
        return JSONResponse(store.handoff(ident))
    if key == "accept":
        return JSONResponse(store.accept(ident))
    if key == "done":
        return JSONResponse(store.review(ident, "已处理"))
    return Response(status_code=404)


import asyncio
from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(app):
    async def watch():
        while True:
            await asyncio.to_thread(content.collect)
            await asyncio.sleep(30)

    task = asyncio.create_task(watch())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


app = Starlette(
    lifespan=lifespan,
    routes=[
        Route("/", page),
        Route("/operations", page),
        Route("/draft/{ident}/{v:int}", draft),
        Route("/cover/{vid:int}", asset),
        Route("/media/{vid:int}", asset),
        Route("/listing/{name}", picture),
        Route("/api/{key}", api, methods=["POST"]),
    ],
)


class Gate:
    """对外开放时，商户台和组织者台要口令（ORDOS_DESK_PASSWORD，浏览器弹框，用户名随意）。
    询单里有顾客手机号，组织者台能批准写 ERP，公网上不能谁都打开。本机不设就不拦。"""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        word = os.getenv("ORDOS_DESK_PASSWORD", "")
        if scope["type"] == "http" and word:
            given = dict(scope["headers"]).get(b"authorization", b"").decode("latin-1")
            try:
                ok = given.startswith("Basic ") and secrets.compare_digest(
                    base64.b64decode(given[6:]).decode().partition(":")[2].encode(), word.encode()
                )
            except ValueError:
                ok = False
            if not ok:
                await Response(
                    "需要口令", 401, {"WWW-Authenticate": 'Basic realm="rongxu", charset="UTF-8"'}
                )(scope, receive, send)
                return
        await self.app(scope, receive, send)


app.add_middleware(Gate)
# 对外开放时 ORDOS_PUBLIC_HOST 填公网域名，ORDOS_EXTRA_HOST 填另一个也放行的地址（服务器上是裸 IP），ORDOS_BIND 填 0.0.0.0。
# 12 月 16 日服务器上先这样改了，这里照着拿回来，免得从本机上传时盖掉。
PUBLIC = os.getenv("ORDOS_PUBLIC_HOST", "")
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"] + [h for h in [PUBLIC, os.getenv("ORDOS_EXTRA_HOST", "")] if h]
)
if __name__ == "__main__":
    if os.getenv("ORDOS_BIND", "127.0.0.1") != "127.0.0.1" and not os.getenv("ORDOS_DESK_PASSWORD"):
        raise SystemExit("对外开放商户台和组织者台前必须设置 ORDOS_DESK_PASSWORD（口令）")
    uvicorn.run(app, host=os.getenv("ORDOS_BIND", "127.0.0.1"), port=int(os.getenv("ORDOS_DESK_PORT", "18766")))
