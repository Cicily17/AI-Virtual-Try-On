"""行业知识的权限、校验、跨行业版本、快照和回流。全程使用临时目录。"""
import base64
import copy
import os
import tempfile

os.environ.update(ORDOS_DATA=tempfile.mkdtemp(), ORDOS_DESK_PASSWORD="research-test")
from starlette.testclient import TestClient
from services import desk, industry, content

c = TestClient(
    desk.app, base_url="http://127.0.0.1", headers={"origin": "http://127.0.0.1"}
)
auth = {"authorization": "Basic " + base64.b64encode(b"ops:research-test").decode()}


def admin(key, **data):
    return c.post("/api/industry_" + key, json=data, headers=auth)


assert c.get("/research").status_code == c.get("/industry.js").status_code == 200
assert c.get("/industry-admin.html").status_code == 401
assert c.get("/industry-admin.html", headers=auth).status_code == 200
for key in ("check", "versions", "release"):
    assert c.post("/api/industry_" + key, json={}).status_code == 401
data = c.post("/api/industry", json={}).json()
p = data["packs"][0]
assert len(p["topics"]) == 10 and len(p["sources"]) == 23 and not data["outcomes"]
assert admin("check", pack=p).status_code == 200
assert admin("release", pack=p).status_code == 400
for k, v in [
    ("sources", ["fake"]),
    ("level", "访谈线索"),
    ("segments", ["fake"]),
    ("needs", []),
]:
    bad = copy.deepcopy(p)
    bad["topics"][0][k] = v
    assert admin("check", pack=bad).status_code == 400
bad = copy.deepcopy(p)
bad["sources"][0]["url"] = "javascript:alert(1)"
assert admin("check", pack=bad).status_code == 400
assert admin("check", pack=dict(p, private="x")).status_code == 400
ref = dict(id=p["id"], version=p["version"], topic="wrap", segment="gift")
facts = [dict(id="长度", fact="长度：80")]
old = industry.snapshot(ref, "羊绒围巾", facts)
assert old["missing"] == ["颜色"]
for wrong in (
    dict(ref, topic="outer"),
    dict(ref, segment="repeat"),
    dict(ref, version="x"),
):
    try:
        industry.snapshot(wrong, "羊绒围巾", facts)
        raise AssertionError("未拦截不匹配的研究")
    except ValueError:
        pass
q = dict(p, version="v2")
assert admin("release", pack=q).status_code == 200
assert industry.packs()[0]["version"] == "v2" and old["version"] == p["version"]
assert admin("release", pack=dict(p, id="testing", name="其他行业")).status_code == 200
assert len(industry.packs()) == 2
assert admin("release", id=p["id"], version=p["version"]).status_code == 200
assert industry.packs()[0] == p
content.save("episodes", dict(id="a", study="", research=old))
row = dict(channel="视频号", account="A", post="B", actions=2, episode="a")
content.feedback([dict(row, views=10, at="2026-12-11T10:00:00+08:00")])
assert industry.outcomes()[0]["delta"] is None
content.feedback([dict(row, views=29, episode="", at="2026-12-12T10:00:00+08:00")])
(one,) = industry.outcomes()
assert one["delta"] == 19 and one["topic"] == "wrap" and "account" not in one
print("知识版本、校验、权限、换版回退、缺资料及关联复盘 OK")

# 供应商适配器和权限，测试里不联网、不读取真实账号。
from services import industry_study as provider
from unittest.mock import patch
import httpx
import json

assert c.post("/api/industry_study", json={"action": "start"}).status_code == 401


def mcp(url, **kwargs):
    request = kwargs["json"]
    fn = request["params"]["name"]
    payload = request["params"]["arguments"]
    assert not payload.get("shareUrl")
    items = {
        "atypica_study_create": dict(token="private"),
        "atypica_study_get_messages": dict(next=state[0]),
        "atypica_study_submit_tool_result": dict(status="running"),
        "atypica_study_get_report": dict(
            title="批次",
            content="<head>hidden</head><p>反馈</p><script>ignored()</script>",
            generatedAt="2026-12-17T13:00:00Z",
        ),
    }
    obj = dict(id=1, result=dict(structuredContent=items[fn]))
    if fn == "atypica_study_get_messages":
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            text="data: " + json.dumps(obj) + "\n\n",
            headers={"Content-Type": "text/event-stream"},
        )
    return httpx.Response(200, request=httpx.Request("POST", url), json=obj)


state = [
    dict(
        kind="tool_result", toolCallId="req", toolType="tool-makeStudyPlan", plan="方案"
    )
]
with patch.dict(os.environ, ATYPICA_API_KEY="local-test"), patch.object(
    provider.httpx, "post", side_effect=mcp
) as fn:
    assert admin("study", action="start", question="测试").status_code == 400
    assert not fn.called
    res = admin("study", action="start", question="测试", confirmed=True).json()
    assert set(res) == {"id"}
    assert admin("study", action="read", **res).json()["plan"] == "方案"
    assert (
        admin(
            "study",
            action="answer",
            request="req",
            answer=dict(confirmed=True),
            confirmed=True,
            **res,
        ).status_code
        == 200
    )
    state[0] = dict(kind="artifact_ready", artifactType="report", token="r1")
    assert admin("study", action="read", **res).json()["text"] == "反馈"
    fn.reset_mock()
    assert admin("study", action="read", **res).json()["kind"] == "report"
    assert not fn.called
print("Atypica 模拟服务 · 任务、确认、报告净化和复用 OK")
