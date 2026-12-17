"""只用临时内容库和内存 ERP 核验关联、断点恢复、版本隔离和拒绝冲突。"""

import hashlib
import os
import tempfile
from unittest.mock import patch

os.environ.update(ORDOS_DATA=tempfile.mkdtemp())
from starlette.testclient import TestClient

from services import content, desk, operations, production, store
from services import review_links as links


def refuse(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except ValueError:
        return
    raise AssertionError("本应拒绝操作")


origin = "http://127.0.0.1:18881"
client = TestClient(desk.app, base_url=origin, headers={"origin": origin})
content.init()
tickets = {}


def fake(action, role=None, **kw):
    if action == "ops_tickets":
        assert role == "review"
        return list(tickets.values())
    if action == "expert":
        q = kw["request"]
        name = q["ticket"]
        assert name not in tickets
        r = {
            "ticket": name,
            "stage": q["stage"],
            "state": "待专家审核",
            "opinion": "",
            "todo": "todo",
        }
        tickets[name] = dict(
            r,
            brief=q["brief"],
            submitted=q["brief"].splitlines()[0],
            revision=kw["revision"],
            test=False,
        )
        return r
    raise AssertionError(action)


with patch("services.erp.call", side_effect=fake):
    assert client.post("/api/sync", json={}).status_code == 400
    e = content.draft("第一稿", ["看领口。〔过渡〕"])
    ident = e["id"]
    args = {
        "id": ident,
        "stage": "脚本",
        "title": e["title"],
        "notes": "",
        "script": e["script"],
        "expected": 0,
    }
    basis = [{"n": 1, "ids": ["过渡"], "text": "看领口。", "demo": False, "facts": []}]
    with patch("services.materials.basis", return_value=basis):
        r = client.post("/api/send", json=args)
        assert r.status_code == 200, r.text
        first = r.json()["reviews"][0]["ticket"]
        assert origin + "/?review=" + first in tickets[first]["brief"]
        assert client.post("/api/send", json=dict(args, expected=1)).status_code == 400
        assert len(tickets) == 1
    # 模拟 ERP 已提交，制作台尚未落盘即中断。
    e = content.get("episodes", ident)
    e["reviews"] = []
    content.save("episodes", e)
    (row,) = operations.reviews()
    assert row["linked"] and row["version"] == 1 and "brief" not in row
    operations.reviews()
    assert len(content.get("episodes", ident)["reviews"]) == 1
    tickets[first].update(state="退回修改", opinion="第一稿补依据")
    assert production.update("sync", ident, expected=1)["state"] == "退回修改"
    e = production.update(
        "save", ident, ["看袖口。〔过渡〕"], title="第二稿", expected=1
    )
    with patch("services.materials.basis", return_value=basis):
        e = production.update("send", ident, stage="脚本", expected=2)
    second = e["reviews"][-1]["ticket"]
    tickets[second].update(state="专家通过", opinion="第二稿通过")
    e = production.update("sync", ident, expected=2)
    assert e["state"] == "脚本通过" and e["reviews"][0]["opinion"] == "第一稿补依据"
    assert (
        links.snapshot(first)["title"] == "第一稿"
        and links.snapshot(first)["currentVersion"] == 2
    )
    assert links.snapshot(second)["review"]["opinion"] == "第二稿通过"
    with patch("services.erp.call", side_effect=RuntimeError("断连")):
        try:
            operations.reviews()
        except RuntimeError:
            pass
        else:
            raise AssertionError("应报告断连")
    assert content.get("episodes", ident) == e
    for key, value in (
        ("stage", "工艺"),
        ("revision", "不符"),
        ("brief", "错误内容"),
        ("brief", tickets[second]["brief"] + "0"),
    ):
        with patch.dict(tickets[second], {key: value, "state": "退回修改"}):
            assert not operations.reviews()[-1]["linked"]
            assert content.get("episodes", ident) == e
    with patch.dict(tickets, {first: tickets[first]}, clear=True):
        refuse(production.update, "sync", ident, expected=2)
    refuse(links.snapshot, second.replace("-2-S", "-2-V"))
    for i in range(32):
        content.draft("其他稿" + str(i), ["其他稿。"])
    assert len(content.history()["episodes"]) == 30
    assert (
        client.post("/api/history", json={"id": ident}).json()["episodes"][-1]["id"]
        == ident
    )
    assert client.post("/api/review_version", json={"id": first}).json()["version"] == 1
    # 旧稿恢复只读明确核对过的清单。校验失败不留下半份数据。
    old = "f" * 12
    manifest = []
    for n, stage, suffix in [(2, "脚本", "S"), (1, "工艺", "P")]:
        ticket = f"RV-{old}-{n}-{suffix}"
        digest = hashlib.sha256(str(n).encode()).hexdigest()
        title = f"原件第{n}版"
        brief = f"{title}\n逐句核对。\n备注\n依据\n示例\n{digest}"
        record = {
            "version": n,
            "title": title,
            "script": ["逐句核对。"],
            "notes": "备注",
            "revision": "C01-V1",
        }
        tickets[ticket] = {
            "ticket": ticket,
            "stage": stage,
            "revision": record["revision"],
            "brief": brief,
            "submitted": title,
            "state": "待专家审核",
            "opinion": "",
            "test": False,
        }
        manifest.append(
            {
                "ticket": ticket,
                "at": content.now(),
                "lines": 1,
                "digest": digest,
                "briefHash": hashlib.sha256(brief.encode()).hexdigest(),
                "fingerprint": links.fingerprint(record, ticket),
            }
        )
    links.restore(manifest)
    refuse(content.get, "episodes", old)
    refuse(links.restore, [manifest[0], dict(manifest[1], digest="0" * 64)], True)
    refuse(content.get, "episodes", old)
    for _ in range(2):
        assert links.restore(manifest, True)["versions"] == 2
    assert len(content.get("episodes", old)["reviews"]) == 2
    assert links.snapshot(manifest[1]["ticket"])["title"] == "原件第1版"
    assert not links.snapshot(manifest[0]["ticket"])["preview"]
    with store.db() as db:
        assert db.execute("select count(*) from signals").fetchone()[0] == 0
print("逐版关联、补写、意见同步、断连、冲突保护、旧稿定位、恢复重跑 OK")
