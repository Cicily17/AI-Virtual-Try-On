from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route
from starlette.middleware.trustedhost import TrustedHostMiddleware
from . import store, erp, content, production, analyze
import os, json, uvicorn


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
        elif key == "study":
            result = content.study(**data)
        elif key == "detail":
            result = content.detail(ident)
        elif key == "ai":
            result = analyze.analyze(ident)
        elif key == "choose":
            result = content.choose(ident, data["tag"], segments=data.get("segments"))
        elif key in ("send", "pack", "sync", "save"):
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
        return JSONResponse(
            dict(
                error=str(exc)
                if isinstance(exc, ValueError)
                else "未完成，请检查服务与输入"
            ),
            status_code=400,
        )


def execute(key, ident):
    if key == "overview":
        return JSONResponse(dict(m=store.metrics(), items=store.leads()))
    if key == "flow":
        return JSONResponse(erp.call("board"))
    if key == "report":
        return FileResponse(store.report())
    if key == "plan":
        return JSONResponse(store.quote(ident))
    if key == "assign":
        return JSONResponse(store.handoff(ident))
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
