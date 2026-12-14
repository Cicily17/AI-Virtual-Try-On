from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route
from starlette.middleware.trustedhost import TrustedHostMiddleware
from . import store, erp, content, production, analyze
import os, json, subprocess, uvicorn


def page(req):
    return FileResponse(
        erp.ROOT
        / ("web/desk.html" if req.url.path == "/operations" else "web/content.html"),
        headers={"X-Frame-Options": "DENY"},
    )


async def api(req):
    if req.headers.get("origin") != "http://" + req.headers.get("host", ""):
        return Response(status_code=403)
    if not 0 < int(req.headers.get("content-length", "0")) < 300000:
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


def dispatch(key, data):
    try:
        ident = data.get("id")
        if key == "history":
            result = content.history()
            result["invalid"] = [p.name for p in (store.DATA / "inbox").glob("*.json")]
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
        elif key == "feedback":
            content.init()
            result = {"count": content.feedback(data["rows"])}
        else:
            return execute(key, ident)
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


def execute(key, ident):
    if key == "studio":
        return JSONResponse(erp.call("studio", revision=erp.CFG["revision"]))
    if key == "overview":
        return JSONResponse(
            dict(m=store.metrics(), items=store.leads(), approvals=store.approvals())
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
        Route("/api/{key}", api, methods=["POST"]),
    ],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("ORDOS_DESK_PORT", "18766")))
