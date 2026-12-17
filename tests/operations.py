"""隔离库复测管理端业务口径和权限，不修改 ERP 或业务数据。"""

import base64
import io
import os
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from unittest.mock import patch

from starlette.testclient import TestClient

os.environ.update(ORDOS_DATA=tempfile.mkdtemp(), ORDOS_DESK_PASSWORD="test-operations")
from services import brief, desk, erp, operations, store

site = "http://127.0.0.1"
c = TestClient(desk.app, base_url=site, headers={"origin": site})
auth = {"authorization": "Basic " + base64.b64encode(b"a:test-operations").decode()}
for api in (
    "ops_summary",
    "ops_leads",
    "ops_catalog",
    "ops_evidence",
    "ops_pipeline",
    "ops_purchase",
    "reviews",
):
    assert c.post("/api/" + api, json={}).status_code == 401
for path in ("operations.js", "ops-shell.js", "industry-editor.js", "operations.css"):
    assert c.get("/" + path).status_code == 401


def read(api, **data):
    res = c.post("/api/" + api, json=data, headers=auth)
    assert res.status_code == 200 and "no-store" in res.headers["cache-control"]
    return res.json()


with store.db() as db:
    for i in range(37):
        db.execute(
            "insert into leads(id,kind,summary,status,phone) values(?,?,?,?,?)",
            (
                str(i),
                "优惠" if not i else "定制",
                f"线索{i}",
                "待跟进" if i < 2 else "已处理",
                "13900139000" if i == 0 else "",
            ),
        )
        db.execute(
            "insert into approvals(action,target,status) values('交接',?,?)",
            (str(i), "待批" if i == 0 else "已驳回"),
        )
    db.execute(
        "insert into events(id,kind,created) values('e1','访问','2026-12-17 16:00:00')"
    )
    db.execute(
        "insert into events(id,kind,created) values('e2','访问','2026-12-17 15:59:59')"
    )
with patch.object(erp, "clock", return_value="2026-12-18"):
    info = read("ops_summary")
assert info["erpUrl"] == ""
assert info["statuses"]["待跟进"] == 2 and info["pending"] == {"优惠": 1, "定制": 1}
assert info["days"]["2026-12-18"]["访问"] == info["days"]["2026-12-17"]["访问"] == 1
assert len(info["days"]) == 30 and len(info["latest"]) == 5
assert "13900139000" not in str(info)
assert len(info["approvals"]) == 21 and info["approvals"][-1]["status"] == "待批"
assert len(read("ops_leads", page=1)["items"]) == 12
assert read("ops_leads", page=999)["items"][0]["id"] == "0"
assert read("ops_leads", query="13900139000", status="待跟进", kind="优惠")["n"] == 1
assert read("ops_leads", query="' or 1=1")["n"] == 0
ticket = {
    "test": False,
    "ticket": "RV-123456abcdef-1-S",
    "revision": "C01",
    "submitted": "送审快照",
}
with patch.object(erp, "call", return_value=[ticket, dict(ticket, test=True)]):
    (one,) = read("reviews")
    assert (
        one["title"] == "送审快照"
        and one["episode"] == "123456abcdef"
        and not one["linked"]
    )
with patch.object(
    operations.httpx, "post", side_effect=operations.httpx.ConnectError("test")
):
    assert c.post("/api/ops_catalog", json={}, headers=auth).status_code == 400
    assert read("ops_leads")["n"] == 37
plan = {
    "sealed": False,
    "orders": {"a": 4},
    "finish": "2026-12-28",
    "kg": {},
    "as_of": "2026-12-20",
}
doc = brief.render(info["m"], plan, plan, "演示 & 样厂", "2026-12-30")
with zipfile.ZipFile(io.BytesIO(doc)) as f:
    for path in f.namelist():
        ET.fromstring(f.read(path))
    text = f.read("word/document.xml").decode()
    assert "尚未导入" in text and "优惠 1" in text
print("管理权限、全量待办、分页查询、跨日趋势、送审快照、服务故障、简报 OK")
