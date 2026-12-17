"""把换装评测算成一张表。python -m evals.report proof.mjs的输出 结果.json"""
import json, sys
from pathlib import Path

from services import magic

probe, out = map(Path, sys.argv[1:3])
home = Path(__file__).parent
data, plan = json.loads(probe.read_text()), json.loads((home / "换装用例.json").read_text())
logs = {x["id"]: x for f in (home / "出图").glob("*.json") for x in [json.loads(f.read_text())]}
rows = [r for r in data["rows"] if any(c["id"] == r["id"] for c in plan)]
items = [dict(id=r["id"], **g) for r in rows for g in r["件"]]
apart = lambda p, q: round(magic.apart(magic.parts(p), magic.parts(q)), 1)
mean = lambda v: round(sum(v) / len(v), 1) if v else None
rate = lambda v: f"{sum(v)}/{len(v)}"
seen = [g for g in items if g["色差"] is not None and g["交付色差"] is not None]
# 人工框：不经过程序认范围，直接在框里取中间色。
hand = [dict(id=g["id"], key=g["key"], 前=apart(g["商品"], g["框"][0]), 后=apart(g["商品"], g["框"][1]), 程序前=g["色差"], 程序后=g["交付色差"]) for g in seen if g["框"]]
moved = [g for g in seen if g["校色"]]
# 故意认错：两件商品本来差 10 以上才算数，量不到也算报了。
wrong = [dict(id=g["id"], 商品=g["key"], 换成=k, 两件相差=far, 报了=v is None or apart(data["tints"][k], v) > magic.NEAR)
         for g in seen for k, v in g["认错"].items() for far in [apart(data["tints"][k], g["商品"])] if far > 10]
shapes = [ok for c in plan for ok in (logs[c["id"]]["shape"] or {}).values()]
# 没用来调过代码的图。
fresh = [dict(id=r["id"], 色差=[g["色差"], g["交付色差"]], 人工框=[apart(g["商品"], v) for v in g["框"]]) for r in data["rows"] if r not in rows for g in r["件"]]
table = dict(
    说明="人物是 AI 生成的，商品是店里在售款。颜色目标从商品图上量，色差是 CIEDE2000（kL=2），5 以内算合格。数字由最终版代码在同一批出图上重算。",
    套数=f"{len(rows)}/{len(plan)}", 件数=len(items), 量到颜色=rate([g["色差"] is not None for g in items]),
    平均秒数=mean([r["秒"] for r in rows]), 量一次毫秒=mean([r["量一次毫秒"] for r in rows]),
    合格=dict(校色前=rate([g["色差"] <= magic.NEAR for g in seen]), 校色后=rate([g["交付色差"] <= magic.NEAR for g in seen])),
    平均色差=dict(校色前=mean([g["色差"] for g in seen]), 校色后=mean([g["交付色差"] for g in seen])),
    最大色差=dict(校色前=max(g["色差"] for g in seen), 校色后=max(g["交付色差"] for g in seen)),
    校过的几件=dict(件数=len(moved), 平均色差=[mean([g["色差"] for g in moved]), mean([g["交付色差"] for g in moved])]),
    人工框复核=dict(件数=len(hand), 合格=[rate([h["前"] <= magic.NEAR for h in hand]), rate([h["后"] <= magic.NEAR for h in hand])], 平均色差=[mean([h["前"] for h in hand]), mean([h["后"] for h in hand])],
               和程序结论一致=rate([(h["前"] <= magic.NEAR) == (h["程序前"] <= magic.NEAR) for h in hand] + [(h["后"] <= magic.NEAR) == (h["程序后"] <= magic.NEAR) for h in hand])),
    故意认错=dict(试了=len(wrong), 报出来=rate([w["报了"] for w in wrong])),
    脸上变了的像素=f"{sum(r['脸上变了的像素'][0] for r in rows)}/{sum(r['脸上变了的像素'][1] for r in rows)}",
    看图模型核对版型=rate(shapes), 页面报错=[e for x in logs.values() for e in x["errors"]],
    人工框和程序不一致的=[h for h in hand if (h["前"] <= magic.NEAR) != (h["程序前"] <= magic.NEAR) or (h["后"] <= magic.NEAR) != (h["程序后"] <= magic.NEAR)],
    留出的=fresh,
    认错没报出来的=[w for w in wrong if not w["报了"]],
)
out.write_text(json.dumps(dict(table, 明细=[{k: v for k, v in g.items() if k != "认错"} for g in items]), ensure_ascii=False, indent=1) + "\n")
print(json.dumps(table, ensure_ascii=False, indent=1))
