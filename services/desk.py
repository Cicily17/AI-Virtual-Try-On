from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route
from starlette.middleware.trustedhost import TrustedHostMiddleware
from . import operations, review_links, footage
from . import store, erp, content, production, analyze, materials, factories, library, film, craft, industry, industry_study
import os, subprocess, uvicorn, base64, secrets, re, threading, time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as Pending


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
    private = req.scope.get("research_admin", False)
    if private and (origin != industry_study.PORTAL.split("/atypica/")[0] or req.path_params["key"] not in (
        "industry", "industry_versions", "industry_check", "industry_release", "industry_study"
    )):
        return Response(status_code=403)
    if not private and origin != "http://" + host and not (public and origin == "https://" + public):
        return Response(status_code=403)
    # 上架要带一张商品图（页面先缩到 1280 像素以内），只给这一个动作放宽到 2 MB。
    limit = 2_000_000 if req.path_params["key"] in ("list_add", "list_image") else 300000
    if not 0 < int(req.headers.get("content-length", "0")) < limit:
        return Response(status_code=413)
    from starlette.concurrency import run_in_threadpool

    # 取通过 TrustedHost 和同源检查的本站入口，不接受表单传入的跳转地址。
    desk_url = os.getenv("ORDOS_DESK_URL", origin).rstrip("/")
    data = await req.json()
    if req.path_params["key"] == "industry_study" and isinstance(data, dict) and data.get("action") == "bind":
        if not private:
            return JSONResponse({"error": "仅支持私有 HTTPS 入口绑定。"}, status_code=403)
        try:
            result = await run_in_threadpool(industry_study.bind, data.get("credential"))
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        return JSONResponse(result, headers={"Cache-Control": "private, no-store"})
    if req.path_params["key"] == "industry_study" and industry_study.protected() and not private:
        if isinstance(data, dict) and data.get("action") == "list":
            status = await run_in_threadpool(industry_study.status)
            return JSONResponse(dict(status, tasks=[], portal=industry_study.PORTAL), headers={"Cache-Control":"no-store"})
        return JSONResponse({"error": "请在 HTTPS 调研管理入口登录。"}, status_code=403)
    response = await run_in_threadpool(dispatch, req.path_params["key"], data, desk_url)
    if req.path_params["key"] in ("review_version", "history") or not free(req.url.path):
        response.headers["Cache-Control"] = "private, no-store"
    return response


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


def reel(req):
    """故事片的画面、视频和成片。"""
    path = film.file(req.path_params["ident"], req.path_params["name"])
    return FileResponse(path, headers={"Cache-Control": "private, max-age=86400"}) if path else Response(status_code=404)


def script(req):
    name = req.url.path.removeprefix("/atypica/").lstrip("/") or "industry-admin.html"
    return FileResponse(erp.ROOT / "web" / name, headers={"Cache-Control": "no-cache"})


def picture(req):
    """商品图，和试衣间用同一个文件。组织者台的列表和制作页选商品时用。"""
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


# 写故事和试映有时超过代理单次等待时间。轮询同一个任务，避免重发计费请求。
workers = ThreadPoolExecutor(max_workers=4)
pending = {}
pending_lock = threading.Lock()


def film_job(key, data):
    with pending_lock:
        now = time.monotonic()
        for token, (at, job) in list(pending.items()):
            if job.done() and now - at > 900:
                pending.pop(token)
        if key == "film_wait":
            token = data.get("token")
            if token not in pending:
                raise ValueError("任务记录已过期，请到制作页查看已有片子")
            job = pending[token][1]
        else:
            if sum(not j.done() for _, j in pending.values()) >= 4:
                raise ValueError("编导正在忙，请稍候再试")
            token = secrets.token_hex(16)
            job = workers.submit(dispatch, key, dict(data, background=False))
            pending[token] = (now, job)
    try:
        result = job.result(timeout=5)
    except Pending:
        return JSONResponse(dict(pending=token))
    with pending_lock:
        pending.pop(token, None)
    return result


def dispatch(key, data, desk_url=""):
    try:
        ident = data.get("id")
        if key == "film_wait" or (key in ("film_chat", "film_screen") and data.get("background")):
            return film_job(key, data)
        if key == "industry":
            result = dict(packs=industry.packs(), goods=film.goods(), outcomes=industry.outcomes())
        elif key == "industry_study":
            result = industry_study.task(data)
        elif key == "industry_versions":
            result = industry.packs(history=True)
        elif key == "industry_check":
            result = industry.validate(data["pack"])
        elif key == "industry_release":
            result = industry.release(data)
        elif key == "review_version":
            result = review_links.snapshot(ident)
        elif key == "history":
            result = content.history()
            # 由审核单跳转时，旧稿即使不在最近 30 条内也能打开。
            if ident and re.fullmatch("[a-f0-9]{12}", str(ident)) and not any(ep["id"] == ident for ep in result["episodes"]):
                result["episodes"].append(content.get("episodes", ident))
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
            # 不带商户代号会查到没有归属的询单，那些只给组织者看。
            if not ident:
                raise ValueError("请先入驻")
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
                desk_url,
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
        elif key == "insight":
            result = library.insight(data.get("days", 0), data.get("acct", ""))
        elif key == "item":
            result = library.item(data["vid"])
        elif key == "tag":
            result = library.tag(data["vid"], data.get("kind", ""), data.get("relevant", ""))
        elif key == "remix":
            result = analyze.remix(data["vid"], data.get("style", ""), data.get("ask", ""))
        elif key == "films":
            result = film.board()
        elif key == "film_plan":
            result = film.preview(data.get("goods"), data.get("research"))
        elif key == "film_attach":
            result = film.attach(ident, data.get("n"), data.get("asset"), data.get("expected"))
        elif key == "film_assets":
            result = footage.available(store.listed(data.get("goods"))["id"])
        elif key == "film_compare":
            result = film.compare(data.get("ids"))
        elif key == "film":
            result = film.detail(ident)
        elif key == "film_chat":
            result = film.chat(ident, data.get("goods"), data.get("text"), data.get("research"))
        elif key == "film_screen":
            result = film.screen(ident, data.get("expected"))
        elif key == "film_make":
            result = film.make(ident)
        elif key == "film_redo":
            result = film.redo(ident, data.get("n"))
        elif key == "film_send":
            result = film.send(ident)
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
    if key == "ops_summary":
        return JSONResponse(dict(operations.summary(), room=room()))
    if key == "ops_leads":
        return JSONResponse(operations.leads(data or {}))
    if key == "ops_pipeline":
        return JSONResponse(operations.pipeline())
    if key == "ops_evidence":
        return JSONResponse(operations.evidence())
    if key == "ops_catalog":
        return JSONResponse(operations.catalog())
    if key == "ops_purchase":
        return JSONResponse(erp.call("ops_purchase", role="buyer"))
    if key == "reviews":
        return JSONResponse(operations.reviews())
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
    if key == "craft":
        return JSONResponse(craft.make(ident, bool((data or {}).get("again")), (data or {}).get("given")))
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

    async def sync_reviews():
        # 不让 ERP 故障阻塞内容台和文件导入。隔离测试只在测试指定的时机同步。
        import logging
        while True:
            await asyncio.sleep(60)
            try:
                await asyncio.to_thread(review_links.reconcile)
            except Exception:
                logging.getLogger("uvicorn.error").warning("审核同步未完成，下轮重试", exc_info=True)

    tasks = [asyncio.create_task(watch())]
    if not os.getenv("ORDOS_DATA") or os.getenv("ORDOS_SYNC_REVIEWS") == "1":
        tasks.append(asyncio.create_task(sync_reviews()))
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


app = Starlette(
    lifespan=lifespan,
    routes=[
        *footage.routes,
        Route("/", page),
        Route("/operations", page),
        Route("/operations.css", script),
        Route("/operations.js", script),
        Route("/ops-shell.js", script),
        Route("/industry-editor.js", script),
        Route("/draft/{ident}/{v:int}", draft),
        Route("/cover/{vid:int}", asset),
        Route("/media/{vid:int}", asset),
        Route("/listing/{name}", picture),
        Route("/research", page),
        Route("/industry.js", script),
        Route("/industry.css", script),
        Route("/industry-admin.html", script),
        Route("/atypica/", script),
        Route("/atypica/operations.css", script),
        Route("/atypica/ops-shell.js", script),
        Route("/atypica/industry-editor.js", script),
        Route("/atypica/api/{key}", api, methods=["POST"]),
        Route("/film.js", script),
        Route("/film/{ident}/{name}", reel),
        Route("/api/{key}", api, methods=["POST"]),
    ],
)


# 内容工作台用到的接口，对外不要口令（12 月 17 日用户定）。没列在这里的都算组织者台的，要口令。
OPEN = {
    "history", "review_version", "enroll", "mine", "terms", "study", "detail", "ai", "choose", "send", "pack", "sync", "save",
    "finish", "materials", "library", "scheme", "item", "tag", "remix", "feedback", "insight",
    "industry", "film_plan", "film_attach", "film_assets", "film_compare", "film_screen", "film_wait", "films", "film", "film_chat", "film_make", "film_redo", "film_send",
}


def free(path):
    """内容工作台的页面、接口、小样、封面视频，和试衣间本来就公开的商品图。"""
    return path in ("/", "/film.js", "/research", "/industry.js", "/industry.css") or path.startswith(("/draft/", "/cover/", "/media/", "/listing/", "/film/", "/footage/", "/cutaway/")) or (
        path.startswith("/api/") and path[5:] in OPEN
    )


class Gate:
    """对外开放时，组织者台要口令（ORDOS_DESK_PASSWORD，浏览器弹框，用户名随意），内容工作台不要。
    询单里有顾客手机号，组织者台能批准写 ERP，公网上不能谁都打开。本机不设就不拦；
    服务器上确定不要口令时设 ORDOS_DESK_OPEN=1（12 月 18 日用户定的，演示期间先开着），手机号打码。"""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        word = os.getenv("ORDOS_DESK_PASSWORD", "")
        if scope["type"] == "http" and scope["path"].startswith("/atypica/"):
            if scope["scheme"] != "https":
                await Response(status_code=404)(scope, receive, send)
                return
            given = dict(scope["headers"]).get(b"authorization", b"")
            try:
                user, _, password = base64.b64decode(given.removeprefix(b"Basic "), validate=True).partition(b":")
                ok = given.startswith(b"Basic ") and user == b"research" and industry_study.admin_ok(password)
            except ValueError:
                ok = False
            if not ok:
                await Response("需要调研管理员登录", 401, {"WWW-Authenticate": 'Basic realm="Rongxu Research"', "Cache-Control":"no-store"})(scope, receive, send)
                return
            scope["research_admin"] = True
            await self.app(scope, receive, send)
            return
        if scope["type"] == "http" and word and not free(scope["path"]):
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
    if os.getenv("ORDOS_BIND", "127.0.0.1") != "127.0.0.1" and not os.getenv("ORDOS_DESK_PASSWORD") and os.getenv("ORDOS_DESK_OPEN") != "1":
        raise SystemExit("对外开放商户台和组织者台前要设置 ORDOS_DESK_PASSWORD（口令）；确定不要口令就设 ORDOS_DESK_OPEN=1，手机号会打码")
    uvicorn.run(app, host=os.getenv("ORDOS_BIND", "127.0.0.1"), port=int(os.getenv("ORDOS_DESK_PORT", "18766")))
