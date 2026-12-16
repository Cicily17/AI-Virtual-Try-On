"""产区里的工厂。接了 ERP 的照旧在 ERP 里实算；没有 ERP 的只在 scenario.json 的
factories 里填一张产能表：各工序工位数、每天工作分钟、纱线库存、到货天数、小时费率。

估算口径和 ERP 试算一致：各工序整批做完再流到下一道，周日休息，缺的纱到齐才开织；
已经分给这家厂的询单排在前面，并先占用它的纱。结果标「按表估算」，不是工厂的承诺。
"""
from . import erp
import datetime, math


def every():
    return erp.CFG.get("factories") or []


def get(ident):
    f = next((f for f in every() if f["id"] == ident), None)
    if not f:
        raise ValueError("没有这家工厂")
    return f


def main():
    """接了 ERP 的那家。配置里没写工厂清单时就是样厂自己。"""
    return next(
        (f for f in every() if f.get("erp")), dict(id="", name=erp.CFG["factory"], erp=True)
    )


def tables(code):
    """能做这一款、没有 ERP 的工厂。"""
    return [f for f in every() if not f.get("erp") and code in f.get("styles", [])]


def label(f):
    return f["name"] + ("　演示数据" if f.get("demo") else "")


def need(s, counts):
    """一张单的件数、各色用纱公斤数、各工序负荷分钟。counts 是 {成品料号: 件数}。"""
    version = s["revision"].rsplit("-", 1)[1]
    pieces, kg = 0, {}
    for color in s["colors"]:
        for size in s["sizes"]:
            n = counts.get(
                erp.CFG["sku"].format(style=s["style"], color=color, size=size, version=version), 0
            )
            pieces += n
            kg[color] = kg.get(color, 0) + n * s["grams"][size] / 1000
    return pieces, kg, {op: pieces * m for op, m in s["minutes"].items()}


def workday(day):
    while day.weekday() == 6:
        day += datetime.timedelta(days=1)
    return day


def estimate(f, s, counts, early=(), need_by=None, today=None, ahead=()):
    """按产能表估完工日和成本。ahead 是已分给这家厂的 [(款式配置, 数量)]。"""
    if not s.get("minutes"):
        raise ValueError(s["style"] + " 的款式配置里没有各工序标准工时，不能按表估算")
    # 产能表是手填的，填漏了直接说缺什么。
    gaps = [k for k in ("day_minutes", "yarn_days", "rush_days", "yarn_per_kg") if not f.get(k)] + [
        f"{k}.{op}" for k in ("stations", "rates") for op in s["minutes"] if not (f.get(k) or {}).get(op)
    ]
    if gaps:
        raise ValueError("产能表没填全：" + "、".join(gaps))
    today = datetime.date.fromisoformat(today or erp.clock())
    pieces, kg, load = need(s, counts)
    stock, queue = dict(f.get("yarn_kg") or {}), {}
    for other, n in ahead:
        _, used, busy = need(other, n)
        for color, x in used.items():
            stock[color] = max(0, stock.get(color, 0) - x)
        for op, minutes in busy.items():
            queue[op] = queue.get(op, 0) + minutes
    # 克数累加有浮点尾数，恰好等于库存时不能算缺。
    buy = {c: round(x - stock.get(c, 0), 3) for c, x in kg.items() if x - stock.get(c, 0) > 1e-6}
    ready = max(
        [
            today + datetime.timedelta(days=f["rush_days"] if c in early else f["yarn_days"])
            for c in buy
        ]
        or [today]
    )
    stages, day = [], None
    for op, minutes in load.items():
        daily = f["stations"][op] * f["day_minutes"]
        days = max(1, math.ceil((minutes + queue.get(op, 0)) / daily - 1e-9))
        start = workday(ready) if day is None else workday(day + datetime.timedelta(days=1))
        day = start
        for _ in range(days - 1):
            day = workday(day + datetime.timedelta(days=1))
        stages.append([op, minutes, str(start), str(day)])
    finish = str(day)
    material = round(sum(kg.values()) * f["yarn_per_kg"], 2)
    labor = round(sum(m / 60 * f["rates"][op] for op, m in load.items()), 2)
    amount = round(pieces * s["price"], 2)
    total = round(material + labor, 2)
    return dict(
        finish=finish,
        as_of=str(today),
        need_by=need_by,
        on_time=finish <= need_by if need_by else None,
        kg=buy,
        排期=stages,
        amount=amount,
        cost=dict(
            material=material,
            labor=labor,
            total=total,
            margin=round(amount - total, 2),
            rate=round((amount - total) / amount * 100, 1) if amount else None,
            note="按产能表上的纱价和小时费率估算，不含管理费、损耗和运费",
        ),
        basis="按表估算",
    )
