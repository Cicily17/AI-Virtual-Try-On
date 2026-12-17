"""工艺管理：一个款版从改款到封样的六关，界面是版次单本身（分页签、主按钮）和「工艺管理」工作区。

每一关的结果都从 ERP 单据和本机制版工程现取：图纸一改，后面的关自动掉回去。
版次单上的「工艺状态」「当前负责」只是这份结果的快照，给列表筛选和工作区计数用；
每次在版次单上操作、打开版次单、用纱清单或审核单变动时重算，送审和封样仍以现场核对为准。
AI 只提请（出预览、算草稿、送审）；确认图纸、提交用纱清单、专家通过、封样都由人点。
制版工程在宿主机，经站点配置 ordos_cad_url（services/cad.py）调用。
"""
import hashlib
import json

import frappe
import requests

from cashmere_hub import knit

QA = "【回归测试】"
TOL = 10  # 打样衣长、半胸宽允差 mm（演示公差，入企后按厂里标准改）
DESIGN = ["Cashmere Patternmaker", "Manufacturing Manager", "System Manager"]
WORK = ["Manufacturing User", "Manufacturing Manager", "System Manager"]
VIEW = WORK + ["Cashmere Patternmaker", "Ordos Expert"]
MANAGERS = {"Manufacturing Manager", "System Manager"}
DIMS = [("length_mm", "衣长"), ("width_mm", "半胸宽"), ("sleeve_mm", "袖长"), ("top_mm", "袖顶宽")]
TITLES = ["改款", "制版出图", "用纱与工序", "工艺审核", "打样实测", "封样"]


class CadDown(frappe.ValidationError):
    pass


def spec(doc):
    return {k: doc.get(k) for k, _ in DIMS}


def _doc(revision):
    doc = frappe.get_doc("Cashmere Revision", revision)
    doc.check_permission("read")
    return doc


def _open(revision):
    doc = _doc(revision)
    if doc.docstatus != 0:
        frappe.throw(f"{revision} 已封样，图纸和工艺不能再改；要改请新建版次")
    return doc


def cad(action, doc, **extra):
    url, key = frappe.conf.get("ordos_cad_url"), frappe.conf.get("ordos_cad_token")
    if not url or not key:
        raise CadDown("制版服务没接上：站点配置缺 ordos_cad_url，运行 scenarios/cashmere_factory/craft.sh")
    body = dict(
        action=action,
        revision=doc.name,
        source=doc.previous_revision,
        spec=spec(doc),
        dxf=doc.dxf_path,
        image=doc.image_path,
        author=frappe.session.user,
    )
    body.update(extra)
    try:
        r = requests.post(url, json=body, headers={"x-ordos-cad": key}, timeout=90)
    except requests.RequestException:
        raise CadDown("制版服务连不上：在本机运行 services/start.sh（或 python -m services.cad）")
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code != 200:
        frappe.throw(data.get("error") or f"制版服务出错（{r.status_code}）")
    return data


def live(doc):
    """本机制版工程的现状；连不上或工程出错时返回 (None, 原因)，页面照样能打开。"""
    try:
        return cad("state", doc), None
    except frappe.ValidationError as exc:
        frappe.clear_messages()
        return None, str(exc)


def _not_designer(what):
    """录打样、生成用纱是车间和计划员的事：版师不给自己的版过这两关（主管除外）。"""
    roles = set(frappe.get_roles())
    if "Cashmere Patternmaker" in roles and not roles & MANAGERS:
        frappe.throw(f"{what}由计划员或车间做，版师账号不能代做")


def _store(doc, data):
    keep = ("project", "cad_revision", "hash", "variables", "pieces", "area_m2", "checks", "registered", "svg")
    record = {k: data.get(k) for k in keep}
    record["spec"] = spec(doc)
    record["history"] = (data.get("history") or [])[-30:]
    # 制版调用最长要等一阵：写之前锁住这张单再看一眼，期间封了样就不写。
    if frappe.db.get_value("Cashmere Revision", doc.name, "docstatus", for_update=True) != 0:
        frappe.throw(f"{doc.name} 已封样，图纸不能再入档")
    frappe.db.set_value(
        "Cashmere Revision",
        doc.name,
        dict(
            cad_project=data["project"],
            cad_revision=data["cad_revision"],
            cad_hash=data["hash"],
            cad_synced=frappe.utils.now(),
            cad_record=json.dumps(record, ensure_ascii=False),
            cad_files=json.dumps(data.get("files") or {}, ensure_ascii=False),
        ),
    )
    doc.reload()


def record(doc):
    return json.loads(doc.cad_record or "{}")


def _items(revision):
    return frappe.get_all(
        "Item", filters={"custom_cashmere_revision": revision}, pluck="name", order_by="name"
    )


def _boms(items):
    """每个成品料号：(料号, 生效的用纱清单, 草稿)。"""
    rows = []
    for item in items:
        boms = frappe.get_all(
            "BOM",
            filters={"item": item, "docstatus": ["<", 2]},
            fields=["name", "docstatus", "is_active", "is_default"],
            order_by="creation desc",
        )
        ready = next((b for b in boms if b.docstatus == 1 and b.is_active and b.is_default), None)
        draft = next((b for b in boms if b.docstatus == 0), None)
        rows.append((item, ready, draft))
    return rows


def bom_mark(doc):
    """当前生效用纱清单的指纹。送审单写着它，审核后换了用纱清单，这张单就不算数。"""
    rows = sorted(f"{item}:{ready.name}" for item, ready, _ in _boms(_items(doc.name)) if ready)
    return "用纱" + hashlib.sha1("|".join(rows).encode()).hexdigest()[:12] if rows else ""


def tickets(doc):
    """这个款版的工艺审核单。写着当前图纸校验值和用纱清单指纹、又不是回归测试的，才算封样依据。"""
    if not frappe.db.exists("DocType", "Ordos Review"):
        return []
    out, mark = [], bom_mark(doc)
    for r in frappe.get_all(
        "Ordos Review",
        filters={"revision": doc.name, "stage": "工艺"},
        fields=["name", "workflow_state", "opinion", "brief", "creation"],
        order_by="creation",
    ):
        brief = r.brief or ""
        out.append(
            dict(
                ticket=r.name,
                state=r.workflow_state,
                opinion=r.opinion or "",
                test=brief.startswith(QA),
                current=bool(doc.cad_hash and mark)
                and doc.cad_hash in brief
                and mark in brief
                and not brief.startswith(QA),
                at=str(r.creation)[:16],
            )
        )
    return out


def approved(doc):
    return [t["ticket"] for t in tickets(doc) if t["current"] and t["state"] == "专家通过"]


def diff(doc):
    src = frappe.db.get_value(
        "Cashmere Revision", doc.previous_revision, [k for k, _ in DIMS], as_dict=True
    ) if doc.previous_revision else None
    return [
        dict(key=k, label=label, value=doc.get(k), source=src and src[k], changed=bool(src) and src[k] != doc.get(k))
        for k, label in DIMS
    ]


def gates(doc, now=None, why_offline=None, sealing=False):
    """六关。now 是本机制版工程现状（连不上时为 None，只按 ERP 记录判断）。
    sealing：封样提交途中调用。那时单据已标成已提交，要按未封样来查。"""
    rec, out = record(doc), []

    def gate(key, owner, ok, state, why, todo, lines=(), action=None, ticket=None):
        out.append(dict(key=key, title=TITLES[len(out)], owner=owner, ok=ok, state=state, why=why, todo=todo, lines=list(lines), action=None if ok else action, ticket=ticket))

    changed = [d for d in diff(doc) if d["changed"]]
    gate(
        "spec",
        "版师",
        True,
        "通过",
        [],
        "",
        ["来源版 " + doc.previous_revision + "，改了：" + ("、".join(f"{d['label']} {d['source']}→{d['value']} mm" for d in changed) or "尺寸没变")]
        if doc.previous_revision
        else ["首版，没有来源版"],
    )

    # 2 制版出图
    why, lines = [], []
    pending = (now or {}).get("pending") or []
    if not doc.cad_hash:
        why.append("还没出图入档")
    else:
        if {k: float(v) for k, v in (rec.get("spec") or {}).items()} != {k: float(v) for k, v in spec(doc).items()}:
            why.append("图纸记录的尺寸和版次单对不上")
        bad = [c["name"] for c in rec.get("checks") or [] if not c["ok"]]
        if bad:
            why.append("图纸核对没过：" + "、".join(bad))
    sealed = doc.docstatus == 1 and not sealing
    if now is not None and sealed:
        # 已封样的以封存的图纸为准；本机工程之后的改动只提示，不影响封存结果。
        if now.get("hash") != doc.cad_hash or pending:
            lines.append("封样后本机制版工程又有改动或预览，不影响已封存的图纸；要改请新建版次")
        pending = []
    elif now is not None:
        if not now.get("exists"):
            if doc.cad_hash:
                why.append("本机找不到这个款版的制版工程")
        else:
            if pending:
                why.append(f"制版工程里有 {len(pending)} 条预览等版师确认")
            if now.get("modified_outside"):
                why.append("制版工程在制版软件外被改过，还没记成一个版本")
            if doc.cad_hash and now.get("hash") != doc.cad_hash:
                drift = "、".join(f"{d['name']} 图纸 {d['cad']:g} / 版次单 {d['erp']:g} mm" for d in now.get("drift") or [])
                if drift:
                    why.append("图纸尺寸和版次单不一致：" + drift)
                elif now.get("cad_revision") != doc.cad_revision:
                    why.append(f"制版工程已到第 {now.get('cad_revision')} 版，ERP 入档的是第 {doc.cad_revision} 版")
                elif not now.get("modified_outside"):
                    why.append("制版工程内容和 ERP 入档的不一样")
    elif why_offline:
        lines.append("没能核对本机制版工程：" + why_offline)
    moved = bool(doc.cad_hash and now and now.get("exists") and now.get("hash") != doc.cad_hash)
    if pending:
        action, todo = "confirm", "版师在版次单看预览图，确认提交或放弃"
    elif moved and now.get("modified_outside"):
        action, todo = None, "制版工程在软件外被改过：在制版软件里提交成一个版本再点「同步图纸入档」，或回到上一版"
    elif moved and now.get("drift"):
        action, todo = "preview", "版师点「按版次尺寸出图」把图纸改回版次单尺寸；要用新尺寸就新建改款版次"
    elif moved:
        action, todo = "sync", "版师在版次单点「同步图纸入档」"
    else:
        action, todo = "preview", "版师在版次单点「按版次尺寸出图」"
    gate("cad", "版师", not why, "通过" if not why else "待确认" if pending else "待办", why, todo, lines, action)

    # 3 用纱与工序
    rows = _boms(_items(doc.name))
    missing = [i for i, ready, _ in rows if not ready]
    drafts = [d.name for _, ready, d in rows if not ready and d]
    why = (
        ["还没有成品料号和用纱清单"]
        if not rows
        else [f"{len(missing)} 个规格的用纱清单还没提交（草稿 {len(drafts)} 张）"]
        if missing
        else []
    )
    short = 0
    if rows and doc.previous_revision:
        short = len(_items(doc.previous_revision)) - len(rows)
        if short > 0:
            why.append(f"比来源版少 {short} 个颜色尺码规格")
    if doc.previous_revision and (not rows or short > 0):
        action, todo = "bom_draft", "计划员在版次单点「生成用纱清单草稿」"
    elif not rows:
        action, todo = "bom_new", "计划员在 ERP 建成品料号和用纱清单"
    else:
        action, todo = "bom_list", "计划员核对用纱清单草稿并逐张提交"
    gate("bom", "计划员", not why, "通过" if not why else "草稿待提交" if drafts else "待办", why, todo, [f"{len(rows)} 个规格"], action)

    # 4 工艺审核
    ts = tickets(doc)
    current = [t for t in ts if t["current"]]
    passed = [t for t in current if t["state"] == "专家通过"]
    waiting = [t for t in current if t["state"] == "待专家审核"]
    back = [t for t in current if t["state"] == "退回修改"]
    stale = [t for t in ts if not t["current"] and not t["test"]]
    lines = [f"{len(stale)} 张工艺单不带当前图纸校验值（商户台发起，或图纸改动之前送的），不作封样依据"] if stale else []
    if passed:
        gate("review", "专家", True, "通过", [], "", ["依据 " + passed[-1]["ticket"]] + lines, ticket=passed[-1]["ticket"])
    elif waiting:
        gate("review", "专家", False, "待专家审核", [waiting[-1]["ticket"] + " 待专家审核"], f"专家在审核单 {waiting[-1]['ticket']} 里填意见，通过或退回", lines, "open_ticket", waiting[-1]["ticket"])
    elif back:
        gate("review", "版师", False, "退回修改", [back[-1]["ticket"] + " 退回：" + back[-1]["opinion"]], "按专家意见改（尺寸要改就新建改款版次），再送工艺审核", lines, "open_ticket", back[-1]["ticket"])
    else:
        gate("review", "计划员或版师", False, "待办", ["还没送工艺审核"], "制版和用纱两关过了以后，在版次单点「送工艺审核」", lines, "send_review")

    # 5 打样实测
    got = doc.sample_length_mm and doc.sample_width_mm and doc.sample_weight_g
    why, lines = [], []
    if not got:
        why.append("还没录打样实测")
    else:
        dl, dw = doc.sample_length_mm - doc.length_mm, doc.sample_width_mm - doc.width_mm
        lines.append(f"衣长差 {dl:+d} mm，半胸宽差 {dw:+d} mm（允差 ±{TOL} mm），克重 {doc.sample_weight_g:g} g")
        if abs(dl) > TOL or abs(dw) > TOL:
            why.append(f"打样超出允差：衣长差 {dl:+d} mm，半胸宽差 {dw:+d} mm")
        if doc.sample_cad_hash != doc.cad_hash:
            why.append("打样是按旧图纸做的，图纸改过要重新打样")
    gate(
        "sample",
        "车间",
        not why,
        "通过" if not why else "不合格" if got else "待办",
        why,
        "车间按版打样，洗后量衣长、半胸宽、称克重，计划员在版次单录入" if not got else "按当前图纸重新打样再录入",
        lines,
        "sample",
    )

    # 6 封样
    if sealed:
        gate("seal", "版师", True, "已封样", [], "")
    else:
        why = []
        if not doc.image_path:
            why.append("缺本版商品图（版次单「商品图路径」）")
        elif now is not None and now.get("image_ok") is False:
            why.append(f"商品图 {doc.image_path} 在本机找不到")
        if not passed:
            why.append("没有可作依据的专家通过单")
        elif not any(t["ticket"] in (doc.review_note or "") for t in passed):
            why.append("版师意见里还没写审核单号")
        gate(
            "seal",
            "版师",
            False,
            "待办",
            why,
            f"版师在版次单点「封样」，版师意见写明 {passed[-1]['ticket']}" if passed else "前几关过完后，版师在版次单点「封样」",
            action="seal",
        )
    return out


STATUSES = ["待出图", "待确认图纸", "图纸有变动", "待建用纱清单", "用纱待提交", "待送审", "待专家审核", "退回修改", "待打样", "打样不合格", "待封样", "已封样", "已作废"]


def status(doc, g):
    """六关折成一个状态和一个负责岗位，给列表、筛选和工作区计数用。"""
    if doc.docstatus == 2:
        return "已作废", ""
    if doc.docstatus == 1:
        return "已封样", ""
    stuck = next(x for x in g if not x["ok"])
    k, s = stuck["key"], stuck["state"]
    if k == "cad":
        st = "待确认图纸" if s == "待确认" else "图纸有变动" if doc.cad_hash else "待出图"
    elif k == "bom":
        st = "用纱待提交" if s == "草稿待提交" else "待建用纱清单"
    elif k == "review":
        st = s if s in ("待专家审核", "退回修改") else "待送审"
    elif k == "sample":
        st = "打样不合格" if s == "不合格" else "待打样"
    else:
        st = "待封样"
    return st, stuck["owner"]


def touch(doc, now=None, g=None, check=True):
    """重算并存下工艺状态。check：先核对本机制版工程（连不上就只按 ERP 记录算）。
    状态只是快照，算错不能挡住正在做的事：出错记日志，不往外抛。"""
    try:
        if isinstance(doc, str):
            doc = frappe.get_doc("Cashmere Revision", doc)
        if g is None:
            if now is None and check and doc.docstatus == 0:
                now = live(doc)[0]
            g = gates(doc, now)
        st, owner = status(doc, g)
        if (doc.get("craft_status"), doc.get("craft_owner") or "") != (st, owner):
            frappe.db.set_value("Cashmere Revision", doc.name, dict(craft_status=st, craft_owner=owner), update_modified=False)
            doc.craft_status, doc.craft_owner = st, owner
        return st, owner
    except Exception:
        frappe.log_error(title=f"工艺状态没算成：{getattr(doc, 'name', doc)}")
        return None, None


def on_bom(doc, method=None):
    """用纱清单建、提交、作废后，对应版次的状态跟着变。"""
    try:
        rev = frappe.db.get_value("Item", doc.item, "custom_cashmere_revision") if doc.get("item") else None
        if rev and frappe.db.exists("Cashmere Revision", rev):
            touch(rev)
    except Exception:
        frappe.log_error(title=f"工艺状态没算成：用纱清单 {doc.name}")


def on_review(doc, method=None):
    """工艺审核单送审、通过、退回后，对应版次的状态跟着变。"""
    try:
        if doc.get("stage") == "工艺" and doc.get("revision") and frappe.db.exists("Cashmere Revision", doc.revision):
            touch(doc.revision)
    except Exception:
        frappe.log_error(title=f"工艺状态没算成：审核单 {doc.name}")


def _refresh_all():
    return {name: touch(name)[0] for name in frappe.get_all("Cashmere Revision", pluck="name", order_by="name")}


@frappe.whitelist()
def refresh_all():
    """列表上的「重新核对」：逐个版次核对本机制版工程，重算状态。"""
    frappe.only_for(VIEW)
    return _refresh_all()


def refresh_all_job():
    """定时任务：图纸在 ERP 外被改时，列表上的状态最迟一小时内跟上。"""
    _refresh_all()


def _log(doc, text):
    """版次单活动记录里留一笔（谁、什么时候、做了什么）。"""
    doc.add_comment("Info", text)


def next_step(doc, now=None, why_offline=None):
    g = gates(doc, now, why_offline)
    stuck = next((x for x in g if not x["ok"]), None)
    if not stuck:
        return "已封样，可以接单"
    return ("已封样" if doc.docstatus == 1 else "未封样") + f"。卡在「{stuck['title']}」：{stuck['todo']}"


def seal_check(doc):
    """版次单提交（封样）前调用。审核单号沿用原来的提法，其余关卡逐条列出。"""
    if not doc.review_note or not doc.image_path:
        frappe.throw("封样须有版师意见及商品图")
    if not any(t in doc.review_note for t in approved(doc)):
        frappe.throw("封样须在版师意见中写明本款版已通过的工艺审核单号（RV-…-P），且审核单上写着当前图纸校验值")
    now, offline = (None, None) if frappe.flags.ordos_cad_offline else live(doc)
    if offline:
        frappe.throw("封样前要核对本机制版工程，" + offline)
    g = gates(doc, now, sealing=True)
    left = [x["title"] + "（" + "，".join(x["why"]) + "）" for x in g if x["key"] in ("cad", "bom", "sample") and not x["ok"]]
    left += ["本版商品图（" + w + "）" for w in g[-1]["why"] if w.startswith("商品图")]
    if left:
        frappe.throw("封样须先过完：" + "；".join(left))


# ---------- 页面读数 ----------


@frappe.whitelist()
def board():
    frappe.only_for(VIEW)
    rows = []
    for name in frappe.get_list("Cashmere Revision", pluck="name", order_by="style asc, creation asc"):
        doc = frappe.get_doc("Cashmere Revision", name)
        g = gates(doc)
        stuck = next((x for x in g if not x["ok"]), None)
        rows.append(
            dict(
                revision=name,
                style=doc.style,
                style_name=frappe.db.get_value("Cashmere Style", doc.style, "style_name"),
                previous=doc.previous_revision,
                spec=spec(doc),
                sealed=doc.docstatus == 1,
                gates=[dict(title=x["title"], ok=x["ok"], state=x["state"]) for x in g],
                stuck=stuck and stuck["title"],
                owner=stuck and stuck["owner"],
                todo=stuck["todo"] if stuck else "已封样，可以接单",
            )
        )
    return rows


def _bom_rows(doc):
    src_items = {}
    if doc.previous_revision:
        old = doc.previous_revision.split("-")[-1]
        for item, ready, draft in _boms(_items(doc.previous_revision)):
            b = ready or draft
            if b:
                src_items[item[: -len(old)] if item.endswith("-" + old) else item] = frappe.get_doc("BOM", b.name)
    new = doc.name.split("-")[-1]
    rows = []
    for item, ready, draft in _boms(_items(doc.name)):
        b = ready or draft
        bom = frappe.get_doc("BOM", b.name) if b else None
        src = src_items.get(item[: -len(new)] if item.endswith("-" + new) else item)
        grams = lambda d: d and round(sum(r.qty for r in d.items if (r.uom or "").lower() == "kg") * 1000 / (d.quantity or 1))
        rows.append(
            dict(
                item=item,
                bom=b and b.name,
                state="已生效" if ready else "草稿" if draft else "缺",
                yarn="、".join(sorted({r.item_code for r in bom.items})) if bom else "",
                grams=grams(bom),
                source_grams=grams(src),
                minutes=bom and round(sum(o.time_in_mins for o in bom.operations) / (bom.quantity or 1), 1),
                steps=[dict(name=o.operation, minutes=o.time_in_mins / (bom.quantity or 1), station=o.workstation) for o in bom.operations] if bom else [],
            )
        )
    return rows


def _sizes(doc):
    """要排哪几个码：本版的成品料号（款号-颜色-尺码-版次），还没有就看来源版，再没有只排样衣码。"""
    for rev in (doc.name, doc.previous_revision):
        got = {item.rsplit("-", 2)[-2] for item in _items(rev)} if rev else set()
        if got:
            return sorted(got, key=knit.order)
    return [doc.sample_size]


def knit_sheet(doc):
    """小工艺排针单：按版次尺寸、厂里量法尺寸和洗后密度现算（cashmere_hub/knit.py），不存库。
    这些字段旧存档里可能没有，一律 doc.get。"""
    spec = {k: doc.get(k) for k, _ in DIMS} | {k: doc.get(k) for k in knit.FIELDS}
    density = dict(gauge=doc.get("gauge"), wales=doc.get("wales_10cm"), courses=doc.get("courses_10cm"), rib=doc.get("rib_courses_10cm"))
    style = frappe.db.get_value("Cashmere Style", doc.style, "style_name")
    return knit.sheet(spec, density, _sizes(doc), doc.sample_size, shape=doc.get("shape_mark"), style_name=style)


@frappe.whitelist()
def detail(revision):
    frappe.only_for(VIEW)
    doc = _doc(revision)
    now, offline = live(doc)
    g = gates(doc, now, offline)
    st, owner = touch(doc, g=g)
    rec = record(doc)
    src = frappe.get_doc("Cashmere Revision", doc.previous_revision) if doc.previous_revision else None
    stuck = next((x for x in g if not x["ok"]), None)
    roles = set(frappe.get_roles())
    return dict(
        revision=doc.name,
        status=st,
        owner=owner,
        style=doc.style,
        style_name=frappe.db.get_value("Cashmere Style", doc.style, "style_name"),
        previous=doc.previous_revision,
        sample_size=doc.sample_size,
        sealed=doc.docstatus == 1,
        image=doc.image_path,
        review_note=doc.review_note or "",
        diff=diff(doc),
        gates=g,
        stuck=stuck and stuck["title"],
        next=next_step(doc, now, offline),
        cad=dict(
            revision=doc.cad_revision,
            hash=doc.cad_hash,
            synced=str(doc.cad_synced or "")[:16],
            project=doc.cad_project,
            checks=rec.get("checks") or [],
            pieces=rec.get("pieces") or {},
            area=rec.get("area_m2"),
            source_area=src and record(src).get("area_m2"),
            history=rec.get("history") or [],
            registered=rec.get("registered"),
            svg=rec.get("svg") or (now or {}).get("svg"),
            archived=bool(rec.get("svg")),
            files=sorted(json.loads(doc.cad_files or "{}")),
            live=now and {k: now.get(k) for k in ("exists", "cad_revision", "hash", "pending", "drift", "history", "modified_outside")},
            offline=offline,
        ),
        boms=_bom_rows(doc),
        knit=dict(gauge=doc.gauge, wales=doc.wales_10cm, courses=doc.courses_10cm, sheet=knit_sheet(doc)),
        tickets=tickets(doc),
        sample=dict(
            length=doc.sample_length_mm,
            width=doc.sample_width_mm,
            weight=doc.sample_weight_g,
            note=doc.sample_note or "",
            tolerance=TOL,
        ),
        can=dict(
            design=bool(roles & set(DESIGN)),
            plan=bool(roles & set(WORK)) and not ("Cashmere Patternmaker" in roles and not roles & MANAGERS),
            work=bool(roles & set(WORK)),
            expert="Ordos Expert" in roles,
            seal=bool(roles & set(DESIGN)) and frappe.has_permission("Cashmere Revision", "submit", doc),
        ),
    )


# ---------- 动作 ----------


@frappe.whitelist()
def new_revision(source, length_mm, width_mm, sleeve_mm, top_mm):
    """改款：原版参数冻结，尺寸要改就从来源版建一个新版次。"""
    frappe.only_for(DESIGN)
    src = _doc(source)
    values = dict(length_mm=int(length_mm), width_mm=int(width_mm), sleeve_mm=int(sleeve_mm), top_mm=int(top_mm))
    if values == spec(src):
        frappe.throw("尺寸和来源版一样，不用新建版次")
    if min(values.values()) <= 0 or max(values.values()) > 2000:
        frappe.throw("尺寸要在 1 到 2000 mm 之间")
    numbers = [
        int(n.rsplit("-V", 1)[1])
        for n in frappe.get_all("Cashmere Revision", filters={"style": src.style}, pluck="name")
        if n.rsplit("-V", 1)[-1].isdigit()
    ]
    code = f"{src.style}-V{max(numbers) + 1}"
    doc = frappe.get_doc(
        dict(
            doctype="Cashmere Revision",
            revision_code=code,
            style=src.style,
            previous_revision=src.name,
            sample_size=src.sample_size,
            cad_path=f"var/cad/projects/{code}",
            dxf_path=f"var/cad/projects/{code}（出图后在版次单「图纸」页下载）",
            gauge=src.gauge,
            wales_10cm=src.wales_10cm,
            courses_10cm=src.courses_10cm,
            **values,
        )
    ).insert()
    changed = "、".join(f"{label} {src.get(k)}→{values[k]}" for k, label in DIMS if src.get(k) != values[k])
    _log(doc, f"从 {src.name} 改款：{changed} mm")
    return doc.name


@frappe.whitelist()
def cad_preview(revision):
    """按版次单尺寸出图。尺寸有变就排一条预览等确认；新工程从零打版或尺寸已一致就直接入档。"""
    frappe.only_for(DESIGN)
    doc = _open(revision)
    data = cad("preview", doc)
    if data.get("token"):
        out = dict(note=data["note"], token=data["token"], candidate=cad("candidate", doc, token=data["token"]))
        touch(doc)
        return out
    if data.get("pending"):
        return dict(note=data.get("note"), pending=True)
    _store(doc, cad("files", doc))
    _log(doc, f"图纸入档：制版工程第 {doc.cad_revision} 版（{data.get('made') or data.get('note') or '尺寸已一致'}）")
    touch(doc)
    return dict(note=data.get("made") or data.get("note"), stored=True)


@frappe.whitelist()
def cad_candidate(revision, token):
    frappe.only_for(VIEW)
    return cad("candidate", _doc(revision), token=token)


@frappe.whitelist()
def cad_commit(revision, token):
    """版师确认预览：提交、导出 DXF、入档。"""
    frappe.only_for(DESIGN)
    doc = _open(revision)
    _store(doc, cad("commit", doc, token=token))
    _log(doc, f"确认预览，图纸入档：制版工程第 {doc.cad_revision} 版，校验值 {doc.cad_hash[:12]}…")
    touch(doc)
    return dict(revision=doc.cad_revision, hash=doc.cad_hash)


@frappe.whitelist()
def cad_discard(revision, token):
    frappe.only_for(DESIGN)
    doc = _open(revision)
    out = cad("discard", doc, token=token)
    _log(doc, "放弃一条图纸预览")
    touch(doc)
    return out


@frappe.whitelist()
def cad_sync(revision):
    """工程里已经提交的图（例如别处改过）重新入档。有待确认的预览或尺寸对不上时不入档。"""
    frappe.only_for(DESIGN)
    doc = _open(revision)
    now = cad("state", doc)
    if not now.get("exists"):
        frappe.throw("还没有制版工程，先点「按版次尺寸出图」")
    if now.get("pending"):
        frappe.throw("有预览没处理，先确认或放弃")
    if now.get("modified_outside"):
        frappe.throw("制版工程在制版软件外被改过、没记成版本，不能入档：请在制版软件里提交成一个版本，或回到上一版")
    if now.get("drift"):
        frappe.throw("图纸尺寸和版次单不一致：" + "、".join(f"{d['name']} 图纸 {d['cad']:g} / 版次单 {d['erp']:g} mm" for d in now["drift"]))
    _store(doc, cad("files", doc))
    _log(doc, f"同步图纸入档：制版工程第 {doc.cad_revision} 版，校验值 {doc.cad_hash[:12]}…")
    touch(doc)
    return dict(revision=doc.cad_revision, hash=doc.cad_hash)


@frappe.whitelist()
def download(revision, name):
    frappe.only_for(VIEW)
    doc = _doc(revision)
    files = json.loads(doc.cad_files or "{}")
    if name not in files:
        frappe.throw("没有这个文件")
    frappe.response.filename = name
    frappe.response.filecontent = files[name]
    frappe.response.type = "download"


@frappe.whitelist()
def bom_draft(revision):
    """新版次的成品料号和用纱清单草稿：照搬来源版的规格和工序，克重按两版图纸面积换算。"""
    frappe.only_for(WORK)
    _not_designer("用纱清单")
    doc = _open(revision)
    if not doc.previous_revision:
        frappe.throw("首版没有来源版可照搬，请在 ERP 里建用纱清单")
    src = frappe.get_doc("Cashmere Revision", doc.previous_revision)
    area, src_area = record(doc).get("area_m2"), record(src).get("area_m2")
    if not area:
        frappe.throw("本版还没出图入档，先出图再算用纱")
    if not src_area:
        frappe.throw(f"来源版 {src.name} 还没出图入档，先在来源版点「按版次尺寸出图」")
    ratio = area / src_area
    old, new = src.name.split("-")[-1], doc.name.split("-")[-1]
    made = []
    for item, ready, _ in _boms(_items(src.name)):
        if not ready:
            continue
        code = item[: -len(old)] + new if item.endswith("-" + old) else item + "-" + new
        if not frappe.db.exists("Item", code):
            it = frappe.copy_doc(frappe.get_doc("Item", item))
            # 照搬来源版料号，但默认用纱清单要等本版的清单提交后再定，不能沿用来源版的。
            it.update(dict(item_code=code, item_name=code, custom_cashmere_revision=doc.name, default_bom=None))
            # 料号归计划岗以外的主数据管理员；这里是按来源版照搬，只开这一处。
            it.insert(ignore_permissions=True)
        if frappe.db.exists("BOM", {"item": code, "docstatus": ["<", 2]}):
            continue
        bom = frappe.copy_doc(frappe.get_doc("BOM", ready.name))
        bom.item, bom.item_name = code, code
        for r in bom.items:
            if (r.uom or "").lower() == "kg":
                r.qty = round(r.qty * ratio, 3)
        bom.insert()
        made.append(bom.name)
    if not made and not _items(doc.name):
        frappe.throw(f"来源版 {src.name} 没有生效的用纱清单可照搬")
    if made:
        _log(doc, f"生成用纱清单草稿 {len(made)} 张，克重按图纸面积 × {ratio:.4f} 换算")
    touch(doc)
    return dict(made=made, items=_items(doc.name), ratio=round(ratio, 4))


def _brief(doc):
    rec, rows = record(doc), _bom_rows(doc)
    src = frappe.get_doc("Cashmere Revision", doc.previous_revision) if doc.previous_revision else None
    area, src_area = rec.get("area_m2"), src and record(src).get("area_m2")
    style = frappe.db.get_value("Cashmere Style", doc.style, "style_name")
    lines = [
        f"{doc.name} 工艺审核　{doc.style} {style}",
        f"图纸　制版工程第 {doc.cad_revision} 版　校验值 {doc.cad_hash}",
        "尺寸　"
        + "，".join(
            f"{d['label']} {d['value']} mm" + (f"（来源版 {d['source']}）" if d["changed"] else "") for d in diff(doc)
        )
        + f"，样衣码 {doc.sample_size}",
        "图纸核对　" + "；".join(f"{c['name']} {c['actual']}/{c['target']} {'对' if c['ok'] else '不对'}" for c in rec.get("checks") or []),
        f"衣片面积　{area} m²" + (f"（来源版 {src_area} m²，{(area / src_area - 1) * 100:+.1f}%）" if area and src_area else ""),
        f"用纱与工序　{bom_mark(doc)}",
    ]
    for r in rows:
        lines.append(
            f"　{r['item']}　{r['yarn']} {r['grams']} g/件"
            + (f"（来源版 {r['source_grams']} g）" if r["source_grams"] else "")
            + f"　{r['state']}　工时 {r['minutes']} 分/件："
            + "、".join(f"{s['name'].split('-')[-1]} {s['minutes']:g}" for s in r["steps"])
        )
    sheet = knit_sheet(doc)
    d = sheet["density"]
    if not sheet["ok"]:
        lines.append("小工艺排针　" + "；".join(sheet["warn"]))
    elif d["demo"]:
        lines.append("小工艺排针　待试片密度（版次单「小工艺」页填好针型和洗后密度后自动排针）")
    else:
        lines.append(
            f"小工艺排针（基础版草稿）　{d['gauge'] or '针型未填'}，洗后横密 {d['wales']:g}、纵密 {d['courses']:g}、罗纹纵密 {d['rib']:g}：{sheet['summary']}"
        )
    lines.append("请核对：尺寸改动、按面积估算的克重、工序工时、排针单是否可用。通过后安排打样；打样实测在版次单录入。")
    return "\n".join(lines)


@frappe.whitelist()
def send_review(revision):
    """按款版送工艺审核。审核单写着当前图纸校验值，图纸再改就不能拿它封样。"""
    frappe.only_for(WORK)
    doc = _open(revision)
    now, offline = live(doc)
    if offline:
        frappe.throw("送审前要核对本机制版工程，" + offline)
    g = {x["key"]: x for x in gates(doc, now)}
    for key in ("cad", "bom"):
        if not g[key]["ok"]:
            frappe.throw(f"送审前要先过「{g[key]['title']}」：" + "；".join(g[key]["why"]))
    current = [t for t in tickets(doc) if t["current"]]
    if any(t["state"] in ("待专家审核", "专家通过") for t in current):
        frappe.throw("这版图纸已经有一张在审或通过的工艺单")
    n = frappe.db.count("Ordos Review", {"name": ["like", f"RV-{doc.name}-%"]}) + 1
    while frappe.db.exists("Ordos Review", f"RV-{doc.name}-{n}-P"):
        n += 1
    ticket = f"RV-{doc.name}-{n}-P"
    frappe.get_doc(
        dict(doctype="Ordos Review", ticket=ticket, revision=doc.name, stage="工艺", brief=_brief(doc))
    ).insert()
    _log(doc, f"送工艺审核：{ticket}（图纸第 {doc.cad_revision} 版）")
    touch(doc, now=now)
    return ticket


@frappe.whitelist()
def save_sample(revision, length_mm, width_mm, weight_g, note=""):
    """车间打样回来，计划员录实测。"""
    frappe.only_for(WORK)
    _not_designer("打样实测")
    doc = _open(revision)
    if not doc.cad_hash:
        frappe.throw("还没出图入档，没有可打样的版")
    values = dict(
        sample_cad_hash=doc.cad_hash,
        sample_length_mm=int(length_mm),
        sample_width_mm=int(width_mm),
        sample_weight_g=float(weight_g),
        sample_note=(note or "")[:500],
    )
    if min(values["sample_length_mm"], values["sample_width_mm"], values["sample_weight_g"]) <= 0 or values["sample_length_mm"] > 3000:
        frappe.throw("实测数要大于零")
    frappe.db.set_value("Cashmere Revision", doc.name, values)
    doc.update(values)
    _log(doc, f"录入打样实测：衣长 {values['sample_length_mm']} mm、半胸宽 {values['sample_width_mm']} mm、克重 {values['sample_weight_g']:g} g" + (f"（{values['sample_note']}）" if values["sample_note"] else ""))
    touch(doc)
    return values


def ai_preview(revision):
    """AI（版师助理）提请改版：只在制版工程里排一条预览，等版师在版次单上确认。"""
    doc = _open(revision)
    data = cad("preview", doc, build=False, author="AI 版师助理（" + frappe.session.user + "）")
    out = dict(款版=doc.name, 说明=data.get("note"), 下一步=f"版师在 ERP 版次单 {doc.name} 的「图纸」页看预览图，确认提交或放弃")
    if data.get("token"):
        pic = cad("candidate", doc, token=data["token"])
        out.update(预览编号=data["token"], 预览核对=[f"{c['name']} {c['actual']:g}/{c['target']:g}" + ("" if c["ok"] else " 不对") for c in pic["checks"]])
        _log(doc, f"AI 版师助理排了一条图纸预览（{data.get('note') or ''}），等版师确认")
        touch(doc)
    return out
