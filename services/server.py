from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route, Mount
from starlette.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool
from . import store, fitting
from .erp import ROOT
import os


PORT = int(os.getenv("ORDOS_PORT", "18765"))
FILES = {
    "/": "web/index.html",
    "/goods": "demo/C01/C01-jimeng.png",
    "/model": "demo/C01/C01-model.png",
    "/example": "demo/xmax/C01-compare.mp4",
    "/motion": "demo/xmax/input.mp4",
    "/poster": "demo/xmax/C01-compare.jpg",
}


async def page(req):
    f = ROOT / FILES[req.url.path]
    return FileResponse(
        f,
        media_type={
            ".jpg": "image/jpeg",
            ".mp4": "video/mp4",
            ".png": "image/png",
            ".html": "text/html",
        }[f.suffix],
    )


async def api(req):
    if req.headers.get("origin") != "http://" + req.headers.get("host", ""):
        return Response(status_code=403)
    action = req.path_params["action"]
    try:
        if not 0 < int(req.headers.get("content-length", 0)) <= 4096:
            return Response(status_code=413)
        data = await req.json()
        if action in ("open", "end"):
            if req.headers.get("content-type", "").split(";")[0] != "application/json":
                return Response(status_code=415)
            try:
                if action == "open":
                    if data.get("consent") is not True:
                        return Response(status_code=403)
                    result = await run_in_threadpool(fitting.open_room)
                else:
                    result = await run_in_threadpool(
                        fitting.close_room, data.get("session")
                    )
                    if result.get("spent"):
                        store.event("试穿完成")
                return JSONResponse(result, headers={"Cache-Control": "no-store"})
            except ValueError as exc:
                return JSONResponse({"error": str(exc)}, 409)
        if action == "start":
            store.event("访问")
            return JSONResponse(
                dict(
                    live=fitting.enabled(),
                    seconds=fitting.seconds,
                    points=fitting.points,
                )
            )
        if action == "play":
            store.event("回放")
            return JSONResponse({"ok": True})
        if action == "shop":
            url = store.shop(data["channel"])
            click = store.event("商品点击", data["channel"]) if url else None
            if click:
                url = url.replace("{click_id}", click)
            return JSONResponse({"url": url, "click": click})
        if action == "inquiry":
            return JSONResponse({"id": store.inquiry(data)})
    except (ValueError, AttributeError, TypeError, KeyError):
        return JSONResponse({"error": "请检查数量和需求说明"}, 400)
    except Exception:
        return JSONResponse({"error": "处理失败，请稍后再试"}, 502)
    return Response(status_code=404)


app = Starlette(
    routes=[Route(k, page) for k in FILES]
    + [
        Mount(
            "/sdk",
            app=StaticFiles(
                directory=ROOT / "demo/xmax/node_modules/@xmaxai/web-sdk/dist/browser"
            ),
        )
    ]
    + [Mount("/fit", app=StaticFiles(directory=ROOT / "web/fit"))]
    + [Route("/api/{action}", api, methods=["POST"])]
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
if __name__ == "__main__":
    import uvicorn

    if os.getenv("ORDOS_ASK_KEY") == "1":
        import getpass

        fitting.permanent = getpass.getpass("Xmax key (memory only): ").strip()
    uvicorn.run(app, host="127.0.0.1", port=PORT)
