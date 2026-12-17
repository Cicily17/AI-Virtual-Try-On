"""两套排期算法对拍：没有 ERP 的小厂按产能表算的（services/factories.py），和 ERP 里那套 smart_sched 算的，完工日、补纱量、每道工序的起止日是不是一样。
python -m evals.schedule 4000 结果.json    不连 ERP，不调模型。smart_sched 在相邻仓库 erpnext-lab。数据是随机的，只说明两套口径一致，不说明和真厂交期相符。"""
import datetime, importlib.util, json, random, sys
from pathlib import Path

from services import erp, factories

src = Path(__file__).resolve().parents[2] / "erpnext-lab/apps/smart_sched/smart_sched/calc.py"
spec = importlib.util.spec_from_file_location("calc", src)
calc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(calc)
YARNS = ("燕麦", "灰", "岩灰", "驼色")
day = lambda n: datetime.date(2026, 12, 1) + datetime.timedelta(n)
SUNDAYS = [str(day(n)) for n in range(900) if day(n).weekday() == 6]


def recipes(style):
    """一款每个颜色尺码用多少纱、每道工序几分钟，写成 ERP 物料清单的样子。"""
    version = style["revision"].rsplit("-", 1)[1]
    return {
        erp.CFG["sku"].format(style=style["style"], color=c, size=z, version=version): {
            "编号": "x", "行": [("纱-" + c, style["grams"][z] / 1000)], "工序": [(o, o, m) for o, m in style["minutes"].items()],
        }
        for c in style["colors"] for z in style["sizes"]
    }


def by_erp(f, counts, early, today, ahead):
    boms = {k: v for s in erp.STYLES for k, v in recipes(s).items()}
    stock, running = {"纱-" + c: kg for c, kg in f["yarn_kg"].items()}, []
    for _, rows in ahead:
        for code, n in rows.items():
            running.append(("WO", code, n))
            yarn, per = boms[code]["行"][0]
            stock[yarn] = max(0, stock.get(yarn, 0) - n * per)  # 已开工的单已领走纱
    boms["K"] = {"行": list(counts.items())}
    p = calc.promise({
        "物料": {"纱-" + c: {"提前期": f["rush_days"] if c in early else f["yarn_days"]} for c in YARNS},
        "清单": boms, "库存": stock, "订单占用": {}, "在途": {}, "休息日": SUNDAYS, "在制": running,
        "工位": {o: {"人数": n, "日分钟": f["day_minutes"]} for o, n in f["stations"].items()},
    }, "K", 1, today)
    lack = {x["物料"][2:]: round(x["数量"], 3) for x in p["建议采购"] if round(x["数量"], 3) > 0}
    return p["最早交齐日"], lack, [[t["工位"], t["开工"], t["完工"]] for t in p["工段"]]


def main(total, out):
    rnd, off, had = random.Random(20261217), dict(完工日=0, 补纱量=0, 逐工序起止日=0), dict(前面有单=0, 有加急=0, 缺纱=0)
    for _ in range(total):
        style = rnd.choice(erp.STYLES)
        f = dict(
            id="T", stations={o: rnd.randint(1, 6) for o in style["minutes"]}, day_minutes=rnd.choice([420, 450, 480, 540, 600]),
            yarn_kg={c: rnd.choice([0, rnd.randint(0, 120)]) for c in YARNS}, yarn_days=rnd.randint(1, 12), rush_days=rnd.randint(1, 4),
            yarn_per_kg=1000, rates={o: 30 for o in style["minutes"]},
        )

        def order(s):
            codes = erp.skus(s["style"])
            return {k: n for k in codes for n in [rnd.choice([0, rnd.randint(1, 150)])] if n} or {codes[0]: 5}

        counts, early = order(style), [c for c in style["colors"] if rnd.random() < 0.4]
        ahead = [(s, order(s)) for s in rnd.choices(erp.STYLES, k=rnd.choice([0, 0, 1, 2]))]
        today = str(datetime.date(2026, 12, 12) + datetime.timedelta(rnd.randint(0, 400)))
        mine = factories.estimate(f, style, counts, early, today=today, ahead=ahead)
        finish, lack, steps = by_erp(f, counts, early, today, ahead)
        off["完工日"] += mine["finish"] != finish
        off["补纱量"] += mine["kg"] != lack
        off["逐工序起止日"] += [[x[0], x[2], x[3]] for x in mine["排期"]] != steps
        had["前面有单"] += bool(ahead)
        had["有加急"] += bool(early)
        had["缺纱"] += bool(mine["kg"])
    got = dict(说明="随机造的工厂和订单，两套算法各算一遍。只说明口径一致，不说明和真厂交期相符。", 组数=total, 不一致=off, 其中=had)
    Path(out).write_text(json.dumps(got, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps(got, ensure_ascii=False))


if __name__ == "__main__":
    main(int(sys.argv[1]), sys.argv[2])
