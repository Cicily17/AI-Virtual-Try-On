"""模拟 Atypica MCP，只在临时内容库测试免登录演示站与独立管理员权限。"""

import hashlib
import json
import os
from pathlib import Path
import secrets
import tempfile
from unittest.mock import patch
import httpx

temp = tempfile.TemporaryDirectory()
os.environ.update(ORDOS_DATA=temp.name, ORDOS_BIND="0.0.0.0", ORDOS_DESK_OPEN="1")
for name in ("ORDOS_DESK_PASSWORD", "ATYPICA_API_KEY"):
    os.environ.pop(name, None)
from starlette.testclient import TestClient
from services import desk, industry_study as study

root = Path(temp.name) / "private"
root.mkdir()
secret = secrets.token_urlsafe(24)
(root / "atypica-admin.sha256").write_text(hashlib.sha256(secret.encode()).hexdigest())
key = "atypica_" + secrets.token_urlsafe(24)
(root / "atypica.key").write_text(key)
admin = ("research", secret)
base = "https://127.0.0.1:18766"
headers = {"origin": "https://tryon.palandiyr.com"}
client = TestClient(desk.app, base_url=base)
public = TestClient(
    desk.app, base_url="http://127.0.0.1", headers={"origin": "http://127.0.0.1"}
)


def access(action, **params):
    return client.post(
        "/atypica/api/industry_study",
        headers=headers,
        auth=admin,
        json=dict(action=action, **params),
    )


assert public.get("/atypica/").status_code == 404
assert client.get("/atypica/").status_code == 401
assert client.get("/atypica/", auth=("research", "bad")).status_code == 401
assert client.get("/atypica/", auth=admin).status_code == 200
assert (
    client.post(
        "/atypica/api/industry_study", auth=admin, json={"action": "start"}
    ).status_code
    == 403
)
assert (
    client.post(
        "/atypica/api/approve", headers=headers, auth=admin, json={}
    ).status_code
    == 403
)
for action in ("start", "read", "answer", "verify"):
    assert (
        public.post(
            "/api/industry_study",
            json=dict(action=action, confirmed=True, question="秘密"),
        ).status_code
        == 403
    )
assert not access("list").json()["verified"]
calls = []


def mcp(url, **kw):
    assert (
        url == "https://atypica.ai/mcp"
        and kw["headers"]["Authorization"] == "Bearer " + key
    )
    j = kw["json"]
    if j["method"] == "tools/list":
        reply = {"tools": [{"name": t} for t in study.NEEDED]}
    else:
        t = j["params"]["name"]
        calls.append(t)
        value = (
            {"userChatToken": "internal-token"}
            if t.endswith("create")
            else {"next": {"kind": "running"}}
        )
        reply = {"content": [{"type": "text", "text": json.dumps(value)}]}
    return httpx.Response(
        200,
        request=httpx.Request("POST", url),
        text=": keep-alive\r\n\r\nevent: message\r\ndata: "
        + json.dumps(dict(id=1, result=reply))
        + "\r\n\r\n",
        headers={"content-type": "text/event-stream"},
    )


with patch.object(study.httpx, "post", side_effect=mcp):
    assert (
        public.post(
            "/api/industry_study", json={"action": "bind", "credential": key}
        ).status_code
        == 403
    )
    (root / "atypica.key").unlink()
    assert access("bind", credential=key).json()["verified"]
    assert (root / "atypica.key").stat().st_mode & 0o777 == 0o600
    assert access("bind", credential=key).status_code == 400
    assert access("verify").json()["verified"]
    args = dict(question="仅管理员可读", confirmed=True, requestId="1" * 32)
    res = access("start", **args).json()
    assert (
        set(res) == {"id"} and access("start", **args).json() == res and len(calls) == 1
    )
    assert access("read", **res).json()["kind"] == "running"
    assert access("list").json()["tasks"][0]["title"] == args["question"]
    result = public.post("/api/industry_study", json={"action": "list"})
    assert (
        result.json()["count"] == 1
        and result.json()["tasks"] == []
        and result.json()["verified"]
    )
    for text in (key, "internal-token", args["question"], secret):
        assert text not in result.text and text not in str(result.json())
    assert result.json()["portal"].startswith("https:")
(root / "atypica.key").write_text("other")
assert not study.status()["verified"]
with patch.object(study.httpx, "post", return_value=httpx.Response(401)):
    assert access("verify").status_code == 400 and not study.status()["verified"]
print("HTTPS 登录、同源限制、公开页脱敏、工具权限、换钥失效、SSE、重复提交 OK")

# 供应商对单题与多题使用不同结构。单选超限、错序或伪造选项均不得提交。
qs = [
    dict(question="投放平台", options=["视频号", "多平台"], maxSelect=1),
    dict(label="价格", question="价位段", options=["混合人群", "中端"], maxSelect=1),
]
study.validate_choice(qs[:1], {"answer": ["多平台"]})
study.validate_choice(
    qs,
    {
        "answers": [
            {"label": "投放平台", "answer": ["多平台"]},
            {"label": "价格", "answer": ["混合人群"]},
        ]
    },
)
for invalid in (["不存在"], ["视频号", "多平台"], [], ["多平台", "多平台"]):
    try:
        study.validate_choice(qs[:1], {"answer": invalid})
    except ValueError:
        pass
    else:
        raise AssertionError("未拦截非法选择")
assert "额度不足" in study.warning(
    {"status": "saved_no_ai", "reason": "quota_exceeded"}
)
assert not study.warning({"status": "running"})
print("单题、多题、问题选项核对与额度不足提示 OK")
