from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, Response, HTMLResponse
from starlette.routing import Route, Mount
from starlette.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool
from . import store, fitting, diy, magic
from .erp import ROOT, CFG, STYLES, need_by
import os, math, secrets, re, html


PORT = int(os.getenv("ORDOS_PORT", "18765"))
# 手机或展台访问：ORDOS_PUBLIC_HOST 填隧道域名（https）。ORDOS_ROOM_CODE 是可选的现场口令，
# 只在展台想拦外人时设；正式上线不设，谁拿到链接都能开镜，靠单次限制和每日额度控成本。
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
                    # 设了每日积分上限（ORDOS_TRYON_BUDGET 大于 0）时，用完只留回放；设 0 不限每天，只剩单次限制。
                    if store.tryon_budget() > 0 and store.tryon_left()[0] < fitting.points:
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
                    # DIY 定制页的联系人二维码：scenario.json 的 contact，图放 web/fit/shop/，没放就只留位置。
                    contact=dict(
                        name=str((CFG.get("contact") or {}).get("name") or "定制顾问")[:12],
                        qr=store.picture((CFG.get("contact") or {}).get("qr")),
                        # 微信号：在手机上看这页时扫不了自己，复制微信号去加。
                        wechat=str((CFG.get("contact") or {}).get("wechat") or "")[:30],
                    ),
                    styles=[
                        {k: s.get(k) for k in keys + ("group", "kind", "image", "desc", "demo")}
                        for s in own
                    ],
                    # 组织者台上架的在售商品：不是本厂款，只供试穿和扫码去店里买。还没有图的先不摆，补了图才出现。
                    listings=[x for x in store.listings() if x["cover"]],
                )
            )
        if action == "play":
            store.event("回放", src=data.get("src"))
            return JSONResponse({"ok": True})
        if action == "shop":
            # 点「购买」：这一款配了哪些渠道的店铺，就给哪些渠道的链接、码图或中转页，页面上出二维码。
            if data.get("listing"):
                return JSONResponse({"shops": store.shops(src=data.get("src"), listing=str(data["listing"]))})
            code = str(data.get("code") or "")
            if code not in [s["style"] for s in STYLES]:
                raise ValueError()
            return JSONResponse({"shops": store.shops(code, data.get("src"))})
        if action == "inquiry":
            return JSONResponse({"id": store.inquiry(data)})
    except (ValueError, AttributeError, TypeError, KeyError):
        return JSONResponse({"error": "请检查数量和需求说明"}, 400)
    except Exception:
        return JSONResponse({"error": "处理失败，请稍后再试"}, 502)
    return Response(status_code=404)


async def listing(req):
    """上架商品的图，存在数据目录 listings/ 下。"""
    name = req.path_params["name"]
    path = store.DATA / "listings" / name
    if not re.fullmatch(r"[a-f0-9]{12}(-[a-z0-9]{1,12})?\.(jpg|png|webp)", name) or not path.is_file():
        return Response(status_code=404)
    return FileResponse(path, headers={"Cache-Control": "public, max-age=86400"})


# 扫码中转页：抖音、微信小店给的分享只有口令，没有能直接扫开的网址。顾客扫我们的码到这一页，
# 点一下复制口令，再去 App 里打开：抖音会自动认出口令弹出商品；微信小店的链接粘到任意聊天里点开。
GO = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{margin:0;padding:28px 22px;background:#e8e7e3;color:#303332;font:15px/1.6 -apple-system,"PingFang SC",system-ui,sans-serif}}main{{max-width:460px;margin:auto;display:grid;gap:16px}}
img{{width:100%;max-height:46vh;object-fit:contain;border-radius:20px;background:#e0dfda}}h1{{font-size:20px;margin:0}}small{{color:#636661}}
button{{font:inherit;font-weight:600;border:0;border-radius:16px;padding:15px;color:#fffaf3;background:linear-gradient(155deg,#494c49,#292c2b);box-shadow:4px 6px 12px #3c3a334a}}
textarea{{width:100%;box-sizing:border-box;border:0;border-radius:14px;padding:10px;background:#e3e2de;color:#636661;font:12px/1.5 -apple-system,"PingFang SC",system-ui,sans-serif;resize:none}}output{{color:#92552f;font-weight:600}}</style>
<main><img src="{image}" alt=""><div><h1>{title}</h1><small>{shop}</small></div>
<button id="copy" data-text="{text}" data-ok="{ok}" data-scheme="{scheme}">{button}</button><output id="done" role="status"></output><small>{how}</small>
<textarea readonly rows="3" aria-label="口令原文">{text}</textarea><small>复制不了时，长按上面的文字手动复制。价格和库存以店铺商品页为准。</small></main>
<script>
const b=document.getElementById('copy'),t=b.dataset.text,wx=/MicroMessenger/i.test(navigator.userAgent),app=b.dataset.scheme
async function copy(){{try{{await navigator.clipboard.writeText(t);return true}}catch{{}}const a=document.createElement('textarea');a.value=t;a.setAttribute('readonly','');a.style.cssText='position:fixed;opacity:0';document.body.append(a);a.select();a.setSelectionRange(0,t.length);let ok=false;try{{ok=document.execCommand('copy')}}catch{{}}a.remove();return ok}}
// 复制成功后试着拉起 App；在微信里扫的码拉不起别的 App，只复制。
b.onclick=async()=>{{const ok=await copy();document.getElementById('done').textContent=ok?b.dataset.ok:'没复制上，请长按下面的文字手动复制。';if(ok&&app&&!wx)setTimeout(()=>location.href=app,300)}}
</script></html>"""
WAYS = {
    "抖音": dict(
        key="douyin", button="复制口令，打开抖音", scheme="snssdk1128://",
        ok="已复制。打开抖音会自动弹出这件商品；没弹出就在抖音搜索框里粘贴。",
        how="如果是用微信扫的码，复制后请自己打开抖音。",
    ),
    "微信小店": dict(
        key="wechat", button="复制链接，去微信打开", scheme="weixin://",
        ok="已复制。在微信任意聊天（比如文件传输助手）里粘贴发出，点一下就进店铺。",
        how="微信小店的链接只能在微信聊天里点开。",
    ),
}


async def go(req):
    way = WAYS.get(req.path_params["channel"])
    try:
        row = store.listed(req.path_params["ident"])
    except ValueError:
        row = None
    if not way or not row or not row[way["key"]]:
        return HTMLResponse("这件商品已下架或链接不对", 404)
    try:
        store.event("扫码", req.path_params["channel"])
    except Exception:
        pass
    q = lambda v: html.escape(str(v), quote=True)
    return HTMLResponse(
        GO.format(
            title=q(row["title"]), shop=q(" · ".join(x for x in (row["brand"], row["shop"]) if x)),
            image=q("/listing/" + store.cover(row) if store.cover(row) else "/fit/catalog/pending.svg"),
            text=q(row[way["key"]]), button=q(way["button"]),
            how=q(way["how"]), ok=q(way["ok"]), scheme=q(way["scheme"]),
        ),
        headers={"Cache-Control": "no-store"},
    )


app = Starlette(
    routes=[Route(k, page) for k in FILES]
    + [Route("/listing/{name}", listing), Route("/go/{ident}/{channel}", go)]
    + [
        Mount(
            "/sdk",
            app=StaticFiles(
                directory=ROOT / "demo/xmax/node_modules/@xmaxai/web-sdk/dist/browser"
            ),
        )
    ]
    + [Mount("/fit", app=StaticFiles(directory=ROOT / "web/fit"))]
    # DIY 定制的对话、出图和效果图，见 services/diy.py。
    + diy.routes
    # AI 魔镜：看照片、挑衣服、出上身图，见 services/magic.py。
    + magic.routes
    + [Route("/api/{action}", api, methods=["POST"])]
)
# ORDOS_EXTRA_HOST：公网域名之外也放行的地址（服务器上是裸 IP），和商户台一致。
_HOSTS = ["127.0.0.1", "localhost"] + [h for h in [PUBLIC, os.getenv("ORDOS_EXTRA_HOST", "")] if h]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=_HOSTS)
if __name__ == "__main__":
    import uvicorn

    if os.getenv("ORDOS_ASK_KEY") == "1":
        import getpass

        fitting.permanent = getpass.getpass("Xmax key (memory only): ").strip()
    uvicorn.run(app, host=BIND, port=PORT)
