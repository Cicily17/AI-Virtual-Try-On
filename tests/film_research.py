"""隔离数据和模型，检查调研在编导、改稿、回看和横向比较时的证据边界。"""
import json
import os
import tempfile
from copy import deepcopy
from unittest.mock import patch, AsyncMock

with tempfile.TemporaryDirectory() as data:
    os.environ["ORDOS_DATA"] = data
    from services import film, film_research as research, industry, store, desk

    p = industry.packs()[0]
    t = next(x for x in p["topics"] if x["id"] == "care-label")
    t.update(needs=list(research.SUPPLEMENTS), level="待验证")
    p["sources"].append(
        dict(
            id="ai-test",
            type="AI 模拟",
            url="",
            videos=[],
            date=p["date"],
            title="Atypica 测试",
            summary="有人关心每季洗护费用，不能当销量。",
        )
    )
    t["sources"].append("ai-test")
    p["version"] = "test-2"
    industry.release(dict(pack=p))
    item = dict(
        id="a" * 12,
        title="圆领打底衫",
        kind="羊绒衫",
        gender="女",
        shop="工厂",
        brand="测试",
        cover="/listing/1.jpg",
        tryon="",
        params=[["面料", "山羊绒 100%"]],
    )
    ref = dict(id=p["id"], version=p["version"], topic=t["id"], segment="first")

    def script():
        lines = ["第一次洗这件羊绒衫，怕洗坏？", "我先问店家要洗标。", "一冬天洗护要花多少？", "想问清楚再买。"]
        return dict(
            title="先问清楚",
            look="圆领",
            cast="只拍手",
            place="洗衣区",
            voice="女声",
            caption="先问清楚。",
            reply="先看第一镜",
            shots=[
                dict(
                    say=v,
                    basis=["过渡"],
                    scene="平铺羊绒衫",
                    motion="手停住",
                    item=True,
                    same=False,
                )
                for v in lines
            ],
            end=dict(
                product=item["title"],
                say="先问这件的。",
                cta="问商家要同款洗标",
                basis=["过渡"],
                selling="山羊绒100%",
                selling_basis=["面料"],
            ),
        )

    def answer(args, tool="write_script"):
        return dict(
            tool_calls=[
                dict(
                    function=dict(
                        name=tool, arguments=json.dumps(args, ensure_ascii=False)
                    )
                )
            ]
        )

    def touch(src, out, width):
        out.write_bytes(b"image")

    with patch.object(store, "listings", return_value=[item]), patch.object(
        film, "jpeg", touch
    ), patch.object(film.diy, "enabled", return_value=True):
        pre = desk.dispatch("film_plan", dict(goods=item["id"], research=ref))
        plan = json.loads(pre.body)["plan"]
        assert (
            len(plan["tasks"]) == 4
            and len(plan["sources"]) == 1
            and not any(film.DIR.glob("*/film.json"))
        )
        assert research.review(plan, script())["used"] == 4
        assert not research.review(plan, script())["risks"]
        assert research.review(None, script()) is None
        for val in ["保证不缩水", "这件可以机洗", "洗标写着手洗", "洗护花了五十块钱", "衣长洗后少了3厘米"]:
            fake = script()
            fake["shots"][2]["say"] = val
            assert research.risks(plan, fake), val
        for val in ["标签上的洗标特写", "水洗标近景", "展示洗前洗后尺量"]:
            fake = script()
            fake["shots"][0]["scene"] = val
            assert research.risks(plan, fake), val
        incomplete = script()
        incomplete["shots"][1]["say"] = "这回不用看洗标。"
        incomplete["shots"][2]["say"] = "先问这件卖多少钱？"
        incomplete["end"]["cta"] = "点开看看颜色"
        incomplete["reply"] = "问商家要同款洗标。洗护多少钱？"
        assert research.review(plan, incomplete)["used"] == 1
        async_calls = AsyncMock(
            side_effect=[
                answer(incomplete),
                answer(script()),
                answer(dict(reply="改好", end=dict(cta="看看颜色")), "edit_script"),
            ]
        )
        with patch.object(film, "think", async_calls):
            x = film.chat("", item["id"], "给我写脚本", ref)
            calls = async_calls.call_args_list
            assert "有人关心每季洗护费用" in calls[0].args[0][0]["content"]
            assert "片尾给出" in calls[1].args[0][-1]["content"]
            assert x["adoption"]["used"] == 4 and len(x["adoption"]["tasks"]) == 4
            y = film.chat(x["id"], "", "换片尾引导")
            assert y["adoption"]["version"] == 2 and y["adoption"]["used"] == 3
            assert x["screenKey"] != y["screenKey"]
        old = film.load(y["id"])
        old.pop("adoption")
        old.update(id="b" * 12, state="制作中")
        film.keep(old)
        other = deepcopy(old)
        other.update(id="c" * 12, research=None)
        film.keep(other)
        ids = [other["id"], old["id"], x["id"]]
        with patch.object(film, "launch", side_effect=AssertionError):
            triple = film.compare(ids)
            assert (
                len(triple["checks"]) == 3
                and triple["rows"][1]["adoption"]["stage"] == "历史回看"
            )
            assert film.compare(ids[:2])["rows"][0]["adoption"] is None
            assert "adoption" not in film.load(old["id"])
            assert (
                desk.dispatch("film_compare", dict(ids=[x["id"], x["id"]])).status_code
                == 400
            )
        print("编导调研摘要、拍摄清单、自动纠偏、证据拦截、改稿重算、三稿只读复核 OK")
