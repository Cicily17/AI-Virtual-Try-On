"""仅用临时视频和随机观看码测试浏览权限，不接触线上数据。"""

import hashlib
import json
import os
import secrets
import tempfile
from pathlib import Path
from unittest.mock import patch

from starlette.testclient import TestClient

temp = tempfile.TemporaryDirectory()
root = Path(temp.name)
origin = "https://review.test"
os.environ.update(
    REVIEW_ORIGIN=origin, REVIEW_MEDIA=str(root), CREDENTIALS_DIRECTORY=str(root)
)
from services.expert_view import app, sessions, COOKIE

token = secrets.token_urlsafe(18).encode()
(root / "watch.sha256").write_text(hashlib.sha256(token).hexdigest())
data = b"private clip"
digest = hashlib.sha256(data).hexdigest()
clip = root / (digest + ".mp4")
clip.write_bytes(data)
ticket = "RV-123456789abc-1-P"
entry = dict(stage="工艺", version=1, title="第一版", digest=digest)
(root / "tickets.json").write_text(json.dumps({ticket: entry}))
path = "/expert/video/" + ticket
with TestClient(app, base_url=origin) as client:

    def login(code=token, site=origin):
        return client.post(
            "/expert/session",
            content=code,
            headers={"origin": site, "content-type": "text/plain"},
        )

    assert client.get("/expert/").status_code == 200
    for address in (path, "/expert/list", "/expert/screen/" + ticket):
        assert client.get(address).status_code == 401
    assert client.head(path).status_code == 401
    assert login(site="https://other.test").status_code == 403
    assert login(b"incorrect" * 3).status_code == 401
    response = login()
    assert response.status_code == 204
    assert (
        "HttpOnly" in response.headers["set-cookie"]
        and "Secure" in response.headers["set-cookie"]
    )
    assert client.get("/expert/list").json()[0]["title"] == "第一版"
    assert client.get(path.replace("-1-", "-2-")).status_code == 404
    assert client.get(path).content == data
    piece = client.get(path, headers={"Range": "bytes=1-3"})
    assert piece.status_code == 206 and piece.content == data[1:4]
    assert "no-store" in piece.headers["cache-control"]
    with patch("services.expert_view.httpx.post") as post:
        snap = dict(
            id="123456789abc",
            version=1,
            review=dict(ticket=ticket, stage="工艺", state="待专家审核"),
            title="第一版",
            watch=True,
            script=["试穿"],
            revision="C01-V1",
            notes="",
        )
        post.return_value.json.return_value = snap
        assert client.get("/expert/screen/" + ticket).json()["script"] == ["试穿"]
        snap["version"] = 2
        assert client.get("/expert/screen/" + ticket).status_code == 409
    clip.write_bytes(b"bad")
    assert client.get(path).status_code == 409
    clip.write_bytes(data)
    sid = client.cookies[COOKIE]
    assert (
        client.delete("/expert/session", headers={"origin": origin}).status_code == 204
    )
    assert sid not in sessions and client.get(path).status_code == 401
    login()
    sessions[client.cookies[COOKIE]] = 0
    assert client.get(path).status_code == 401
print("观看码、来源限制、精确版本、分段、摘要、注销、过期 OK")
