from services import store, content as c
import json, tempfile

with tempfile.TemporaryDirectory() as tmp:
    store.DATA = c.Path(tmp)
    c.collect()
    s = c.study("通勤", ["抖音"])
    ep = c.choose(s["id"], "通勤")
    rows = [
        dict(
            channel="抖音",
            episode=ep["id"],
            account="A",
            post="P",
            at=f"2026-12-1{i}T00:00:00Z",
            views=i * 10,
            actions=i,
        )
        for i in [2, 1]
    ]
    inbox = store.DATA / "inbox"
    (inbox / "1.json").write_text(json.dumps(rows))
    assert c.collect() == [] and c.detail(s["id"])["feedback"][0]["delta"] == 10
    (inbox / "2.json").write_text(
        json.dumps([dict(rows[0], views=90), dict(rows[1], views=-1)])
    )
    assert c.collect() == ["2.json"] and c.signals()[0]["views"] == 20
    print("回流导入、乱序差值、异常回滚 OK")
