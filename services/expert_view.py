"""HTTPS 专家看片页。独立进程，无 ERP 登录、审批、文件上传或任意路径访问能力。"""

import hashlib
import hmac
import json
import os
import re
import secrets
import time
from pathlib import Path

import httpx
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, Response
from starlette.routing import Route

ORIGIN = os.environ["REVIEW_ORIGIN"]
MEDIA = Path(os.environ["REVIEW_MEDIA"])
KEY = Path(os.environ["CREDENTIALS_DIRECTORY"]) / "watch.sha256"
COOKIE = "__Secure-rongxu-review"
TTL = 2 * 3600
sessions = {}
TICKET = re.compile(r"RV-([0-9a-f]{12})-([1-9]\d{0,8})-([SPV])")


def grants():
    return json.loads((MEDIA / "tickets.json").read_text())


def authorized(req):
    sid = req.cookies.get(COOKIE, "")
    if sessions.get(sid, 0) <= time.monotonic():
        sessions.pop(sid, None)
        return False
    return True


def index(req):
    nonce = secrets.token_urlsafe(18)
    html = (Path(__file__).resolve().parents[1] / "web/expert.html").read_text()
    return HTMLResponse(
        html.replace("__NONCE__", nonce),
        headers={
            "Content-Security-Policy": "default-src 'none'; connect-src 'self'; media-src 'self'; "
            f"style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'; "
            "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        },
    )


async def session(req):
    if req.headers.get("origin") != ORIGIN:
        return Response(status_code=403)
    if req.method == "DELETE":
        sessions.pop(req.cookies.get(COOKIE, ""), None)
        reply = Response(status_code=204)
        reply.delete_cookie(COOKIE, path="/expert/", secure=True, httponly=True)
        return reply
    if req.headers.get("content-type") != "text/plain":
        return Response(status_code=415)
    data = await req.body()
    if not 16 <= len(data) <= 128 or not hmac.compare_digest(
        hashlib.sha256(data).hexdigest(), KEY.read_text().strip()
    ):
        return Response(status_code=401)
    now = time.monotonic()
    for old, expiry in list(sessions.items()):
        if expiry <= now:
            sessions.pop(old, None)
    sessions.pop(req.cookies.get(COOKIE, ""), None)
    sid = secrets.token_urlsafe(32)
    sessions[sid] = now + TTL
    reply = Response(status_code=204)
    reply.set_cookie(
        COOKIE,
        sid,
        max_age=TTL,
        secure=True,
        httponly=True,
        samesite="lax",
        path="/expert/",
    )
    return reply


def listing(req):
    if not authorized(req):
        return Response(status_code=401)
    return JSONResponse(
        [
            {
                "ticket": k,
                "title": v["title"],
                "stage": v["stage"],
                "version": v["version"],
            }
            for k, v in grants().items()
        ]
    )


def screen(req):
    if not authorized(req):
        return Response(status_code=401)
    ticket = req.path_params["ticket"]
    match = TICKET.fullmatch(ticket)
    item = grants().get(ticket)
    if not match or not item:
        return Response(status_code=404)
    # 仅向本站制作台读审核版本，不接收外部地址、不转发观看码或 Cookie。
    try:
        resp = httpx.post(
            "http://127.0.0.1:18766/api/review_version",
            headers={"Origin": "http://127.0.0.1:18766"},
            json={"id": ticket},
            timeout=5,
            trust_env=False,
        )
        resp.raise_for_status()
        snap = resp.json()
        review = snap["review"]
        if (
            snap["id"] != match[1]
            or snap["version"] != int(match[2])
            or review["ticket"] != ticket
            or review["stage"] != item["stage"]
            or snap["title"] != item["title"]
            or not snap.get("watch")
        ):
            return Response(status_code=409)
        return JSONResponse(
            {
                "script": snap["script"],
                "notes": snap["notes"],
                "state": review["state"],
                "revision": snap["revision"],
            }
        )
    except (httpx.HTTPError, KeyError, ValueError):
        return Response(status_code=503)


def video(req):
    if not authorized(req):
        return Response(status_code=401)
    ticket = req.path_params["ticket"]
    item = grants().get(ticket)
    if not item or not TICKET.fullmatch(ticket):
        return Response(status_code=404)
    digest = item["digest"]
    if not re.fullmatch("[0-9a-f]{64}", digest):
        return Response(status_code=404)
    path = MEDIA / (digest + ".mp4")
    if path.is_symlink() or not path.is_file():
        return Response(status_code=404)
    checksum = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            checksum.update(chunk)
    if checksum.hexdigest() != digest:
        return Response(status_code=409)
    if "," in req.headers.get("range", ""):
        return Response(status_code=416)
    return FileResponse(
        path, media_type="video/mp4", headers={"Content-Disposition": "inline"}
    )


app = Starlette(
    routes=[
        Route("/expert/", index),
        Route("/expert/session", session, methods=["POST", "DELETE"]),
        Route("/expert/list", listing),
        Route("/expert/screen/{ticket}", screen),
        Route("/expert/video/{ticket}", video),
    ]
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[httpx.URL(ORIGIN).host])


async def privacy(request, call_next):
    result = await call_next(request)
    result.headers.update(
        {
            "Cache-Control": "private, no-store",
            "Referrer-Policy": "no-referrer",
            "Cross-Origin-Resource-Policy": "same-origin",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
        }
    )
    return result


app.add_middleware(BaseHTTPMiddleware, dispatch=privacy)
