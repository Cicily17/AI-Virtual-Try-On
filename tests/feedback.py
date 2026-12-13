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
    # 后续快照漏填制作编号，仍归到这条内容；别的调研看不到它的回流。
    c.feedback([dict(rows[0], episode="", at="2026-12-13T00:00:00Z", views=50)])
    latest = c.detail(s["id"])["feedback"][0]
    assert latest["episode"] == ep["id"] and latest["delta"] == 30
    assert c.detail(c.study("选购", ["抖音"])["id"])["feedback"] == []
    print("回流导入、乱序差值、异常回滚 OK")
