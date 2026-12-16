from services import store, content as c, library as lib
import tempfile

with tempfile.TemporaryDirectory() as tmp:
    store.DATA = c.Path(tmp)
    data = lib.library()
    rows = data["rows"]
    assert rows and len({x["vid"] for x in rows}) == len(rows)
    assert all(
        x["kind"] in data["kinds"] and x["account_type"] in data["account_types"]
        for x in rows
    )
    # 值得参考：必须羊绒相关、不是门店促销、有真实互动数。
    assert all(
        x["relevant"] == "是" and x["kind"] != "门店促销" and x["metrics"]
        for x in rows
        if x["ref"]
    )
    funnel = [n for _, n in lib.scheme()["funnel"]]
    assert funnel[0] == len(rows) and funnel[0] >= funnel[1] >= funnel[2] >= funnel[3]
    one = lib.item(next(x["vid"] for x in rows if x["has"]["transcript"]))
    assert one["transcript"] and one["metrics"]
    # 人工改分类：库里跟着变，撤回后回到自动判定。
    was = one["kind"]
    other = next(k for k in data["kinds"] if k != was)
    assert lib.tag(one["vid"], other)["kind"] == other
    assert lib.tag(one["vid"])["kind"] == was
    # 二创稿：照搬原句会被查出来写进备注，稿子只进待编辑，并记在这条内容名下。
    copied = "".join(t["text"] for t in one["transcript"][:2])[:60]
    made = lib.adopt(
        one["vid"],
        "回归二创",
        [copied + "〔过渡〕", "换一种说法讲同一件事，不带原片里的事实。〔不存在的编号〕"],
    )
    ep = made["episode"]
    assert made["overlap"][0][0] == 1 and "重合" in ep["notes"]
    assert made["dropped"] in ([], [2])  # ERP 没起时读不到素材库，编号留给人核对
    assert not made["dropped"] or "〔" not in ep["script"][1]
    assert ep["study"] == "" and ep["state"] == "待编辑" and ep["source"]["vid"] == one["vid"]
    assert lib.item(one["vid"])["remixes"][0]["episode"] == ep["id"]
    assert any(e["id"] == ep["id"] for e in c.history()["episodes"])
    try:
        lib.item(10**9)
        raise SystemExit("库里没有的编号应当报错")
    except ValueError:
        pass
    print("内容库筛选口径、人工改分类、二创查重与落稿 OK")
