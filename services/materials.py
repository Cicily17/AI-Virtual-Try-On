"""素材库：口播每一句的事实依据。

两类素材：一类从 ERP 的版次、用纱清单和工艺路线现取；一类是企业给的原件
（牧场视频、质检报告、工艺单），登记在 assets/素材登记.json。
口播句尾写〔素材编号〕，不含事实的过渡句写〔过渡〕；没有依据的句子不能送审。
"""
from . import erp
import json, re

FILE = erp.ROOT / "assets/素材登记.json"
MARK = re.compile(r"〔([^〔〕]{1,40})〕\s*$")
PLAIN = "过渡"
QUOTE = "原片选段"
ORDINAL = "一二三四五六七八九十"
# 每道工序做什么、查什么。换了工序名时退回通用说法。
TELL = {
    "织片": "织机按版型织出一片片衣料。",
    "套口": "把相邻衣片的线圈一个个对上，再连起来。",
    "缩绒": "下水处理，让绒面起来。",
    "整烫": "把衣服摊回台面，理顺肩线和下摆。",
    "检验": "出厂前最后一道。",
}
CHECKS = {
    "织片": "核对针密、片长和左右衣片",
    "套口": "对齐肩线、领口和袖窿，检查漏针",
    "缩绒": "记录缩前缩后尺寸，复核手感与缩水",
    "整烫": "按样版定型，复量衣长和胸宽",
    "检验": "核对尺寸公差、色差与缝合质量",
}


def split(line):
    """把口播句和句尾的素材编号分开。"""
    m = MARK.search(line)
    if not m:
        return line.strip(), []
    return line[: m.start()].strip(), [x for x in re.split(r"[、，,\s]+", m[1]) if x]


def spoken(line):
    """配音、字幕和分段文案用的句子，不带素材编号。"""
    return split(line)[0]


def code_of(revision):
    """制作单记的是款版，素材按款取；对不上就按主款。"""
    return next((s["style"] for s in erp.STYLES if s["revision"] == revision), None)


def route(code=None):
    """从 ERP 取这一款的版次、各码用纱和工序。"""
    s = erp.style(code)
    d = erp.call("studio", revision=s["revision"])
    if not d["rows"]:
        raise ValueError(s["revision"] + " 还没有生效的用纱清单和工艺路线")
    size = (s.get("measure") or {}).get("size") or s["sizes"][0]
    of = lambda r: r["item"].split("-")[-2]
    grams = {}
    for r in d["rows"]:
        grams.setdefault(
            of(r),
            round(sum(y["qty"] for y in r["yarn"] if y["unit"].lower() == "kg") * 1000),
        )
    # 出处写主色那张用纱清单：口播讲的是主色，专家对着看才对得上。各色克数相同。
    sized = [r for r in d["rows"] if of(r) == size] or d["rows"]
    base = next((r for r in sized if f'-{s["colors"][0]}-' in r["item"]), sized[0])
    return dict(
        style=s,
        revision=d["revision"],
        sealed=d["sealed"],
        length=d["length"],
        size=size,
        grams={z: grams[z] for z in s["sizes"] if z in grams},
        bom=base["bom"],
        steps=[
            dict(
                name=x["name"].split("-")[-1],
                station=x["station"],
                minutes=round(x["minutes"]),
                capacity=int(x["capacity"]),
            )
            for x in base["steps"]
        ],
    )


def registered(code=None):
    """企业给的原件。demo 为真的是演示占位，没有原件。"""
    if not FILE.exists():
        return []
    own = erp.style(code)["style"]
    return [
        dict(
            id=str(x["id"]),
            kind=x.get("kind", "原件"),
            fact=x.get("fact", ""),
            source=x.get("source", ""),
            demo=bool(x.get("demo")),
        )
        for x in json.loads(FILE.read_text())
        if x.get("style") in (None, "", own)
    ]


def library(code=None, r=None):
    """这一款现在能引用的全部素材：[{id, kind, fact, source, demo}]。"""
    r = r or route(code)
    rev, steps = r["revision"], r["steps"]
    live = lambda ident, fact, source: dict(
        id=ident, kind="ERP 工艺数据", fact=fact, source=source, demo=False
    )
    rows = [
        live(
            "版次",
            f"{rev} {r['size']} 码样版衣长 {r['length'] / 10:g} 厘米，"
            + ("已封样" if r["sealed"] else "未封样，尺寸是版上的目标值"),
            "ERP 版次单 " + rev,
        ),
        live(
            "用纱",
            "每件用纱 " + "、".join(f"{z} 码 {g} 克" for z, g in r["grams"].items()),
            "ERP 用纱清单 " + r["bom"],
        ),
        live(
            "工序",
            f"工艺路线 {len(steps)} 道：" + "、".join(x["name"] for x in steps)
            + f"，标准工时合计 {sum(x['minutes'] for x in steps)} 分/件",
            "ERP 工艺路线 " + rev,
        ),
    ] + [
        live(
            x["name"],
            f"{x['name']}：标准工时 {x['minutes']} 分/件，{x['capacity']} 个工位。检查要点："
            + CHECKS.get(x["name"], "按工位说明检查"),
            "ERP 工位 " + x["station"],
        )
        for x in steps
    ]
    taken = {x["id"] for x in rows} | {PLAIN, QUOTE}
    return rows + [x for x in registered(code) if x["id"] not in taken]


def draft(code=None):
    """按这一款的工艺数据起一版口播，每句句尾带素材编号。数字都从 ERP 现取。"""
    r = route(code)
    s, steps = r["style"], r["steps"]
    if len(steps) > len(ORDINAL):
        raise ValueError("工序太多，请手工起稿")
    others = "，".join(f"{z}码{g}克" for z, g in r["grams"].items() if z != r["size"])
    script = [
        f"一件羊绒衫，为什么从织机上下来，还不能直接交货？今天把这件{s['style_name']}拆成{ORDINAL[len(steps) - 1]}道工序，看每一步在检查什么。〔工序〕",
        f"先说用料。这件{r['size']}码样版，每件用纱{r['grams'][r['size']]}克"
        + ("，" + others if others else "")
        + "，都写在用纱清单上。〔用纱〕",
    ]
    for i, x in enumerate(steps):
        script.append(
            f"第{ORDINAL[i]}步，{x['name']}。{TELL.get(x['name'], '')}"
            f"这一步标准工时每件{x['minutes']}分钟，要{CHECKS.get(x['name'], '按工位说明检查')}。〔{x['name']}〕"
        )
    script += [
        f"这件{r['size']}码样版标的衣长是{r['length'] / 10:g}厘米。这是版上的目标，成衣到底多长，还得按同一个量法去核实。〔版次〕",
        "下次试穿，先看肩线，再抬一抬手，看下摆停在哪里。你最想看哪一步的近景？下次就从那里讲起。〔过渡〕",
    ]
    return dict(
        title=f"{s['style_name']}的{ORDINAL[len(steps) - 1]}道工序",
        script=script,
        notes=f"按 {r['revision']} 的 ERP 工艺数据起稿，每句句尾是素材编号。改数字前先改 ERP。",
        revision=r["revision"],
    )


def basis(script, excerpts=(), code=None, own=None):
    """逐句核对依据，返回 [{n, text, ids, facts, demo}]。有句子没标或编号不存在就报错。
    own 是稿件自带的依据（故事片带的是商品页参数），给了就不去 ERP 取素材库。"""
    quoted = {x["text"]: x for x in excerpts}
    lib, rows, missing = None, [], []
    for n, line in enumerate(script, 1):
        text, ids = split(line)
        ids = [x for x in ids if x != PLAIN] or ids
        if not ids:
            x = quoted.get(line)
            if not x:
                missing.append(n)
                continue
            rows.append(
                dict(n=n, text=text, ids=[QUOTE], demo=False,
                     facts=[f"他人原片 {x['start']}–{x['end']} 秒，逐字引用"])
            )
        elif ids == [PLAIN]:
            rows.append(dict(n=n, text=text, ids=ids, demo=False, facts=["过渡句，不含需要举证的事实"]))
        else:
            if lib is None:
                lib = {x["id"]: x for x in (library(code) if own is None else own)}
            unknown = [x for x in ids if x not in lib]
            if unknown:
                raise ValueError(f"第 {n} 段的素材编号「{unknown[0]}」不在素材库里")
            rows.append(
                dict(
                    n=n,
                    text=text,
                    ids=ids,
                    demo=any(lib[x]["demo"] for x in ids),
                    facts=[
                        lib[x]["fact"]
                        + "（" + lib[x]["source"] + "）"
                        + ("（演示占位）" if lib[x]["demo"] and "演示占位" not in lib[x]["fact"] else "")
                        for x in ids
                    ],
                )
            )
    if missing:
        raise ValueError(
            "第 " + "、".join(map(str, missing)) + " 段没有标依据。句尾写〔素材编号〕，不含事实的过渡句写〔过渡〕"
        )
    return rows
