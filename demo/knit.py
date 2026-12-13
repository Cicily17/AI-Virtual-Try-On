"""虚构羊绒厂，复用相邻 erpnext-lab 的纯计算模块。无数据库连接。"""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "erpnext-lab/apps/smart_sched"))
from smart_sched.calc import promise

# 每件用纱量（克，含损耗）来自假设的样衣记录，按克计算避免浮点尾差。
grams = {"S": 230, "M": 250, "L": 270}
steps = [("织片", 30, 4), ("套口", 10, 2), ("缩绒", 3, 1),
         ("整烫", 4, 1), ("检验", 2, 1)]
examples = {
    "大宗": {"燕麦": {"M": 300}},
    "补货": {"燕麦": {"S": 40, "M": 80, "L": 40},
             "灰": {"S": 20, "M": 40, "L": 20}},
}

def plan(matrix, expedited=False):
    batch = "试算汇总"
    yarn = {"燕麦": 20000, "灰": 15000}
    boms = {batch: {"行": []}}
    demand = {}
    for color, sizes in matrix.items():
        if color not in yarn:
            raise ValueError("未知纱色")
        for size, count in sizes.items():
            if type(count) is not int or count < 0 or size not in grams:
                raise ValueError("尺码或件数无效")
            if not count:
                continue
            sku = f"C01-{color}-{size}"
            boms[batch]["行"].append((sku, count))
            boms[sku] = {"编号": f"BOM-{sku}-V1", "行": [(color, grams[size])],
                         "工序": [(name, name, minutes) for name, minutes, _ in steps]}
            demand[color] = demand.get(color, 0) + count * grams[size]
    if not demand:
        raise ValueError("至少需要一件")
    data = {"物料": {c: {"提前期": 2 if expedited else 5} for c in yarn},
            "清单": boms, "库存": yarn, "订单占用": {},
            "在途": {"燕麦": [("PO-DEMO", 5000, "2026-12-14")]},
            "休息日": ["2026-12-13", "2026-12-20", "2026-12-27", "2027-01-03"],
            "工位": {name: {"人数": n, "日分钟": 480} for name, _, n in steps}}
    # 临时根只汇总需求，不代表成品，不落库。示例没有成衣库存或占用。
    result = promise(data, batch, 1, "2026-12-12", need_by="2026-12-26")
    return {"需求kg": {c: g / 1000 for c, g in demand.items()},
            "新购kg": {r["物料"]: r["数量"] / 1000 for r in result["建议采购"]},
            "建议工单": [r for r in result["建议工单"] if r["物料"] != batch],
            "排期": [[s[k] for k in ("工位", "负荷分钟", "开工", "完工")] for s in result["工段"]],
            "结论": result["结论"], "瓶颈": result["卡在"],
            "待核实": [s for s in result["要人定的"] if not s.startswith(batch + " ")]}

if __name__ == "__main__":
    runs = {name: plan(lines) for name, lines in examples.items()}
    runs["补货加急"] = plan(examples["补货"], True)
    print(json.dumps(runs, ensure_ascii=False, indent=2))
