from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route, Mount
from starlette.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool
from . import store, fitting
from .erp import ROOT, CFG, STYLES, need_by
import os, math, secrets


PORT = int(os.getenv("ORDOS_PORT", "18765"))
# 手机或展台访问：ORDOS_PUBLIC_HOST 填隧道域名（https），ORDOS_ROOM_CODE 是现场口令。
PUBLIC = os.getenv("ORDOS_PUBLIC_HOST", "")
CODE = os.getenv("ORDOS_ROOM_CODE", "")
BIND = os.getenv("ORDOS_BIND", "127.0.0.1")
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
    host, origin = req.headers.get("host", ""), req.headers.get("origin")
    if origin != "http://" + host and not (PUBLIC and origin == "https://" + PUBLIC):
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
                    if CODE and not secrets.compare_digest(
                        str(data.get("code", "")).encode(), CODE.encode()
                    ):
                        return JSONResponse({"error": "试衣码不正确"}, 403)
                    # 每天的实时试穿积分有上限，用完只留回放，避免公开后被刷。
                    if store.tryon_left()[0] < fitting.points:
                        return JSONResponse(
                            {"error": "今天的实时试穿额度已用完，可先看换装回放"}, 429
                        )
                    result = await run_in_threadpool(fitting.open_room)
                    store.tryon_log(result["session"], fitting.points)
                else:
                    result = await run_in_threadpool(
                        fitting.close_room, data.get("session")
                    )
                    # 记账出错不能让“结束试穿”失败：平台回报的消耗可能缺失或不是数字。
                    try:
                        spent = math.ceil(float(result.get("spent")))
                    except (TypeError, ValueError):
                        spent = None
                    try:
                        if spent is not None:
                            store.tryon_log(data["session"], spent)
                        if spent:
                            store.event("试穿完成", src=data.get("src"))
                    except Exception:
                        pass
                return JSONResponse(result, headers={"Cache-Control": "no-store"})
            except ValueError as exc:
                return JSONResponse({"error": str(exc)}, 409)
        if action == "start":
            store.event("访问", src=data.get("src"))
            return JSONResponse(
                dict(
                    live=fitting.enabled(),
                    seconds=fitting.seconds,
                    points=fitting.points,
                    code=bool(CODE),
                )
            )
        if action == "catalog":
            keys = ("style", "style_name", "revision", "colors", "pictured", "sizes")
            # 衣柜里的本厂款、询单表的颜色尺码和默认交期都从款式配置来。
            # 从商户链接（/?m=代号）进来的，只摆这个商户选的款。
            who = store.member(data.get("src"))
            own = [s for s in STYLES if not who or s["style"] in who["styles"]] or STYLES
            return JSONResponse(
                dict(
                    {k: CFG[k] for k in keys},
                    need_by=need_by(),
                    merchant=who["name"] if who else "",
                    styles=[
                        {k: s.get(k) for k in keys + ("group", "image", "desc", "demo")}
                        for s in own
                    ],
                )
            )
        if action == "play":
            store.event("回放", src=data.get("src"))
            return JSONResponse({"ok": True})
        if action == "shop":
            url = store.shop(data["channel"])
            click = store.event("商品点击", data["channel"], data.get("src")) if url else None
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
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["127.0.0.1", "localhost"] + ([PUBLIC] if PUBLIC else []),
)
if __name__ == "__main__":
    import uvicorn

    if os.getenv("ORDOS_ASK_KEY") == "1":
        import getpass

        fitting.permanent = getpass.getpass("Xmax key (memory only): ").strip()
    if (PUBLIC or BIND != "127.0.0.1") and not CODE:
        raise SystemExit("对外开放试衣间前必须设置 ORDOS_ROOM_CODE（现场试衣码）")
    uvicorn.run(app, host=BIND, port=PORT)
